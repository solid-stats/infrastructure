#!/usr/bin/env python3
"""Bind a narrowly scoped SolidStats writer to the pinned native MCP server."""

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
RELATED_HEADER = re.compile(r"(?im)^(?:#{1,6}\s+)?related drawers:?\s*$")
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


def metadata_without_generation(metadata):
    return {key: value for key, value in metadata.items() if key != GENERATION}


class Governance:
    def __init__(self, native):
        self.native = native
        self.lock = threading.RLock()

    def collection(self, create=False):
        col = self.native._get_collection(create=create)
        if col is None:
            raise Refusal("backend_unavailable", "The project collection could not be opened")
        return col

    def record(self, col, drawer_id):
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
        if head.get("wing") not in READ_WINGS or head.get("solidstats_invalidated"):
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
        if RELATED_HEADER.search(old) or RELATED_HEADER.search(new):
            raise Refusal("protected_field", "Related drawers require the governed link operation")

    def write_record(self, col, old, content):
        ids = old["ids"]
        if len(ids) == 1 and not old.get("chunked"):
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
        generation = secrets.token_hex(24)
        metas = [{**meta, GENERATION: generation} for meta in old["metadatas"]]
        try:
            # The pinned Qdrant adapter embeds then performs one blocking batch
            # upsert for these same physical IDs. No separate stale-row delete.
            col.upsert(ids=ids, documents=documents, metadatas=metas)
            self.native._invalidate_overview_caches()
            observed = self.record(col, old["drawer_id"])
        except Exception:
            raise Refusal("indeterminate_outcome", "The exact edit has not been verified") from None
        if observed["ids"] != ids or observed["documents"] != documents or observed["metadatas"] != metas:
            raise Refusal("indeterminate_outcome", "Edit readback differs from the intended record")
        return observed

    @tool_result
    def edit_drawer(self, drawer_id, expected_revision, content):
        content = self.checked_content(content)
        with self.lock:
            col = self.collection()
            old = self.record(col, drawer_id)
            self.editable(old)
            self.compare_revision(old, expected_revision)
            self.preserve_content_fields(old["content"], content)
            if old["content"] != content:
                old = self.write_record(col, old, content)
            return {"success": True, **self.response(old)}

    @tool_result
    def add_drawer(self, wing, room, content):
        if wing not in ACTIVE_WINGS or room not in ACTIVE_ROOMS:
            raise Refusal("wrong_destination", "Use an exact canonical active wing and room")
        self.checked_content(content)
        self.preserve_content_fields(content, content)
        with self.lock:
            col = self.collection(create=True)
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
            candidates = self.native.tool_check_duplicate(content)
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


def install(native):
    writer = Governance(native)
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
    for entry in registry.values():
        entry["input_schema"]["additionalProperties"] = False
    native.TOOLS.clear()
    native.TOOLS.update(registry)
    native._MUTATING_TOOLS |= {EDIT}
    native._READ_ONLY_REFUSED_TOOLS |= {EDIT}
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
        return native_build_http_server(host, port)

    native._build_http_server = build_http_server


def main():
    digest = os.environ.get("SOLIDSTATS_GOVERNANCE_SHA256", "")
    if not secrets.compare_digest(hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), digest):
        raise SystemExit("Governance module integrity check failed")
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
    main()
