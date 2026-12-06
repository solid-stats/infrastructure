#!/usr/bin/env python3
"""Bind a narrowly scoped SolidStats writer to the pinned native MCP server."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
from copy import deepcopy
from functools import wraps
import hashlib
from importlib.metadata import distribution
import json
import math
import os
from pathlib import Path
import re
import secrets
import sqlite3
import socket
import socketserver
import stat
import struct
import sys
import threading


VERSION = "3.11.0"
ACTIVE_WINGS = frozenset({"frontend", "backend", "fetcher", "devops", "common"})
ACTIVE_ROOMS = frozenset({"decisions", "contracts", "conventions", "operations", "incidents", "migrations"})
ARCHIVE_WINGS = frozenset({
    "web-archive", "server-2-archive", "replay-parser-2-archive",
    "replays-fetcher-archive", "infrastructure-archive", "SolidStats-archive",
})
READ_WINGS = ACTIVE_WINGS | ARCHIVE_WINGS | {"SolidStats", "solidstats"}
EDIT = "solidstats_edit_drawer_content"
GENERATION = "solidstats_governance_generation"
CURATOR_SOCKET = Path("/tmp/solidstats-curator.sock")
BACKUP_ROUTE = "/internal/backup-writer-check"
MAX_PRIVATE_REQUEST = 65_536
MAX_CONTENT = 16_000
MAX_DRAWER_CHUNKS = 64
DRAWER_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,255}\Z")
REVISION = re.compile(r"[0-9a-f]{64}\Z")
PROTECTED_HEADER = re.compile(
    r"(?im)^(?:#{1,6}\s+)?(?:task|classification|owner|proposer|"
    r"acceptance status|acceptance evidence|decided at|time evidence|"
    r"scope and duration|supersedes)\s*:[^\n]*"
)
PROVENANCE_BLOCK = re.compile(r"(?im)^sources?\s*:.*(?:\n[ \t-]+[^\n]+)*")
REVISION_HEADER = re.compile(
    r"[ \t]*(?:revisions[ \t]*:|#{1,6}[ \t]+revisions[ \t]*(?::|#*[ \t]*$))",
    re.IGNORECASE,
)
REVISION_ENTRY = re.compile(r"[ \t]*(?:[-+*]|\d+[.)])[ \t]+\S")
RELATED_HEADER = re.compile(r"(?im)^(?:#{1,6}\s+)?related drawers:?\s*$")
GET_LINKS = "solidstats_get_drawer_links"
CHANGE_LINK = "solidstats_change_drawer_link"
MAX_RELATIONS = 64
RELATION_TYPE = re.compile(r"[a-z][a-z0-9_]{0,31}\Z")
EXPLANATION = re.compile(r"[^|\x00-\x1f\x7f]{1,512}\Z")
RELATION_LINE = re.compile(
    r"(?m)^- ([a-z][a-z0-9_]{0,31}) \| solidstats_memory:([A-Za-z0-9][A-Za-z0-9_.-]{0,255}) \| ([^|\x00-\x1f\x7f]{1,512})$"
)
SOURCE_LOCATOR = re.compile(r"(?<![A-Za-z0-9/-])solid-stats/([a-z0-9-]+)@[A-Za-z0-9_./-]+:[A-Za-z0-9_./-]+")
ROLE_OWNERS = {
    "frontend": frozenset({"web"}),
    "backend": frozenset({"server-2", "replay-parser-2"}),
    "fetcher": frozenset({"replays-fetcher"}),
    "devops": frozenset({"infrastructure"}),
    "common": frozenset({"plans", "skills", "ts-toolchain", "agent-instructions"}),
}
ARCHIVE_OWNERS = {
    "web-archive": "web",
    "server-2-archive": "server-2",
    "replay-parser-2-archive": "replay-parser-2",
    "replays-fetcher-archive": "replays-fetcher",
    "infrastructure-archive": "infrastructure",
    # The legacy undifferentiated archive does not prove a specific owner.
    "SolidStats-archive": None,
}
NATIVE_SCHEMAS = {
    "list_rooms": {"wing"},
    "search": {
        "query", "limit", "wing", "room", "source_file", "since", "before",
        "max_distance", "candidate_strategy", "cli_compatible", "include_media",
        "query_task", "context",
    },
    "list_drawers": {"wing", "room", "since", "before", "limit", "offset"},
    "get_drawer": {"drawer_id"},
    "check_duplicate": {"content", "threshold"},
    "add_drawer": {"wing", "room", "content", "source_file", "added_by"},
}


class Refusal(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def tool_result(handler):
    @wraps(handler)
    def guarded(*args, **kwargs):
        try:
            return handler(*args, **kwargs)
        except Refusal as error:
            return {"success": False, "code": error.code, "error": str(error)}
        except Exception:
            return {
                "success": False,
                "code": "indeterminate_outcome",
                "error": "The storage outcome could not be verified",
            }
    return guarded


def revision_history(content):
    """Read the unique structured history, including its existing entry text."""
    lines = content.splitlines()
    headers = [index for index, line in enumerate(lines) if REVISION_HEADER.match(line)]
    if not headers:
        return []
    if len(headers) != 1:
        raise Refusal("protected_field", "The drawer contains ambiguous correction history")
    start = end = headers[0]
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if not line.strip():
            continue
        if not (line.startswith((" ", "\t")) or REVISION_ENTRY.match(line)):
            break
        end = index
    return lines[start:end + 1]


def metadata_without_generation(metadata):
    return {key: value for key, value in metadata.items() if key != GENERATION}




def digest(value):
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def relation_span(content):
    """Return exact link tuples and the replaceable owning section."""
    matches = list(RELATED_HEADER.finditer(content))
    if len(matches) > 1:
        raise Refusal("invalid_input", "Only one Related drawers section is permitted")
    if not matches:
        if RELATION_LINE.search(content):
            raise Refusal("invalid_input", "Relation lines require a Related drawers section")
        return {}, len(content), len(content)
    start = matches[0].start()
    end = matches[0].end()
    catalog = {}
    position = end + len(content[end:]) - len(content[end:].lstrip("\r\n"))
    while position < len(content):
        stop = content.find("\n", position) + 1 or len(content)
        line = content[position:stop].strip("\r\n")
        if not line or line.startswith("#") or re.match(r"[A-Za-z][A-Za-z ]*:", line):
            break
        match = RELATION_LINE.fullmatch(line)
        if not match:
            raise Refusal("invalid_input", "Malformed Related drawers line")
        relation, target, explanation = match.groups()
        key = (relation, target)
        if key in catalog or len(catalog) == MAX_RELATIONS:
            raise Refusal("invalid_input", "Repeated relation or link bound exceeded")
        catalog[key] = explanation
        position = stop
    if RELATION_LINE.search(content[:start] + content[position:]):
        raise Refusal("invalid_input", "Relation lines appear outside the owning section")
    return catalog, start, position


def render_relations(content, relations):
    _, start, end = relation_span(content)
    prefix = content[:start]
    suffix = content[end:]
    if not relations:
        return prefix + suffix
    if start == len(content):
        prefix += "\n" if prefix.endswith("\n") else "\n\n"
    lines = "\n".join(
        f"- {relation} | solidstats_memory:{target} | {explanation}"
        for (relation, target), explanation in relations.items()
    )
    separator = "\n\n" if suffix and not suffix.startswith("\n") else "\n"
    return prefix + "Related drawers:\n" + lines + separator + suffix


def drawer_node(drawer_id):
    return "drawer:solidstats_memory:" + drawer_id


def relation_owner(record):
    wing = record["metadata"]["wing"]
    if wing in ARCHIVE_OWNERS:
        return ARCHIVE_OWNERS[wing]
    owners = ROLE_OWNERS.get(wing, frozenset())
    if len(owners) == 1:
        return next(iter(owners))
    sources = re.findall(r"solid-stats/([a-z0-9-]+)(?=@|/)", "\n".join(
        PROVENANCE_BLOCK.findall(record["content"])
    ))
    identified = set(sources) & owners
    return next(iter(identified)) if len(identified) == 1 else None


class LinkIndex:
    """The native graph is a derived projection of the active drawer text."""

    def __init__(self, path):
        self.path = path
        with self.transaction() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS solidstats_drawer_intent (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    drawer_id TEXT NOT NULL,
                    old_revision TEXT NOT NULL,
                    new_generation TEXT NOT NULL
                );
            """)

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
            yield connection

    @staticmethod
    def exact(connection, drawer_id, *, incoming, limit, offset=0):
        # Both selectors are supported by the verified native indexes. SQL
        # identifiers are constants, arguments always use query parameters.
        endpoint = "object" if incoming else "subject"
        return connection.execute(
            f"""SELECT subject, predicate, object FROM triples INDEXED BY idx_triples_{endpoint}
                WHERE {endpoint} = ? AND predicate GLOB 'drawer_link_*' AND valid_to IS NULL
                ORDER BY subject, predicate, object LIMIT ? OFFSET ?""",
            (drawer_node(drawer_id), limit, offset),
        ).fetchall()

    @staticmethod
    def tuple_ids(row):
        subject, predicate, target = row
        prefix = drawer_node("")
        if not subject.startswith(prefix) or not target.startswith(prefix):
            raise Refusal("incomplete_links", "A projection contains a foreign endpoint")
        source_id = subject[len(prefix):]
        target_id = target[len(prefix):]
        relation = predicate.removeprefix("drawer_link_")
        if not DRAWER_ID.fullmatch(source_id) or not DRAWER_ID.fullmatch(target_id) \
                or not RELATION_TYPE.fullmatch(relation):
            raise Refusal("incomplete_links", "A projection contains an invalid exact relation")
        return source_id, relation, target_id

    def project(self, connection, drawer_id, relations):
        source_node = drawer_node(drawer_id)
        rows = self.exact(connection, drawer_id, incoming=False, limit=MAX_RELATIONS + 1)
        if len(rows) > MAX_RELATIONS:
            raise Refusal("incomplete_links", "Outgoing projection exceeds its safety bound")
        for row in rows:
            _, relation, target = self.tuple_ids(row)
            if (relation, target) not in relations:
                connection.execute(
                    "UPDATE triples SET valid_to = CURRENT_TIMESTAMP "
                    "WHERE subject = ? AND predicate = ? AND object = ? AND valid_to IS NULL", row,
                )
        for (relation, target) in relations:
            edge = (source_node, f"drawer_link_{relation}", drawer_node(target))
            for node in (edge[0], edge[2]):
                connection.execute(
                    "INSERT OR IGNORE INTO entities (id, name, type) VALUES (?, ?, 'drawer')",
                    (node, node),
                )
            # One durable exact tuple, reactivated on an explicit re-add.
            connection.execute(
                """INSERT INTO triples (id, subject, predicate, object, source_drawer_id)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET valid_to = NULL,
                     valid_from = CASE WHEN triples.valid_to IS NULL THEN triples.valid_from
                                       ELSE CURRENT_TIMESTAMP END""",
                (digest(edge), *edge, drawer_id),
            )

    def recover(self, writer, col):
        with self.transaction() as connection:
            intent = connection.execute(
                "SELECT drawer_id, old_revision, new_generation FROM solidstats_drawer_intent"
            ).fetchone()
            if intent is None:
                return
            drawer_id, old_revision, generation = intent
            record = writer.record(col, drawer_id)
            if record["metadata"].get(GENERATION) == generation:
                relations, _, _ = relation_span(record["content"])
                writer.validate_relations(col, record, relations)
                self.project(connection, drawer_id, relations)
            elif writer.revision(record) != old_revision:
                raise Refusal("incomplete_links", "Interrupted drawer mutation no longer matches either state")
            connection.execute("DELETE FROM solidstats_drawer_intent WHERE singleton = 1")

    def change(self, writer, col, old, content):
        self.recover(writer, col)
        new, _, _ = relation_span(content)
        writer.validate_relations(col, old, new)
        generation = secrets.token_hex(24)
        with self.transaction() as connection:
            connection.execute(
                "INSERT INTO solidstats_drawer_intent VALUES (1, ?, ?, ?)",
                (old["drawer_id"], writer.revision(old), generation),
            )
        observed = writer.write_record(col, old, content, generation=generation)
        self.recover(writer, col)
        return observed


class Governance:
    def __init__(self, native):
        self.native = native
        self.lock = threading.RLock()
        self.links = None
        self.curator = None
        self.backup = None

    def recovery_pending(self):
        # Link intents can be reconciled in a normal request. A partial operator
        # or probe operation blocks interactive reads until exact recovery.
        with self.links.transaction() as connection:
            return connection.execute("""
                SELECT 1 FROM solidstats_curator_audit WHERE status = 'pending'
                UNION ALL SELECT 1 FROM solidstats_backup_probe_intent
                LIMIT 1
            """).fetchone() is not None

    def collection(self, create=False):
        col = self.native._get_collection(create=create)
        if col is None:
            raise Refusal("backend_unavailable", "The project collection could not be opened")
        return col

    def record(self, col, drawer_id, *, operator=False):
        if not isinstance(drawer_id, str) or not DRAWER_ID.fullmatch(drawer_id):
            raise Refusal("invalid_input", "Use a project logical drawer ID")
        try:
            # The native chunk fallback swallows backend failures as absent.
            # Read both identity shapes so a split or ambiguous ID fails closed.
            direct = self.native._single_drawer_record(col, drawer_id)
            rows = col.get(
                where=self.native._logical_parent_where(drawer_id),
                include=["documents", "metadatas"], limit=MAX_DRAWER_CHUNKS + 1,
            )
            group = self.native._chunk_group_record(drawer_id, self.native._rows_from_get(rows))
        except Exception:
            raise Refusal("backend_unavailable", "The exact drawer lookup failed") from None
        if not direct and not group:
            raise Refusal("missing_record", "The project drawer does not exist")
        if direct and (group or self.native._logical_parent_id(direct["metadata"])):
            raise Refusal("invalid_input", "The ID does not resolve to one logical drawer")
        record = direct or group
        metas = record["metadatas"]
        head = record["metadata"]
        if len(metas) > MAX_DRAWER_CHUNKS or any(
            row.get(key) != head.get(key)
            for row in metas for key in ("wing", "room", GENERATION)
        ):
            raise Refusal("indeterminate_outcome", "Drawer identity or generation is inconsistent")
        if group and [
            self.native._chunk_index(row) for row in metas
        ] != list(range(len(metas))):
            raise Refusal("indeterminate_outcome", "Drawer chunk sequence is inconsistent")

        if head.get("wing") not in READ_WINGS or (
            not operator and (head.get("solidstats_invalidated") or str(head.get("room")).startswith("uat-"))
        ):
            raise Refusal("wrong_destination", "The drawer is outside the visible project scope")
        return record

    @staticmethod
    def revision(record):
        body = json.dumps(record, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()

    def response(self, record):
        payload = self.native._drawer_payload(record)
        payload["metadata"] = metadata_without_generation(payload["metadata"])
        payload["revision"] = self.revision(record)
        return payload

    @tool_result
    def get_drawer(self, drawer_id):
        with self.lock:
            return self.response(self.record(self.collection(), drawer_id))

    def checked_content(self, content):
        if not isinstance(content, str) or not content.strip() or len(content) > MAX_CONTENT:
            raise Refusal("invalid_input", "Drawer content is empty or outside its size limit")
        try:
            cleaned = self.native.sanitize_content(content)
        except ValueError:
            raise Refusal("invalid_input", "Invalid drawer content") from None
        if cleaned != content:
            raise Refusal("invalid_input", "Content cannot be stored verbatim")
        return content

    @staticmethod
    def editable(record):
        meta = record["metadata"]
        if meta.get("wing") not in ACTIVE_WINGS or meta.get("room") not in ACTIVE_ROOMS:
            raise Refusal("wrong_destination", "Only canonical active drawers can be edited")

    def compare_revision(self, record, expected_revision):
        if not isinstance(expected_revision, str) or not REVISION.fullmatch(expected_revision):
            raise Refusal("invalid_input", "Use the revision from the exact drawer read")
        if not secrets.compare_digest(self.revision(record), expected_revision):
            raise Refusal("revision_conflict", "The current drawer revision changed")

    def preserve_content_fields(self, old, new):
        if PROTECTED_HEADER.findall(old) != PROTECTED_HEADER.findall(new):
            raise Refusal("protected_field", "The edit changes a protected identity or classification field")
        old_sources = PROVENANCE_BLOCK.findall(old)
        new_sources = PROVENANCE_BLOCK.findall(new)
        if len(old_sources) > len(new_sources) or any(
            not (
                after == before or after.startswith(before + "\n")
                or after.startswith(before + "; ")
            )
            for before, after in zip(old_sources, new_sources)
        ):
            raise Refusal("protected_field", "The edit removes or changes existing provenance")
        old_history = revision_history(old)
        new_history = revision_history(new)
        if old_history and (
            new_history[:len(old_history)] != old_history
            and not (
                len(old_history) == 1 and new_history
                and new_history[0].startswith(old_history[0] + "; ")
            )
        ):
            raise Refusal("protected_field", "Existing correction history is append-only")

    def prepare_record(self, old, content, generation, metadata=None):
        ids = old["ids"]
        if content == old["content"]:
            documents = old["documents"]
        elif len(ids) == 1 and not old.get("chunked"):
            if len(content) > max(self.native._config.chunk_size, len(old["content"])):
                raise Refusal("invalid_input", "The edit would require changing the record layout")
            documents = [content]
        else:
            width = (len(content) + len(ids) - 1) // len(ids)
            if width > self.native._config.chunk_size or len(content) < len(ids):
                raise Refusal("invalid_input", "The edit cannot preserve the existing chunk layout")
            # Positional metadata belongs to its original physical row.
            documents = [
                content[index * len(content) // len(ids):(index + 1) * len(content) // len(ids)]
                for index in range(len(ids))
            ]
        metas = [{**meta, **(metadata or {}), GENERATION: generation} for meta in old["metadatas"]]
        return {**old, "content": content, "documents": documents, "metadatas": metas, "metadata": metas[0]}

    def write_record(self, col, old, content, *, generation=None, metadata=None):
        expected = self.prepare_record(old, content, generation or secrets.token_hex(24), metadata)
        try:
            # The pinned Qdrant adapter embeds then performs one blocking batch
            # upsert for these same physical IDs. No separate stale-row delete.
            col.upsert(ids=expected["ids"], documents=expected["documents"], metadatas=expected["metadatas"])
            self.native._invalidate_overview_caches()
            observed = self.record(col, old["drawer_id"], operator=metadata is not None)
        except Exception:
            raise Refusal("indeterminate_outcome", "The exact edit has not been verified") from None
        if observed != expected:
            raise Refusal("indeterminate_outcome", "Edit readback differs from the intended record")
        return observed

    @tool_result
    def edit_drawer(self, drawer_id, expected_revision, content):
        content = self.checked_content(content)
        with self.lock:
            col = self.collection()
            self.links.recover(self, col)
            old = self.record(col, drawer_id)
            self.editable(old)
            self.compare_revision(old, expected_revision)
            self.preserve_content_fields(old["content"], content)
            if old["content"] != content:
                old = self.revise_relations(col, old, content)
            return {"success": True, **self.response(old)}

    @tool_result
    def add_drawer(self, wing, room, content):
        if wing not in ACTIVE_WINGS or room not in ACTIVE_ROOMS:
            raise Refusal("wrong_destination", "Use an exact canonical active wing and room")
        self.checked_content(content)
        if relation_span(content)[0]:
            raise Refusal("invalid_input", "Create exact links after adding the owning drawer")
        with self.lock:
            col = self.collection(create=True)
            self.links.recover(self, col)
            drawer_id = self.native.make_drawer_id_from_content(wing, room, content)
            try:
                existing = self.record(col, drawer_id)
            except Refusal as error:
                if error.code != "missing_record":
                    raise
            else:
                if (existing["metadata"].get("wing"), existing["metadata"].get("room"),
                    existing["content"]) == (wing, room, content):
                    return {"success": True, "reason": "already_exists", "drawer_id": drawer_id}
                raise Refusal("revision_conflict", "Identity already belongs to a different current record")
            # Native add checks its content-derived physical IDs only. Check
            # current semantic candidates too, including a legacy alias.
            context = self.public_reads.set(True)
            try:
                candidates = self.native.tool_check_duplicate(content)
            finally:
                self.public_reads.reset(context)
            if candidates.get("error") or candidates.get("vector_disabled"):
                raise Refusal("backend_unavailable", "Duplicate detection could not complete")
            for candidate in candidates["matches"]:
                candidate_wing = candidate.get("wing")
                if candidate_wing == wing or (wing == "common" and candidate_wing in {"SolidStats", "solidstats"}):
                    raise Refusal("possible_duplicate", "A similar current project drawer needs review")
            created = self.native.tool_add_drawer(wing, room, content)
            if not created.get("success") or created.get("drawer_id") != drawer_id:
                raise Refusal("indeterminate_outcome", "The scoped add has not been verified")
            record = self.record(col, drawer_id)
            if (record["metadata"].get("wing"), record["metadata"].get("room"),
                record["content"]) != (wing, room, content):
                raise Refusal("indeterminate_outcome", "Add readback differs from the intended drawer")
            return created



    def validate_relations(self, col, source, relations):
        self.editable(source)
        for (relation, target_id), explanation in relations.items():
            if target_id == source["drawer_id"]:
                raise Refusal("invalid_input", "A drawer cannot link to itself")
            target = self.record(col, target_id)
            if target["metadata"]["wing"] in ARCHIVE_WINGS:
                owner = relation_owner(target)
                if owner is None or relation_owner(source) != owner or not any(
                    match.group(1) == owner for match in SOURCE_LOCATOR.finditer(explanation)
                ):
                    raise Refusal("wrong_destination", "Archive links need the same verified owner and a current source locator")
            else:
                self.editable(target)

    def revise_relations(self, col, old, content):
        current, _, _ = relation_span(old["content"])
        proposed, _, _ = relation_span(content)
        if current == proposed:
            if current:
                self.validate_relations(col, old, current)
            return self.write_record(col, old, content)
        return self.links.change(self, col, old, content)

    @tool_result
    def change_link(self, source_drawer_id, expected_revision, relation_type, target_drawer_id,
                    action, explanation=None):
        if not RELATION_TYPE.fullmatch(relation_type) or action not in {"add", "retire"}:
            raise Refusal("invalid_input", "Invalid relation type or operation")
        if (action == "add" and (not (explanation or "").strip() or
                                 not EXPLANATION.fullmatch(explanation or ""))) or (
            action == "retire" and explanation is not None
        ):
            raise Refusal("invalid_input", "Only add takes a bounded, single-line explanation")
        with self.lock:
            col = self.collection()
            self.links.recover(self, col)
            source = self.record(col, source_drawer_id)
            self.editable(source)
            self.compare_revision(source, expected_revision)
            relations, _, _ = relation_span(source["content"])
            key = relation_type, target_drawer_id
            if action == "add":
                self.validate_relations(col, source, {key: explanation})
                if key in relations and relations[key] != explanation:
                    raise Refusal("protected_field", "Use a content revision to change an existing explanation")
                if key not in relations:
                    relations[key] = explanation
                    source = self.links.change(self, col, source, render_relations(source["content"], relations))
            elif key in relations:
                self.validate_relations(col, source, {key: relations[key]})
                del relations[key]
                source = self.links.change(self, col, source, render_relations(source["content"], relations))
            else:
                # The absent tuple still needs an exact authorized endpoint, but
                # a repeated retirement does not require the removed explanation.
                target = self.record(col, target_drawer_id)
                if target_drawer_id == source_drawer_id or (
                    target["metadata"]["wing"] in ARCHIVE_WINGS
                    and (not relation_owner(target) or relation_owner(source) != relation_owner(target))
                ):
                    raise Refusal("wrong_destination", "The requested relation endpoints are out of scope")
            return {"success": True, **self.response(source)}

    @tool_result
    def get_links(self, drawer_id, limit=20, offset=0):
        with self.lock:
            col = self.collection()
            self.links.recover(self, col)
            record = self.record(col, drawer_id)
            authoritative, _, _ = relation_span(record["content"])
            with self.links.transaction() as connection:
                outgoing = self.links.exact(connection, drawer_id, incoming=False, limit=MAX_RELATIONS + 1)
                incoming = self.links.exact(connection, drawer_id, incoming=True, limit=limit + 1, offset=offset)
            if record["metadata"]["wing"] in ARCHIVE_WINGS:
                authoritative = {}  # Historical text never authorizes project index edges.
            projected = [self.links.tuple_ids(row)[1:] for row in outgoing]
            if len(projected) != len(set(projected)) or set(projected) != set(authoritative):
                raise Refusal("incomplete_links", "Authoritative outgoing lines and native index differ")

            def verified(rows):
                result = []
                seen = set()
                for row in rows:
                    source_id, relation, target_id = self.links.tuple_ids(row)
                    source = record if source_id == drawer_id else self.record(col, source_id)
                    lines, _, _ = relation_span(source["content"])
                    key = relation, target_id
                    if key not in lines or row in seen:
                        raise Refusal("incomplete_links", "An indexed relation lacks a unique current owning line")
                    self.validate_relations(col, source, {key: lines[key]})
                    result.append({
                        "source_drawer_id": source_id,
                        "relation_type": relation,
                        "target_drawer_id": target_id,
                        "explanation": lines[key],
                    })
                    seen.add(row)
                return result

            next_offset = offset + limit
            return {
                "drawer_id": drawer_id,
                "incoming": verified(incoming[:limit]),
                "outgoing": verified(outgoing[offset:next_offset]),
                "next_offset": next_offset if len(incoming) > limit or len(outgoing) > next_offset else None,
            }


class Curator:
    """Apply the exact externally approved batch through the writer lock."""

    def __init__(self, writer):
        self.writer = writer
        self.index = writer.links
        with self.index.transaction() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS solidstats_curator_audit (
                    approval_digest TEXT PRIMARY KEY,
                    steps TEXT NOT NULL,
                    cursor INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    recorded_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
            """)

    def normalize(self, request):
        if not isinstance(request, dict) or set(request) != {"approval_digest", "actions"}:
            raise Refusal("invalid_input", "Use an exact approved curator batch")
        actions = request["actions"]
        if not isinstance(actions, list) or not 1 <= len(actions) <= 16:
            raise Refusal("invalid_input", "Curator batch exceeds its bounds")
        seen = set()
        normalized = []
        for action in actions:
            if not isinstance(action, dict):
                raise Refusal("invalid_input", "Invalid curator action")
            kind = action.get("action")
            fields = {"action", "drawer_id", "expected_revision", "reason", "retire"}
            if kind == "relocate":
                fields.add("destination")
            if kind not in {"relocate", "invalidate", "delete"} or set(action) != fields:
                raise Refusal("invalid_input", "Unexpected curator operation or field")
            drawer_id = action["drawer_id"]
            if not isinstance(drawer_id, str) or not DRAWER_ID.fullmatch(drawer_id) or drawer_id in seen:
                raise Refusal("invalid_input", "Each approved action needs a unique exact drawer ID")
            seen.add(drawer_id)
            revision = action["expected_revision"]
            reason = action["reason"]
            if not isinstance(revision, str) or not REVISION.fullmatch(revision) or (
                not isinstance(reason, str) or not EXPLANATION.fullmatch(reason)
            ):
                raise Refusal("invalid_input", "A current revision and bounded reason are required")
            if kind == "relocate":
                destination = action["destination"]
                if not isinstance(destination, dict) or set(destination) != {"wing", "room"} or (
                    not isinstance(destination["wing"], str) or destination["wing"] not in ACTIVE_WINGS
                    or not isinstance(destination["room"], str) or destination["room"] not in ACTIVE_ROOMS
                ):
                    raise Refusal("wrong_destination", "Relocation requires an exact canonical active destination")
            retirements = action["retire"]
            if not isinstance(retirements, list) or len(retirements) > MAX_RELATIONS * 2:
                raise Refusal("invalid_input", "Invalid approved relationship retirement bound")
            tuples = set()
            for item in retirements:
                if not isinstance(item, dict) or set(item) != {
                    "source_drawer_id", "target_drawer_id", "relation_type", "expected_revision"
                } or any(not isinstance(value, str) for value in item.values()):
                    raise Refusal("invalid_input", "Malformed approved relationship retirement")
                relation = item["relation_type"]
                left = item["source_drawer_id"]
                right = item["target_drawer_id"]
                key = left, relation, right
                if (
                    not DRAWER_ID.fullmatch(left) or not DRAWER_ID.fullmatch(right)
                    or not RELATION_TYPE.fullmatch(relation)
                    or not REVISION.fullmatch(item["expected_revision"])
                    or drawer_id not in {left, right} or key in tuples
                ):
                    raise Refusal("invalid_input", "Invalid exact relationship retirement")
                tuples.add(key)
            normalized.append({
                **action,
                "retire": sorted(retirements, key=lambda row: (
                    row["source_drawer_id"], row["relation_type"], row["target_drawer_id"],
                )),
            })
        normalized.sort(key=lambda result: result["drawer_id"])
        approved = request["approval_digest"]
        if not isinstance(approved, str) or not secrets.compare_digest(digest(normalized), approved):
            raise Refusal("approval_mismatch", "The batch differs from the exact externally approved digest")
        return approved, normalized

    def prepare(self, col, actions):
        writer = self.writer
        records = {}
        retire = {}
        for action in actions:
            drawer_id = action["drawer_id"]
            old = writer.record(col, drawer_id)
            writer.editable(old)
            writer.compare_revision(old, action["expected_revision"])
            records[drawer_id] = old
            links = writer.get_links(drawer_id, limit=MAX_RELATIONS)
            if "error" in links or links["next_offset"] is not None:
                raise Refusal("incomplete_links", "Complete incident relations are required before curator apply")
            incident = {
                (item["source_drawer_id"], item["relation_type"], item["target_drawer_id"])
                for item in links["incoming"] + links["outgoing"]
            }
            requested = {
                (item["source_drawer_id"], item["relation_type"], item["target_drawer_id"])
                for item in action["retire"]
            }
            if action["action"] != "relocate":
                if requested != incident:
                    raise Refusal("approval_mismatch", "The batch does not approve every affected relation")
            elif requested:
                raise Refusal("invalid_input", "Retire changed relations separately before relocating")
            else:
                projected = deepcopy(old)
                projected["metadata"].update(action["destination"])
                writer.validate_relations(col, projected, relation_span(old["content"])[0])
            for item in action["retire"]:
                source_id = item["source_drawer_id"]
                source = records.get(source_id)
                if source is None:
                    source = writer.record(col, source_id)
                    records[source_id] = source
                writer.editable(source)
                writer.compare_revision(source, item["expected_revision"])
                retire.setdefault(source_id, set()).add((item["relation_type"], item["target_drawer_id"]))

        steps = []
        for drawer_id, tuples in sorted(retire.items()):
            old = records[drawer_id]
            relations, _, _ = relation_span(old["content"])
            updated = render_relations(old["content"], {
                key: value for key, value in relations.items() if key not in tuples
            })
            generation = secrets.token_hex(24)
            after = writer.prepare_record(old, updated, generation)
            steps.append({
                "type": "retire", "id": drawer_id, "before": writer.revision(old),
                "generation": generation, "tuples": sorted(tuples),
            })
            records[drawer_id] = after
        for action in actions:
            drawer_id = action["drawer_id"]
            old = records[drawer_id]
            kind = action["action"]
            step = {"type": kind, "id": drawer_id, "before": writer.revision(old)}
            if kind == "delete":
                step["physical_ids"] = old["ids"]
            else:
                step["generation"] = secrets.token_hex(24)
                step["metadata"] = action.get("destination", {"solidstats_invalidated": True})
            steps.append(step)
        return steps

    def apply_step(self, col, step):
        writer = self.writer
        drawer_id = step["id"]
        try:
            old = writer.record(col, drawer_id, operator=True)
        except Refusal as error:
            if step["type"] == "delete" and error.code == "missing_record":
                return
            raise
        if step["type"] == "delete":
            writer.editable(old)
            writer.compare_revision(old, step["before"])
            if old["ids"] != step["physical_ids"]:
                raise Refusal("approval_mismatch", "Physical identity differs from the approved drawer")
            col.delete(ids=step["physical_ids"])
            writer.native._invalidate_overview_caches()
            try:
                writer.record(col, drawer_id, operator=True)
            except Refusal as error:
                if error.code == "missing_record":
                    return
                raise
            raise Refusal("indeterminate_outcome", "Exact curator deletion has not been verified")
        generation = step["generation"]
        if old["metadata"].get(GENERATION) != generation:
            writer.editable(old)
            writer.compare_revision(old, step["before"])
            content = old["content"]
            if step["type"] == "retire":
                relations, _, _ = relation_span(content)
                tuples = {tuple(key) for key in step["tuples"]}
                content = render_relations(content, {
                    key: value for key, value in relations.items() if key not in tuples
                })
            old = writer.write_record(
                col, old, content, generation=generation, metadata=step.get("metadata"),
            )
        if step["type"] == "retire":
            relations, _, _ = relation_span(old["content"])
            writer.validate_relations(col, old, relations)
            with self.index.transaction() as connection:
                self.index.project(connection, drawer_id, relations)
        elif any(old["metadata"].get(key) != value for key, value in step["metadata"].items()):
            raise Refusal("indeterminate_outcome", "Curator metadata readback differs")

    def recover(self, col):
        with self.index.transaction() as connection:
            pending = connection.execute(
                "SELECT approval_digest, steps, cursor FROM solidstats_curator_audit WHERE status = 'pending'"
            ).fetchall()
        if len(pending) > 1:
            raise Refusal("indeterminate_outcome", "Competing pending curator operations")
        if not pending:
            return
        approved, encoded, cursor = pending[0]
        steps = json.loads(encoded)
        while cursor < len(steps):
            self.apply_step(col, steps[cursor])
            cursor += 1
            with self.index.transaction() as connection:
                connection.execute(
                    "UPDATE solidstats_curator_audit SET cursor = ?, status = ? WHERE approval_digest = ?",
                    (cursor, "complete" if cursor == len(steps) else "pending", approved),
                )

    @tool_result
    def apply(self, request):
        approved, actions = self.normalize(request)
        writer = self.writer
        with writer.lock:
            col = writer.collection()
            self.index.recover(writer, col)
            self.recover(col)
            with self.index.transaction() as connection:
                present = connection.execute(
                    "SELECT 1 FROM solidstats_curator_audit WHERE approval_digest = ?", (approved,),
                ).fetchone()
            if present:
                raise Refusal("approval_replayed", "The exact approval has already been consumed")
            steps = self.prepare(col, actions)
            with self.index.transaction() as connection:
                connection.execute(
                    "INSERT INTO solidstats_curator_audit (approval_digest, steps, cursor, status) "
                    "VALUES (?, ?, 0, 'pending')", (approved, json.dumps(steps, separators=(",", ":"))),
                )
            self.recover(col)
            return {"success": True, "approval_digest": approved, "completed_actions": len(actions)}


class CuratorHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(30)
        peer = self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _, uid, _ = struct.unpack("3i", peer)
        if uid != os.getuid():
            return
        encoded = self.rfile.readline(MAX_PRIVATE_REQUEST + 1)
        if len(encoded) > MAX_PRIVATE_REQUEST or not encoded.endswith(b"\n"):
            return
        try:
            request = json.loads(encoded)
        except (ValueError, UnicodeError):
            return
        result = self.server.curator.apply(request)
        self.wfile.write(json.dumps(result, separators=(",", ":")).encode() + b"\n")


def start_curator_socket(curator):
    if CURATOR_SOCKET.exists() or CURATOR_SOCKET.is_symlink():
        previous = CURATOR_SOCKET.lstat()
        if not stat.S_ISSOCK(previous.st_mode) or previous.st_uid != os.getuid():
            raise RuntimeError("Unexpected curator socket occupant")
        CURATOR_SOCKET.unlink()
    old_umask = os.umask(0o177)
    try:
        server = socketserver.UnixStreamServer(str(CURATOR_SOCKET), CuratorHandler)
    finally:
        os.umask(old_umask)
    if stat.S_IMODE(CURATOR_SOCKET.stat().st_mode) != 0o600:
        server.server_close()
        raise RuntimeError("Curator socket must be private")
    server.curator = curator
    threading.Thread(target=server.serve_forever, daemon=True, name="solidstats-curator").start()
    return server


def submit_curator():
    body = sys.stdin.buffer.read(MAX_PRIVATE_REQUEST + 1)
    if len(body) > MAX_PRIVATE_REQUEST:
        raise SystemExit("Curator request exceeds its size limit")
    request = json.dumps(json.loads(body), separators=(",", ":")).encode() + b"\n"
    if len(request) > MAX_PRIVATE_REQUEST:
        raise SystemExit("Curator request exceeds its normalized size limit")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(35)
        conn.connect(str(CURATOR_SOCKET))
        conn.sendall(request)
        with conn.makefile("rb") as stream:
            response = json.loads(stream.readline(MAX_PRIVATE_REQUEST))
    print(json.dumps(response, separators=(",", ":")))
    return 0 if response.get("success") else 1


class BackupProbe:
    """The backup runner can only create and clean its own generated fixture."""

    def __init__(self, writer):
        self.writer = writer
        self.index = writer.links
        self.token = os.environ.get("SOLIDSTATS_BACKUP_PROBE_TOKEN", "")
        if self.token and secrets.compare_digest(self.token, os.environ["MEMPALACE_MCP_HTTP_TOKEN"]):
            raise RuntimeError("Backup and interactive bearer identities must differ")
        with self.index.transaction() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS solidstats_backup_probe_intent (
                    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                    room TEXT UNIQUE NOT NULL
                );
            """)

    @staticmethod
    def fixture(room):
        if not re.fullmatch(r"uat-[0-9a-f]{24}", room):
            raise Refusal("indeterminate_outcome", "Stored backup fixture identity is invalid")
        return "Disposable SolidStats writer recovery fixture " + room

    def recover(self, col):
        with self.index.transaction() as connection:
            row = connection.execute("SELECT room FROM solidstats_backup_probe_intent").fetchone()
        if row is None:
            return
        room, = row
        content = self.fixture(room)
        writer = self.writer
        drawer_id = writer.native.make_drawer_id_from_content("devops", room, content)
        try:
            record = writer.record(col, drawer_id, operator=True)
        except Refusal as error:
            if error.code != "missing_record":
                raise
        else:
            if (record["metadata"].get("wing"), record["metadata"].get("room"),
                record["content"], record["ids"]) != ("devops", room, content, [drawer_id]):
                raise Refusal("wrong_destination", "The backup fixture resolved outside its exact scope")
            col.delete(ids=[drawer_id])
            writer.native._invalidate_overview_caches()
            try:
                writer.record(col, drawer_id, operator=True)
            except Refusal as error:
                if error.code != "missing_record":
                    raise
            else:
                raise Refusal("indeterminate_outcome", "Backup fixture absence has not been verified")
        with self.index.transaction() as connection:
            connection.execute("DELETE FROM solidstats_backup_probe_intent WHERE room = ?", (room,))

    @tool_result
    def check(self):
        writer = self.writer
        with writer.lock:
            col = writer.collection(create=True)
            self.index.recover(writer, col)
            with self.index.transaction() as connection:
                pending_curator = connection.execute(
                    "SELECT 1 FROM solidstats_curator_audit WHERE status = 'pending'",
                ).fetchone()
            if pending_curator:
                raise Refusal("indeterminate_outcome", "An operator must complete curator recovery")
            self.recover(col)
            room = "uat-" + secrets.token_hex(12)
            content = self.fixture(room)
            drawer_id = writer.native.make_drawer_id_from_content("devops", room, content)
            with self.index.transaction() as connection:
                connection.execute("INSERT INTO solidstats_backup_probe_intent VALUES (1, ?)", (room,))
            added = writer.native.tool_add_drawer("devops", room, content)
            if not added.get("success") or added.get("drawer_id") != drawer_id:
                raise Refusal("indeterminate_outcome", "Backup fixture creation has not been verified")
            record = writer.record(col, drawer_id, operator=True)
            if (record["metadata"].get("wing"), record["metadata"].get("room"),
                record["content"]) != ("devops", room, content):
                raise Refusal("wrong_destination", "Backup fixture readback differs")
            self.recover(col)
            return {"success": True, "checks": ["created", "read", "scope", "deleted", "absent"]}

    def protect(self, httpd):
        upstream = httpd.RequestHandlerClass
        probe = self

        class Handler(upstream):
            def do_POST(self):
                if self.path.partition("?")[0] != BACKUP_ROUTE:
                    return super().do_POST()
                if self._request_rejected(require_auth=False):
                    return
                auth = self.headers.get_all("Authorization", [])
                if not probe.token or len(auth) != 1 or not secrets.compare_digest(
                    auth[0].encode("latin-1"), ("Bearer " + probe.token).encode()
                ):
                    return self._send_json(401, {"success": False, "error": "Backup identity required"})
                lengths = self.headers.get_all("Content-Length", [])
                if self.path != BACKUP_ROUTE or lengths not in ([], ["0"]) or "Transfer-Encoding" in self.headers:
                    return self._send_json(400, {"success": False, "error": "This operation takes no inputs"})
                result = probe.check()
                if not result.get("success"):
                    return self._send_json(503, {"success": False, "error": "Writer check is incomplete"})
                return self._send_json(200, result)

        httpd.RequestHandlerClass = Handler


def check_arguments(schema, arguments):
    properties = schema["properties"]
    if arguments.keys() - properties.keys() or set(schema.get("required", [])) - arguments.keys():
        return False
    for name, value in arguments.items():
        spec = properties[name]
        kind = spec.get("type")
        if value is None and name not in schema.get("required", []):
            continue
        if kind == "string":
            limit = spec.get("maxLength", MAX_CONTENT if name == "content" else 4096)
            if not isinstance(value, str) or len(value) > limit or any(
                0xD800 <= ord(char) <= 0xDFFF for char in value
            ):
                return False
        if kind == "integer":
            cap = spec.get("maximum", 10_000 if name == "offset" else 100)
            if type(value) is not int or not spec.get("minimum", 0) <= value <= cap:
                return False
        if kind == "number":
            if type(value) not in (int, float) or not math.isfinite(value):
                return False
        if kind == "boolean" and type(value) is not bool:
            return False
    return True



def install_provider_read_scope():
    from mempalace.backends.qdrant import QdrantCollection

    public = ContextVar("solidstats_public_read", default=False)
    scope = {
        "$and": [
            {"wing": {"$in": sorted(READ_WINGS)}},
            {"solidstats_invalidated": {"$ne": True}},
        ],
    }

    def filtered(method):
        @wraps(method)
        def wrapper(self, *args, where=None, **kwargs):
            if public.get():
                where = {"$and": [where, scope]} if where else scope
            return method(self, *args, where=where, **kwargs)
        return wrapper

    for name in ("_rows", "query", "lexical_search"):
        setattr(QdrantCollection, name, filtered(getattr(QdrantCollection, name)))

    original_facets = QdrantCollection.facet_counts

    @wraps(original_facets)
    def facets(self, field, where=None, limit=1000):
        if public.get():
            where = {"$and": [where, scope]} if where else scope
        return original_facets(self, field, where=where, limit=limit)

    QdrantCollection.facet_counts = facets
    original_count = QdrantCollection.count

    @wraps(original_count)
    def count(self):
        if public.get():
            return sum(self.facet_counts("wing").values())
        return original_count(self)

    QdrantCollection.count = count
    return public


def install(native):
    writer = Governance(native)
    public = install_provider_read_scope()
    writer.public_reads = public
    registry = {}
    for suffix, properties in NATIVE_SCHEMAS.items():
        name = f"mempalace_{suffix}"
        entry = native.TOOLS[name]
        if (
            set(entry["input_schema"]["properties"]) != properties
            or entry["handler"] is not getattr(native, f"tool_{suffix}")
        ):
            raise RuntimeError(f"Native tool schema or handler changed: {name}")
        registry[name] = {**entry, "input_schema": deepcopy(entry["input_schema"])}
    registry["mempalace_get_drawer"]["handler"] = writer.get_drawer
    registry["mempalace_add_drawer"]["handler"] = writer.add_drawer
    add_schema = registry["mempalace_add_drawer"]["input_schema"]
    del add_schema["properties"]["added_by"]
    del add_schema["properties"]["source_file"]
    registry[EDIT] = {
        "description": "Revise content in one active SolidStats drawer at its current revision",
        "input_schema": {
            "type": "object",
            "required": ["drawer_id", "expected_revision", "content"],
            "properties": {
                "drawer_id": {"type": "string", "maxLength": 256},
                "expected_revision": {"type": "string", "maxLength": 64},
                "content": {"type": "string", "maxLength": MAX_CONTENT},
            },
        },
        "handler": writer.edit_drawer,
    }
    for name, description, required, overrides, handler in (
        (GET_LINKS, "Read exact incoming and outgoing project drawer links", ["drawer_id"],
         {"drawer_id": {"type": "string", "maxLength": 256},
          "limit": {"type": "integer", "minimum": 1, "maximum": 50},
          "offset": {"type": "integer", "minimum": 0, "maximum": 10_000}}, writer.get_links),
        (CHANGE_LINK, "Add or retire one exact project drawer link at the source revision",
         ["source_drawer_id", "expected_revision", "relation_type", "target_drawer_id", "action"],
         {"source_drawer_id": {"type": "string", "maxLength": 256},
          "target_drawer_id": {"type": "string", "maxLength": 256},
          "relation_type": {"type": "string", "maxLength": 32},
          "expected_revision": {"type": "string", "maxLength": 64},
          "action": {"type": "string", "enum": ["add", "retire"]},
          "explanation": {"type": "string", "maxLength": 512}}, writer.change_link),
    ):
        registry[name] = {
            "description": description,
            "input_schema": {"type": "object", "required": required, "properties": overrides},
            "handler": handler,
        }
    for entry in registry.values():
        entry["input_schema"]["additionalProperties"] = False
    native.TOOLS.clear()
    native.TOOLS.update(registry)
    native._MUTATING_TOOLS |= {EDIT, CHANGE_LINK}
    native._READ_ONLY_REFUSED_TOOLS |= {EDIT, CHANGE_LINK}
    native_safe_meta = native._response_safe_meta
    native._response_safe_meta = lambda meta: metadata_without_generation(native_safe_meta(meta))
    native_wal_log = native._wal_log

    def audit(action, fields):
        native_wal_log(action, {key: value for key, value in fields.items() if key != "content_preview"})

    native._wal_log = audit
    native_dispatch = native.handle_request

    def dispatch(request):
        if isinstance(request, dict) and request.get("method") == "tools/call":
            params = request.get("params")
            if isinstance(params, dict):
                name = params.get("name")
                if isinstance(name, str) and name in registry:
                    arguments = params.get("arguments", {})
                    if not isinstance(arguments, dict) or not check_arguments(
                        registry[name]["input_schema"], arguments
                    ):
                        return native._json_rpc_error(
                            request.get("id"), -32602, "Invalid project tool arguments",
                        )
                    if name in {"mempalace_list_rooms", "mempalace_list_drawers", "mempalace_search"}:
                        wing = arguments.get("wing")
                        if wing is not None and wing not in READ_WINGS:
                            return native._json_rpc_error(
                                request.get("id"), -32602, "Wing is outside the project read scope",
                            )
                    with writer.lock:
                        if writer.recovery_pending():
                            return native._json_rpc_error(
                                request.get("id"), -32000, "The project writer has pending recovery",
                            )
                        if name in {
                            "mempalace_list_rooms", "mempalace_list_drawers",
                            "mempalace_search", "mempalace_check_duplicate",
                        }:
                            context = public.set(True)
                            try:
                                return native_dispatch(request)
                            finally:
                                public.reset(context)
                        return native_dispatch(request)
        return native_dispatch(request)

    native.handle_request = dispatch
    native_build_http_server = native._build_http_server

    def build_http_server(host, port):
        if native._selected_backend_name() != "qdrant" or native._READ_ONLY:
            raise RuntimeError("The governed writer requires writable Qdrant")
        expected_path = Path(native._config.palace_path).resolve() / "knowledge_graph.sqlite3"
        actual_path = Path(native._resolve_kg_path()).resolve()
        if actual_path != expected_path:
            raise RuntimeError("Native graph path is outside the backed-up palace")
        with native.KnowledgeGraph(str(actual_path)) as graph:
            connection = graph._conn()
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(triples)")}
            indexes = {row["name"] for row in connection.execute("PRAGMA index_list(triples)")}
            if (
                not {"id", "subject", "predicate", "object", "valid_from", "valid_to"} <= columns
                or not {"idx_triples_subject", "idx_triples_object"} <= indexes
            ):
                raise RuntimeError("The native graph storage schema changed")


        writer.links = LinkIndex(actual_path)
        writer.curator = Curator(writer)
        writer.backup = BackupProbe(writer)
        with writer.links.transaction() as connection:
            pending = connection.execute("""
                SELECT 1 FROM solidstats_drawer_intent
                UNION ALL SELECT 1 FROM solidstats_curator_audit WHERE status = 'pending'
                UNION ALL SELECT 1 FROM solidstats_backup_probe_intent
            """).fetchone()
        if pending:
            col = writer.collection()
            writer.links.recover(writer, col)
            writer.curator.recover(col)
            writer.backup.recover(col)
        httpd = native_build_http_server(host, port)
        try:
            writer.backup.protect(httpd)
            httpd.solidstats_curator = start_curator_socket(writer.curator)
        except Exception:
            httpd.server_close()
            raise
        return httpd

    native._build_http_server = build_http_server


def main():
    digest = os.environ.get("SOLIDSTATS_GOVERNANCE_SHA256", "")
    if not secrets.compare_digest(hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), digest):
        raise SystemExit("Governance module integrity check failed")
    if sys.argv[1:] == ["--curator-apply"]:
        return submit_curator()
    package = distribution("mempalace")
    if package.version != VERSION:
        raise SystemExit("Unsupported native MemPalace version")
    if "--transport" not in sys.argv or sys.argv[sys.argv.index("--transport") + 1:] != [
        "http", "--host", "0.0.0.0", "--port", "8765",
    ]:
        raise SystemExit("Governance requires the reviewed native HTTP invocation")
    if not os.environ.get("MEMPALACE_MCP_HTTP_TOKEN", "").strip():
        raise SystemExit("The interactive bearer is required")
    from mempalace import mcp_server
    if mcp_server.__version__ != VERSION:
        raise SystemExit("Unexpected native MCP server version")
    install(mcp_server)
    mcp_server.main()


if __name__ == "__main__":
    sys.exit(main())
