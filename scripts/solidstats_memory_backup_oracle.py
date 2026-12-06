#!/usr/bin/env python3
"""MemPalace 3.5 and 3.11 backup behavior-oracle response checks.

Sources:
https://github.com/MemPalace/mempalace/blob/v3.5.0/mempalace/mcp_server.py#L2282-L2317
https://github.com/MemPalace/mempalace/blob/v3.11.0/mempalace/mcp_server/tools_write.py#L645-L717
"""

from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
from typing import Iterable, Mapping
from urllib import request


class BackupOracleError(ValueError):
    """A value-free behavior-oracle contract failure."""


def require_active_backup_alias(response: Mapping[str, object], *, physical: str, alias: str) -> None:
    """Reject a snapshot source that no longer owns the working logical alias."""
    result = response.get("result")
    rows = result.get("aliases") if isinstance(result, Mapping) else None
    if not isinstance(rows, list) or not physical or not alias or sum(
        isinstance(row, Mapping)
        and row.get("collection_name") == physical
        and row.get("alias_name") == alias
        for row in rows
    ) != 1:
        raise BackupOracleError("backup collection does not own the active runtime alias")


def tool_data(result: Mapping[str, object]) -> Mapping[str, object]:
    """Reject every tool error and return one structured mapping."""
    if result.get("isError") is True:
        raise BackupOracleError("behavior oracle MCP tool call failed")
    structured = result.get("structuredContent")
    if isinstance(structured, Mapping):
        return structured
    content = result.get("content")
    if isinstance(content, list):
        for item in content:
            if not isinstance(item, Mapping) or item.get("type") != "text":
                continue
            text = item.get("text")
            if not isinstance(text, str):
                continue
            try:
                decoded = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(decoded, Mapping):
                return decoded
    raise BackupOracleError("behavior oracle result is unstructured")


def validate_delete_result(
    result: Mapping[str, object], *, drawer_id: str
) -> None:
    """Require either reviewed delete schema, including valid closet counts."""
    deleted_ids = result.get("deleted_ids")
    chunks_deleted = result.get("chunks_deleted")
    if (
        set(result) not in (
            {"success", "drawer_id", "deleted_ids", "chunks_deleted"},
            {"success", "drawer_id", "deleted_ids", "chunks_deleted", "closets_deleted"},
        )
        or ("closets_deleted" in result and (
            type(result["closets_deleted"]) is not int or result["closets_deleted"] < 0
        ))
        or result.get("success") is not True
        or result.get("drawer_id") != drawer_id
        or not isinstance(deleted_ids, list)
        or not deleted_ids
        or not all(isinstance(value, str) and value for value in deleted_ids)
        or type(chunks_deleted) is not int
        or chunks_deleted != len(deleted_ids)
    ):
        raise BackupOracleError("behavior oracle cleanup contract failed")


def validate_not_found_result(
    result: Mapping[str, object], *, drawer_id: str
) -> None:
    """Require the exact v3.5.0 get-drawer not-found mapping."""
    if result != {"error": f"Drawer not found: {drawer_id}"}:
        raise BackupOracleError("behavior oracle cleanup absence failed")


def require_exact_absence(
    drawer_id: str, pages: Iterable[Mapping[str, object]]
) -> None:
    """Prove exact-ID absence from one complete bounded list traversal."""
    found: set[str] = set()
    expected_total: int | None = None
    expected_offset = 0
    for page_number, page in enumerate(pages):
        drawers = page.get("drawers")
        total = page.get("total")
        count = page.get("count")
        offset = page.get("offset")
        limit = page.get("limit")
        if (
            set(page) != {"drawers", "total", "count", "offset", "limit"}
            or not isinstance(drawers, list)
            or type(total) is not int
            or type(count) is not int
            or type(offset) is not int
            or type(limit) is not int
            or count != len(drawers)
            or offset != expected_offset
            or limit < 1
            or limit > 100
            or total < 0
            or total > 10_000
            or (expected_total is not None and total != expected_total)
        ):
            raise BackupOracleError("behavior oracle inventory is invalid")
        expected_total = total
        expected_offset += count
        for item in drawers:
            if not isinstance(item, Mapping):
                raise BackupOracleError("behavior oracle inventory is invalid")
            candidate = item.get("drawer_id") or item.get("id")
            if not isinstance(candidate, str) or not candidate or candidate in found:
                raise BackupOracleError("behavior oracle inventory is invalid")
            found.add(candidate)
        if page_number >= 99:
            raise BackupOracleError("behavior oracle inventory exceeded its bound")
    if expected_total is None or len(found) != expected_total:
        raise BackupOracleError("behavior oracle inventory is incomplete")
    if drawer_id in found:
        raise BackupOracleError("behavior oracle cleanup absence failed")



def validate_governed_writer_check(result: Mapping[str, object]) -> None:
    """Require the scoped writer's complete value-free recovery result."""
    if result != {
        "success": True,
        "checks": ["created", "read", "scope", "deleted", "absent"],
    } or result.get("success") is not True:
        raise BackupOracleError("scoped writer recovery check is incomplete")


def run_governed_writer_check(token: str) -> None:
    """Call the single internal recovery operation without caller data."""
    if not token or not token.isascii() or not token.isprintable():
        raise BackupOracleError("backup writer credential is invalid")
    endpoint = "http://mempalace:8765/internal/backup-writer-check"
    operation = request.Request(
        endpoint, data=b"", headers={"Authorization": "Bearer " + token},
        method="POST",
    )
    try:
        # Never forward the dedicated bearer to another URL after a redirect.
        class NoRedirect(request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None

        opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
        with opener.open(operation, timeout=60) as response:
            if response.status != 200:
                raise BackupOracleError("the internal writer check failed")
            raw = response.read(4097)
        if len(raw) > 4096:
            raise BackupOracleError("writer check evidence exceeded its bound")
        result = json.loads(raw)
    except (OSError, ValueError):
        raise BackupOracleError("the internal writer check could not be verified") from None
    if not isinstance(result, Mapping):
        raise BackupOracleError("writer check evidence is invalid")
    validate_governed_writer_check(result)


def require_frozen_governance_graph(root: Path, *, scratch: Path) -> None:
    """Validate the native graph and journal from a writable scratch copy."""
    name = "knowledge_graph.sqlite3"
    source = root / name
    if not source.is_file() or source.is_symlink():
        raise BackupOracleError("native governance graph is missing or unsafe")
    try:
        with tempfile.TemporaryDirectory(dir=scratch) as work:
            copied = Path(work) / name
            for suffix in ("", "-wal", "-shm", "-journal"):
                path = root / (name + suffix)
                if path.is_symlink() or (path.exists() and not path.is_file()):
                    raise BackupOracleError("native graph journal is unsafe")
                if path.is_file():
                    shutil.copyfile(path, Path(work) / path.name)
            with closing(sqlite3.connect(copied, timeout=5)) as connection:
                if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise BackupOracleError("native governance graph integrity failed")
                for direction in ("subject", "object"):
                    indexed = connection.execute(f"PRAGMA index_info(idx_triples_{direction})").fetchall()
                    if [row[2] for row in indexed] != [direction]:
                        raise BackupOracleError("native graph endpoint index is missing")
                pending = connection.execute("""
                    SELECT 1 FROM solidstats_drawer_intent
                    UNION ALL SELECT 1 FROM solidstats_curator_audit WHERE status = 'pending'
                    UNION ALL SELECT 1 FROM solidstats_backup_probe_intent
                    LIMIT 1
                """).fetchone()
                if pending:
                    raise BackupOracleError("frozen package contains unresolved writer operations")
    except (OSError, sqlite3.Error):
        raise BackupOracleError("frozen native graph could not be verified") from None
