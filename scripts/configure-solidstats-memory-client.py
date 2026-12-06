#!/usr/bin/env python3
"""Apply and exactly roll back the SolidStats Codex MCP client policy."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes
import errno
import fcntl
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tomllib
from typing import Callable


CLIENT_NAME = "solidstats_memory"
PUBLIC_PATH = "/solidstats/mcp"
TOKEN_ENV_NAME = "MEMPALACE_SOLIDSTATS_MCP_TOKEN"
PERSONAL_TOKEN_ENV_NAME = "MEMPALACE_PERSONAL_MCP_TOKEN"
PHASE21_TOOLS = (
    "mempalace_search",
    "mempalace_list_rooms",
    "mempalace_list_drawers",
    "mempalace_get_drawer",
    "mempalace_check_duplicate",
    "mempalace_add_drawer",
    "mempalace_delete_drawer",
)
ENABLED_TOOLS = PHASE21_TOOLS
CURATOR_CLIENT_TOOLS = (*PHASE21_TOOLS, "mempalace_update_drawer")
GOVERNED_CLIENT_TOOLS = (
    *PHASE21_TOOLS[:-1],
    "solidstats_edit_drawer_content",
    "solidstats_get_drawer_links",
    "solidstats_change_drawer_link",
)
FORBIDDEN_TOOL_PARTS = (
    "tunnel",
    "_kg_",
    "diary",
    "checkpoint",
    "mine",
    "sync",
    "hook",
    "admin",
    "bulk_delete",
)


class PolicyError(ValueError):
    """A secret-free client policy contract failure."""


_HELD_CONFIG_LOCKS: dict[Path, tuple[int, int]] = {}


@contextmanager
def _client_config_lock(config: Path):
    """Serialize every participating config writer with durable ownership."""
    config = config.resolve(strict=True)
    held = _HELD_CONFIG_LOCKS.get(config)
    if held is not None:
        _HELD_CONFIG_LOCKS[config] = (held[0], held[1] + 1)
        try:
            yield
        finally:
            _HELD_CONFIG_LOCKS[config] = (held[0], held[1])
        return
    lock_path = config.with_name(f".{config.name}.solidstats-memory.lock")
    descriptor = os.open(
        lock_path,
        os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    try:
        details = os.fstat(descriptor)
        if (
            not stat.S_ISREG(details.st_mode)
            or details.st_uid != os.getuid()
            or stat.S_IMODE(details.st_mode) & 0o077
        ):
            raise PolicyError("client config lock is unsafe")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise PolicyError("client config is locked by another writer") from error
        owner = json.dumps(
            {
                "schema": "solidstats-memory-client-lock/v1",
                "pid": os.getpid(),
                "config_sha256": _sha256(config.read_bytes()),
            },
            separators=(",", ":"),
            sort_keys=True,
        ).encode("ascii") + b"\n"
        os.ftruncate(descriptor, 0)
        os.write(descriptor, owner)
        os.fsync(descriptor)
        _HELD_CONFIG_LOCKS[config] = (descriptor, 1)
        yield
    finally:
        _HELD_CONFIG_LOCKS.pop(config, None)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)


def _locked_config_writer(function):
    @functools.wraps(function)
    def wrapped(config: Path, *args, **kwargs):
        with _client_config_lock(Path(config)):
            return function(Path(config), *args, **kwargs)

    return wrapped


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _safe_file(path: Path) -> tuple[bytes, int]:
    if not path.is_absolute():
        raise PolicyError("client config path must be absolute")
    try:
        details = path.lstat()
    except OSError as error:
        raise PolicyError("client config is unavailable") from error
    if (
        stat.S_ISLNK(details.st_mode)
        or not stat.S_ISREG(details.st_mode)
        or details.st_uid != os.getuid()
        or stat.S_IMODE(details.st_mode) & 0o077
    ):
        raise PolicyError("client config file is unsafe")
    try:
        return path.read_bytes(), stat.S_IMODE(details.st_mode)
    except OSError as error:
        raise PolicyError("client config is unavailable") from error


def _safe_private_parent(path: Path) -> None:
    if not path.is_absolute():
        raise PolicyError("client prestate path must be absolute")
    try:
        details = path.parent.lstat()
    except OSError as error:
        raise PolicyError("client prestate directory is unavailable") from error
    if (
        stat.S_ISLNK(details.st_mode)
        or not stat.S_ISDIR(details.st_mode)
        or details.st_uid != os.getuid()
        or stat.S_IMODE(details.st_mode) & 0o077
    ):
        raise PolicyError("client prestate directory is unsafe")


def _exclusive_write(path: Path, raw: bytes) -> None:
    _safe_private_parent(path)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    created = False
    try:
        descriptor = os.open(path, flags, 0o600)
        created = True
        with os.fdopen(descriptor, "wb") as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except OSError as error:
        if created:
            try:
                path.unlink()
            except OSError:
                pass
        raise PolicyError("private client state could not be written") from error


def _rename_exchange(left: Path, right: Path) -> None:
    """Atomically exchange two existing Linux directory entries."""
    if sys.platform != "linux":
        raise OSError(errno.ENOTSUP, "rename exchange is unsupported")
    library = ctypes.CDLL(None, use_errno=True)
    renameat2 = getattr(library, "renameat2", None)
    if renameat2 is None:
        raise OSError(errno.ENOTSUP, "rename exchange is unsupported")
    renameat2.argtypes = (
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    )
    renameat2.restype = ctypes.c_int
    at_fdcwd = -100
    rename_exchange = 2
    if renameat2(
        at_fdcwd,
        os.fsencode(left),
        at_fdcwd,
        os.fsencode(right),
        rename_exchange,
    ) != 0:
        error_number = ctypes.get_errno()
        raise OSError(error_number, os.strerror(error_number))


def _path_snapshot(path: Path) -> tuple[bytes, tuple[int, int]]:
    """Read bytes and identity from one non-symlink regular file."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    try:
        details = os.fstat(descriptor)
        if not stat.S_ISREG(details.st_mode):
            raise PolicyError("client config exchange path is unsafe")
        with os.fdopen(descriptor, "rb", closefd=False) as source:
            raw = source.read()
    finally:
        os.close(descriptor)
    path_details = path.lstat()
    identity = (details.st_dev, details.st_ino)
    if stat.S_ISLNK(path_details.st_mode) or (
        path_details.st_dev,
        path_details.st_ino,
    ) != identity:
        raise PolicyError("client config exchange identity changed")
    return raw, identity


def _atomic_replace(
    path: Path, raw: bytes, mode: int, *, expected_raw: bytes | None = None
) -> None:
    observed_raw, expected_identity = _path_snapshot(path)
    if expected_raw is None:
        expected_raw = observed_raw
    elif observed_raw != expected_raw:
        raise PolicyError("client config changed before replacement")
    temporary = path.with_name(f".{path.name}.solidstats-memory.tmp")
    if temporary.exists() or temporary.is_symlink():
        raise PolicyError("client config temporary path already exists")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    created = False
    exchanged = False
    cleanup_safe = True
    try:
        descriptor = os.open(temporary, flags, mode)
        created = True
        with os.fdopen(descriptor, "wb") as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        candidate_raw, candidate_identity = _path_snapshot(temporary)
        current_raw, current_identity = _path_snapshot(path)
        if current_identity != expected_identity or current_raw != expected_raw:
            raise PolicyError("client config changed before replacement")
        _rename_exchange(temporary, path)
        exchanged = True
        cleanup_safe = False
        displaced_raw, displaced_identity = _path_snapshot(temporary)
        published_raw, published_identity = _path_snapshot(path)
        if displaced_identity != expected_identity or displaced_raw != expected_raw:
            if published_identity != candidate_identity or published_raw != candidate_raw:
                raise PolicyError("client config publication ownership changed")
            _rename_exchange(temporary, path)
            exchanged = False
            restored_raw, restored_identity = _path_snapshot(path)
            returned_raw, returned_identity = _path_snapshot(temporary)
            if (
                restored_identity != displaced_identity
                or restored_raw != displaced_raw
                or returned_identity != candidate_identity
                or returned_raw != candidate_raw
            ):
                raise PolicyError("client config exchange rollback could not be verified")
            cleanup_safe = True
            temporary.unlink()
            created = False
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
            raise PolicyError("client config changed at atomic publication")
        if published_identity != candidate_identity or published_raw != candidate_raw:
            raise PolicyError("client config publication could not be verified")
        temporary.unlink()
        created = False
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except PolicyError:
        if created and not exchanged and cleanup_safe:
            try:
                temporary.unlink()
            except OSError:
                pass
        raise
    except OSError as error:
        if created and not exchanged and cleanup_safe:
            try:
                temporary.unlink()
            except OSError:
                pass
        raise PolicyError("client config could not be replaced atomically") from error


def _section_bounds(raw: bytes) -> tuple[int, int]:
    exact = list(
        re.finditer(
            rb"(?m)^\[mcp_servers\.solidstats_memory\][ \t]*(?:#[^\r\n]*)?\r?$",
            raw,
        )
    )
    if len(exact) != 1:
        raise PolicyError("target client registration is missing or ambiguous")
    start = exact[0].start()
    following = re.search(rb"(?m)^\[", raw[exact[0].end() :])
    end = len(raw) if following is None else exact[0].end() + following.start()
    return start, end


def _parse_basic_string(section: bytes, key: bytes) -> str:
    matches = list(
        re.finditer(
            rb"(?m)^"
            + re.escape(key)
            + rb"[ \t]*=[ \t]*(\"(?:[^\"\\]|\\.)*\")"
            + rb"[ \t]*(?:#[^\r\n]*)?\r?$",
            section,
        )
    )
    if len(matches) != 1:
        raise PolicyError("target client registration is missing or drifted")
    try:
        value = json.loads(matches[0].group(1).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PolicyError("target client registration is malformed") from error
    if not isinstance(value, str):
        raise PolicyError("target client registration is malformed")
    return value


def _validate_url(url: str) -> None:
    from urllib.parse import urlsplit

    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path != PUBLIC_PATH
        or parsed.query
        or parsed.fragment
    ):
        raise PolicyError("target client URL is invalid")


def _classify_policy(
    raw: bytes,
    *,
    url: str,
    token_env: str,
    accepted: dict[tuple[str, ...], str],
    allow_missing: bool = False,
) -> tuple[str, int, int]:
    _validate_url(url)
    if token_env != TOKEN_ENV_NAME:
        raise PolicyError("target client token environment name is invalid")
    start, end = _section_bounds(raw)
    section = raw[start:end]
    if _parse_basic_string(section, b"url") != url:
        raise PolicyError("target client URL is drifted")
    if _parse_basic_string(section, b"bearer_token_env_var") != token_env:
        raise PolicyError("target client token binding is drifted")
    enabled = list(re.finditer(rb"(?m)^enabled_tools[ \t]*=[ \t]*([^\r\n]+)(?=\r?$)", section))
    disabled = list(re.finditer(rb"(?m)^disabled_tools[ \t]*=", section))
    if disabled or len(enabled) > 1:
        raise PolicyError("target client has a conflicting tool policy")
    if not enabled:
        if allow_missing:
            return "missing", end, end
        raise PolicyError("target client tool allowlist is missing")
    try:
        observed = json.loads(enabled[0].group(1).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PolicyError("target client tool allowlist is malformed") from error
    if not isinstance(observed, list) or not all(
        isinstance(tool, str) for tool in observed
    ):
        raise PolicyError("target client tool allowlist is malformed")
    state = accepted.get(tuple(observed))
    if state is None:
        raise PolicyError("target client tool allowlist is drifted")
    if any(part in tool for tool in observed for part in FORBIDDEN_TOOL_PARTS):
        raise PolicyError("target client tool allowlist exposes a forbidden capability")
    match = enabled[0]
    return state, start + match.start(), start + match.end()


def inspect_policy(
    raw: bytes, *, url: str, token_env: str, require_policy: bool
) -> tuple[int, int]:
    state, start, end = _classify_policy(
        raw,
        url=url,
        token_env=token_env,
        accepted={ENABLED_TOOLS: "phase21"},
        allow_missing=not require_policy,
    )
    if require_policy and state != "phase21":
        raise PolicyError("target client tool allowlist is drifted")
    if not require_policy and state != "missing":
        raise PolicyError("target client already has a tool policy")
    if state == "missing":
        section_start, section_end = _section_bounds(raw)
        return section_start, section_end
    return start, end


def _upgrade_registration_state(raw: bytes) -> None:
    """Require the retired legacy client to stay absent during upgrade."""
    _validate_client_token_bindings(
        raw, personal_required=False, replacement_required=True
    )
    try:
        decoded = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise PolicyError("client config TOML is malformed") from error
    servers = decoded.get("mcp_servers")
    if not isinstance(servers, dict) or "mempalace" in servers:
        raise PolicyError("legacy client registration must remain absent")


def _upgrade_policy_match(
    raw: bytes, *, url: str, token_env: str, governed: bool = False,
) -> tuple[str, int, int]:
    """Classify only the exact predecessor and successor policy states."""
    return _classify_policy(
        raw,
        url=url,
        token_env=token_env,
        accepted={
            (CURATOR_CLIENT_TOOLS if governed else PHASE21_TOOLS): "predecessor",
            (GOVERNED_CLIENT_TOOLS if governed else CURATOR_CLIENT_TOOLS): "successor",
        },
    )


def _render_upgrade_successor(
    predecessor: bytes, *, url: str, token_env: str, governed: bool = False,
) -> bytes:
    state, start, end = _upgrade_policy_match(
        predecessor, url=url, token_env=token_env, governed=governed
    )
    if state != "predecessor":
        raise PolicyError("client upgrade prestate is not the exact predecessor")
    return _render_policy(
        predecessor,
        start=start,
        end=end,
        tools=GOVERNED_CLIENT_TOOLS if governed else CURATOR_CLIENT_TOOLS,
        replace=True,
    )


def _render_policy(
    raw: bytes,
    *,
    start: int,
    end: int,
    tools: tuple[str, ...],
    replace: bool,
) -> bytes:
    line = (
        b"enabled_tools = "
        + json.dumps(list(tools), separators=(",", ":")).encode("ascii")
    )
    if replace:
        return raw[:start] + line + raw[end:]
    section = raw[start:end]
    newline = b"\r\n" if b"\r\n" in section else b"\n"
    prefix = b"" if section.endswith((b"\n", b"\r")) else newline
    return raw[:end] + prefix + line + newline + raw[end:]


def _accepted_state_raw(schema: str, states: tuple[bytes, ...]) -> bytes:
    return json.dumps(
        {
            "schema": schema,
            "accepted_sha256": [_sha256(state) for state in states],
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode("ascii") + b"\n"


def _require_accepted_states(
    prestate: Path,
    *,
    states: tuple[bytes, ...],
    schema: str,
    create: bool,
    prestate_raw: bytes | None = None,
) -> None:
    metadata = prestate.with_suffix(prestate.suffix + ".policy.json")
    expected_metadata = _accepted_state_raw(schema, states)
    for path, expected in (
        (prestate, states[0] if prestate_raw is None else prestate_raw),
        (metadata, expected_metadata),
    ):
        if path.exists() and not path.is_symlink():
            observed, _ = _safe_file(path)
            if observed != expected:
                raise PolicyError("client policy private state is drifted")
        elif create:
            _exclusive_write(path, expected)
        else:
            raise PolicyError("client policy private state is missing")


def _validate_upgrade_state(
    config: Path, *, url: str, token_env: str, expected: str, governed: bool = False,
) -> None:
    raw, _ = _safe_file(config)
    _upgrade_registration_state(raw)
    state, _, _ = _upgrade_policy_match(raw, url=url, token_env=token_env, governed=governed)
    if state != expected:
        raise PolicyError(f"target client policy is not the exact {expected}")


def upgrade_validate_predecessor(
    config: Path, *, url: str, token_env: str
) -> None:
    _validate_upgrade_state(
        config, url=url, token_env=token_env, expected="predecessor"
    )


def upgrade_validate_successor(
    config: Path, *, url: str, token_env: str
) -> None:
    _validate_upgrade_state(
        config, url=url, token_env=token_env, expected="successor"
    )


def _upgrade_transaction(
    config: Path,
    prestate: Path,
    *,
    url: str,
    token_env: str,
    rollback: bool,
    governed: bool = False,
) -> None:
    current, mode = _safe_file(config)
    _upgrade_registration_state(current)
    state, _, _ = _upgrade_policy_match(current, url=url, token_env=token_env, governed=governed)
    create = state == "predecessor" and not rollback
    if create:
        predecessor = current
    else:
        predecessor, _ = _safe_file(prestate)
        _upgrade_registration_state(predecessor)
    successor = _render_upgrade_successor(
        predecessor, url=url, token_env=token_env, governed=governed
    )
    _require_accepted_states(
        prestate,
        states=(predecessor, successor),
        schema=("solidstats-memory-client-policy-governance/v1" if governed
                else "solidstats-memory-client-policy-upgrade/v1"),
        create=create,
    )
    expected_current = predecessor if state == "predecessor" else successor
    if current != expected_current:
        raise PolicyError("target client accepted-state bytes are drifted")
    target = predecessor if rollback else successor
    if current != target:
        _atomic_replace(config, target, mode, expected_raw=current)
    observed, _ = _safe_file(config)
    _upgrade_registration_state(observed)
    observed_state, _, _ = _upgrade_policy_match(
        observed, url=url, token_env=token_env, governed=governed
    )
    expected_state = "predecessor" if rollback else "successor"
    if observed != target or observed_state != expected_state:
        raise PolicyError("client config upgrade transaction read-back failed")


@_locked_config_writer
def upgrade(
    config: Path, prestate: Path, *, url: str, token_env: str
) -> None:
    _upgrade_transaction(
        config, prestate, url=url, token_env=token_env, rollback=False
    )


@_locked_config_writer
def upgrade_rollback(
    config: Path, prestate: Path, *, url: str, token_env: str
) -> None:
    _upgrade_transaction(
        config, prestate, url=url, token_env=token_env, rollback=True
    )


@_locked_config_writer
def governance_transaction(
    config: Path, prestate: Path, *, url: str, token_env: str, rollback: bool,
) -> None:
    _upgrade_transaction(
        config, prestate, url=url, token_env=token_env, rollback=rollback, governed=True,
    )


def governance_validate(config: Path, *, url: str, token_env: str) -> None:
    _validate_upgrade_state(
        config, url=url, token_env=token_env, expected="successor", governed=True,
    )


@_locked_config_writer
def capture(config: Path, prestate: Path) -> None:
    raw, _ = _safe_file(config)
    _validate_client_token_bindings(
        raw, personal_required=True, replacement_required=False
    )
    if prestate.exists() and not prestate.is_symlink():
        previous, _ = _safe_file(prestate)
        if previous != raw:
            raise PolicyError("client config prestate already exists with different bytes")
        return
    _exclusive_write(prestate, raw)


@_locked_config_writer
def apply(config: Path, prestate: Path, *, url: str, token_env: str) -> None:
    raw, mode = _safe_file(config)
    original, _ = _safe_file(prestate)
    _validate_client_token_bindings(
        raw, personal_required=True, replacement_required=True
    )
    start, end = inspect_policy(raw, url=url, token_env=token_env, require_policy=False)
    updated = _render_policy(
        raw, start=start, end=end, tools=PHASE21_TOOLS, replace=False
    )
    _require_accepted_states(
        prestate,
        states=(raw, updated),
        schema="solidstats-memory-client-policy/v1",
        create=True,
        prestate_raw=original,
    )
    _atomic_replace(config, updated, mode)
    observed, _ = _safe_file(config)
    if observed != updated:
        raise PolicyError("client config policy read-back failed")
    inspect_policy(observed, url=url, token_env=token_env, require_policy=True)


def validate(config: Path, *, url: str, token_env: str) -> None:
    raw, _ = _safe_file(config)
    _validate_client_token_bindings(
        raw, personal_required=False, replacement_required=True
    )
    inspect_policy(raw, url=url, token_env=token_env, require_policy=True)


@_locked_config_writer
def rollback(config: Path, prestate: Path) -> None:
    current, mode = _safe_file(config)
    original, _ = _safe_file(prestate)
    _validate_client_token_bindings(
        current, personal_required=True, replacement_required=True
    )
    _validate_client_token_bindings(
        original, personal_required=True, replacement_required=False
    )
    accepted = {_sha256(original)}
    metadata = prestate.with_suffix(prestate.suffix + ".policy.json")
    if metadata.exists() and not metadata.is_symlink():
        raw_metadata, _ = _safe_file(metadata)
        try:
            decoded = json.loads(raw_metadata)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise PolicyError("client policy rollback metadata is malformed") from error
        if decoded.get("schema") != "solidstats-memory-client-policy/v1" or not isinstance(
            decoded.get("accepted_sha256"), list
        ):
            raise PolicyError("client policy rollback metadata is malformed")
        digests = decoded["accepted_sha256"]
        if any(
            not isinstance(item, str) or re.fullmatch(r"[0-9a-f]{64}", item) is None
            for item in digests
        ):
            raise PolicyError("client policy rollback metadata is malformed")
        accepted.update(digests)
    if _sha256(current) not in accepted:
        raise PolicyError("client config drift prevents exact rollback")
    if current != original:
        _atomic_replace(config, original, mode)
    restored, _ = _safe_file(config)
    if restored != original:
        raise PolicyError("client config exact rollback failed")


@_locked_config_writer
def authorize_current(config: Path, prestate: Path) -> None:
    raw, _ = _safe_file(config)
    _validate_client_token_bindings(
        raw, personal_required=True, replacement_required=True
    )
    metadata = prestate.with_suffix(prestate.suffix + ".policy.json")
    current, mode = _safe_file(metadata)
    decoded = json.loads(current)
    accepted = decoded.get("accepted_sha256")
    if not isinstance(accepted, list) or not all(isinstance(item, str) for item in accepted):
        raise PolicyError("client policy rollback metadata is malformed")
    digest = _sha256(raw)
    if digest not in accepted:
        accepted.append(digest)
    updated = json.dumps(decoded, separators=(",", ":"), sort_keys=True).encode("ascii") + b"\n"
    _atomic_replace(metadata, updated, mode)


def _registration_ranges(raw: bytes, name: str) -> tuple[tuple[int, int], ...]:
    """Locate every table that belongs to one MCP registration subtree."""
    if re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name) is None:
        raise PolicyError("legacy client name is invalid")
    headings = tuple(
        re.finditer(
            rb"(?m)^\[{1,2}[^\]\r\n]+\]{1,2}[ \t]*(?:#.*)?$",
            raw,
        )
    )
    target = re.compile(
        rb"^\[{1,2}mcp_servers\."
        + re.escape(name.encode("ascii"))
        + rb"(?:\.[^\]\r\n]+)?\]{1,2}[ \t]*(?:#.*)?$"
    )
    ranges = tuple(
        (
            heading.start(),
            headings[index + 1].start() if index + 1 < len(headings) else len(raw),
        )
        for index, heading in enumerate(headings)
        if target.fullmatch(heading.group(0)) is not None
    )
    parent = re.compile(
        rb"^\[mcp_servers\."
        + re.escape(name.encode("ascii"))
        + rb"\][ \t]*(?:#.*)?$"
    )
    if sum(parent.fullmatch(heading.group(0)) is not None for heading in headings) != 1:
        raise PolicyError("legacy client registration is missing or ambiguous")
    return ranges


def _registration_subtree(raw: bytes, name: str) -> bytes:
    """Return the exact serialized tables owned by one registration."""
    return b"".join(raw[start:end] for start, end in _registration_ranges(raw, name))


def _remove_registration(raw: bytes, name: str) -> bytes:
    updated = raw
    for start, end in reversed(_registration_ranges(raw, name)):
        updated = updated[:start] + updated[end:]
    return updated


def _restore_registration(raw: bytes, recorded: bytes, name: str) -> bytes:
    """Reinsert one complete recorded subtree into otherwise-current bytes."""
    subtree = _registration_subtree(recorded, name)
    try:
        current = _registration_mapping(raw, name)
    except PolicyError:
        current = None
    if current is not None:
        if current != _registration_mapping(recorded, name):
            raise PolicyError("client registration drift prevents compensation")
        return raw
    separator = b"" if not raw or raw.endswith((b"\n", b"\r")) else b"\n"
    restored = raw + separator + subtree
    if _registration_mapping(restored, name) != _registration_mapping(recorded, name):
        raise PolicyError("client registration compensation differs")
    return restored


def _registration_mapping(raw: bytes, name: str) -> dict[str, object]:
    try:
        decoded = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise PolicyError("client config TOML is malformed") from error
    servers = decoded.get("mcp_servers")
    registration = servers.get(name) if isinstance(servers, dict) else None
    if not isinstance(registration, dict):
        raise PolicyError("client registration is missing or malformed")
    return registration


def _validate_registration_token_binding(
    raw: bytes, name: str, expected: str, *, required: bool
) -> None:
    """Validate the sole token binding across one complete TOML subtree."""
    try:
        decoded = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise PolicyError("client config TOML is malformed") from error
    servers = decoded.get("mcp_servers")
    registration = servers.get(name) if isinstance(servers, dict) else None
    if registration is None and not required:
        return
    if not isinstance(registration, dict):
        raise PolicyError("client registration is missing or malformed")
    observed: list[object] = []

    def collect(value: object) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "bearer_token_env_var":
                    observed.append(item)
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect(registration)
    if registration.get("bearer_token_env_var") != expected or observed != [expected]:
        raise PolicyError("client registration token binding is invalid")


def _validate_client_token_bindings(
    raw: bytes, *, personal_required: bool, replacement_required: bool
) -> None:
    _validate_registration_token_binding(
        raw,
        "mempalace",
        PERSONAL_TOKEN_ENV_NAME,
        required=personal_required,
    )
    _validate_registration_token_binding(
        raw,
        CLIENT_NAME,
        TOKEN_ENV_NAME,
        required=replacement_required,
    )


@_locked_config_writer
def rollback_registration_transaction(
    config: Path,
    prestate: Path,
    result: Path,
    *,
    url: str,
    token_env: str,
    legacy_name: str = "mempalace",
    timeout_seconds: int = 30,
    remove: Callable[[bytes], object] | None = None,
    stage: Callable[[str], None] | None = None,
) -> None:
    """Remove the replacement registration without overwriting unrelated drift."""
    current, config_mode = _safe_file(config)
    original_prestate, prestate_mode = _safe_file(prestate)
    _validate_client_token_bindings(
        current, personal_required=True, replacement_required=True
    )
    _validate_client_token_bindings(
        original_prestate, personal_required=True, replacement_required=False
    )
    inspect_policy(current, url=url, token_env=token_env, require_policy=True)
    recorded_replacement = _registration_mapping(current, CLIENT_NAME)
    if _registration_mapping(current, legacy_name) != _registration_mapping(
        original_prestate, legacy_name
    ):
        raise PolicyError("legacy client registration drift prevents rollback")
    metadata = prestate.with_suffix(prestate.suffix + ".policy.json")
    metadata_before = None
    metadata_mode = 0o600
    if metadata.exists() or metadata.is_symlink():
        metadata_before, metadata_mode = _safe_file(metadata)
    stage_hook = stage or (lambda _name: None)

    try:
        latest, latest_mode = _safe_file(config)
        if (
            _registration_mapping(latest, legacy_name)
            != _registration_mapping(original_prestate, legacy_name)
            or _registration_mapping(latest, CLIENT_NAME) != recorded_replacement
        ):
            raise PolicyError("client registration drift prevents rollback")
        current, config_mode = latest, latest_mode
        updated = _remove_registration(current, CLIENT_NAME)
        _validate_client_token_bindings(
            updated, personal_required=True, replacement_required=False
        )

        def exact_remove(expected: bytes) -> None:
            _atomic_replace(
                config, expected, config_mode, expected_raw=current
            )

        remove_callback = remove or exact_remove
        stage_hook("prepared_replace")
        remove_callback(updated)
        stage_hook("removed")
        observed, _ = _safe_file(config)
        if observed != updated:
            raise PolicyError("replacement client rollback read-back differs")
        stage_hook("readback")
        _atomic_replace(prestate, updated, prestate_mode)
        if metadata.exists() and not metadata.is_symlink():
            metadata.unlink()
        stage_hook("prestate")
        evidence = (
            b"schema=solidstats-memory-client-rollback/v1\n"
            + b"replacement_client_absent=true\nlegacy_client_preserved=true\n"
            + b"unrelated_current_bytes_preserved=true\n"
            + f"pre_rollback_sha256={_sha256(current)}\n".encode("ascii")
            + f"post_rollback_sha256={_sha256(updated)}\n".encode("ascii")
        )
        _exclusive_write(result, evidence)
        stage_hook("evidence")
    except BaseException as error:
        try:
            observed, _ = _safe_file(config)
            if observed != current:
                if observed == updated:
                    compensated = current
                else:
                    try:
                        target_present = (
                            _registration_mapping(observed, CLIENT_NAME)
                            == recorded_replacement
                        )
                    except PolicyError:
                        target_present = False
                    compensated = (
                        observed
                        if target_present
                        else _restore_registration(observed, current, CLIENT_NAME)
                    )
                if compensated != current:
                    raise PolicyError(
                        "unrelated client drift preserved; exact compensation refused"
                    )
                if compensated != observed:
                    _atomic_replace(
                        config, compensated, config_mode, expected_raw=observed
                    )
            _atomic_replace(prestate, original_prestate, prestate_mode)
            if metadata_before is None:
                if metadata.exists() and not metadata.is_symlink():
                    metadata.unlink()
            else:
                if metadata.exists() and not metadata.is_symlink():
                    _atomic_replace(metadata, metadata_before, metadata_mode)
                else:
                    _exclusive_write(metadata, metadata_before)
            if result.exists() and not result.is_symlink():
                result.unlink()
        except (OSError, PolicyError) as rollback_error:
            raise PolicyError(
                "replacement client rollback failed and exact compensation failed"
            ) from rollback_error
        if isinstance(error, PolicyError):
            raise
        raise PolicyError("replacement client rollback transaction failed") from error


def _authorize_exact_states(prestate: Path, states: tuple[bytes, ...]) -> None:
    metadata = prestate.with_suffix(prestate.suffix + ".policy.json")
    raw, mode = _safe_file(metadata)
    try:
        decoded = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PolicyError("client policy rollback metadata is malformed") from error
    accepted = decoded.get("accepted_sha256")
    if decoded.get("schema") != "solidstats-memory-client-policy/v1" or not isinstance(
        accepted, list
    ):
        raise PolicyError("client policy rollback metadata is malformed")
    if any(not isinstance(item, str) or re.fullmatch(r"[0-9a-f]{64}", item) is None for item in accepted):
        raise PolicyError("client policy rollback metadata is malformed")
    decoded["accepted_sha256"] = sorted(set(accepted) | {_sha256(item) for item in states})
    updated = json.dumps(decoded, separators=(",", ":"), sort_keys=True).encode("ascii") + b"\n"
    _atomic_replace(metadata, updated, mode)


@_locked_config_writer
def capture_pre_retirement(
    config: Path, result: Path, *, url: str, token_env: str, legacy_name: str = "mempalace"
) -> bytes:
    current, _ = _safe_file(config)
    _validate_client_token_bindings(
        current, personal_required=True, replacement_required=True
    )
    inspect_policy(current, url=url, token_env=token_env, require_policy=True)
    without_legacy = _remove_registration(current, legacy_name)
    unrelated = _remove_registration(without_legacy, CLIENT_NAME)
    evidence = (
        b"schema=solidstats-memory-client-pre-retirement/v1\n"
        + b"sequence=650\nlegacy_client_present=true\nnew_client_live=true\n"
        + b"client_policy_readback=true\nsolidstats_client_count=2\n"
        + f"unrelated_sha256={_sha256(unrelated)}\n".encode("ascii")
    )
    if result.exists() and not result.is_symlink():
        previous, _ = _safe_file(result)
        if previous != evidence:
            raise PolicyError("client pre-retirement evidence is drifted")
    else:
        _exclusive_write(result, evidence)
    return unrelated


@_locked_config_writer
def retire_transaction(
    config: Path,
    prestate: Path,
    result: Path,
    *,
    url: str,
    token_env: str,
    legacy_name: str = "mempalace",
    timeout_seconds: int = 30,
    remove: Callable[[bytes], object] | None = None,
    stage: Callable[[str], None] | None = None,
) -> None:
    """Retire one exact registration with pre-authorized exact rollback."""
    current, mode = _safe_file(config)
    original_prestate, _ = _safe_file(prestate)
    _validate_client_token_bindings(
        current, personal_required=True, replacement_required=True
    )
    _validate_client_token_bindings(
        original_prestate, personal_required=True, replacement_required=False
    )
    inspect_policy(current, url=url, token_env=token_env, require_policy=True)
    recorded_legacy = _registration_mapping(current, legacy_name)
    recorded_target = _registration_mapping(current, CLIENT_NAME)
    stage_hook = stage or (lambda _name: None)
    stage_hook("before_replace")
    latest, latest_mode = _safe_file(config)
    if (
        _registration_mapping(latest, legacy_name) != recorded_legacy
        or _registration_mapping(latest, CLIENT_NAME) != recorded_target
    ):
        raise PolicyError("client registration drift prevents retirement")
    inspect_policy(latest, url=url, token_env=token_env, require_policy=True)
    current, mode = latest, latest_mode
    retired = _remove_registration(current, legacy_name)
    _validate_client_token_bindings(
        retired, personal_required=False, replacement_required=True
    )
    inspect_policy(retired, url=url, token_env=token_env, require_policy=True)
    retirement_prestate = result.with_suffix(result.suffix + ".prestate")
    if retirement_prestate.exists() and not retirement_prestate.is_symlink():
        previous, _ = _safe_file(retirement_prestate)
        if previous != current:
            raise PolicyError("client retirement prestate is drifted")
    else:
        _exclusive_write(retirement_prestate, current)
    pre_retirement_result = result.with_name("client-pre-retirement.result")
    unrelated_pre = capture_pre_retirement(
        config, pre_retirement_result, url=url, token_env=token_env, legacy_name=legacy_name
    )
    _authorize_exact_states(prestate, (current, retired))

    final_current, final_mode = _safe_file(config)
    stage_hook("prepared_replace")
    if final_current != current:
        raise PolicyError("client config changed during retirement preparation")
    current, mode = final_current, final_mode
    retired = _remove_registration(current, legacy_name)
    _validate_client_token_bindings(
        retired, personal_required=False, replacement_required=True
    )

    def exact_remove(expected: bytes) -> None:
        _atomic_replace(config, expected, mode, expected_raw=current)

    remove_callback = remove or exact_remove
    try:
        remove_callback(retired)
        stage_hook("removed")
        observed, _ = _safe_file(config)
        stage_hook("readback")
        if observed != retired:
            raise PolicyError("legacy client retirement read-back differs")
        inspect_policy(observed, url=url, token_env=token_env, require_policy=True)
        unrelated_post = _remove_registration(observed, CLIENT_NAME)
        if unrelated_post != unrelated_pre:
            raise PolicyError("unrelated client registration bytes differ")
        stage_hook("policy")
        evidence = (
            b"schema=solidstats-memory-client-retirement/v3\n"
            + b"sequence=700\npre_retirement_sequence=650\nrecovery_gate_sequence=600\n"
            + f"prestate_sha256={_sha256(current)}\n".encode("ascii")
            + f"retired_sha256={_sha256(retired)}\n".encode("ascii")
            + f"unrelated_pre_sha256={_sha256(unrelated_pre)}\n".encode("ascii")
            + f"unrelated_post_sha256={_sha256(unrelated_post)}\n".encode("ascii")
            + b"legacy_client_absent=true\nnew_client_live=true\n"
            + b"unrelated_unchanged=true\nretirement_readback=true\n"
            + b"sole_solidstats_client=true\nsolidstats_client_count=1\n"
        )
        _exclusive_write(result, evidence)
        stage_hook("evidence")
    except BaseException as error:
        try:
            observed, _ = _safe_file(config)
            if observed != current:
                if observed == retired:
                    compensated = current
                else:
                    try:
                        target_present = (
                            _registration_mapping(observed, legacy_name)
                            == recorded_legacy
                        )
                    except PolicyError:
                        target_present = False
                    compensated = (
                        observed
                        if target_present
                        else _restore_registration(observed, current, legacy_name)
                    )
                if compensated != current:
                    raise PolicyError(
                        "unrelated client drift preserved; exact compensation refused"
                    )
                if compensated != observed:
                    _atomic_replace(config, compensated, mode, expected_raw=observed)
            restored, _ = _safe_file(config)
            if restored != current:
                raise PolicyError("client retirement rollback read-back failed")
            if result.exists() and not result.is_symlink():
                result.unlink()
        except (OSError, PolicyError) as rollback_error:
            raise PolicyError("client retirement failed and exact rollback failed") from rollback_error
        if isinstance(error, PolicyError):
            raise
        raise PolicyError("client retirement transaction failed") from error


@_locked_config_writer
def restore_retirement(
    config: Path,
    result: Path,
    *,
    legacy_name: str = "mempalace",
) -> None:
    current, mode = _safe_file(config)
    retirement_prestate = result.with_suffix(result.suffix + ".prestate")
    original, _ = _safe_file(retirement_prestate)
    _validate_client_token_bindings(
        current, personal_required=False, replacement_required=True
    )
    _validate_client_token_bindings(
        original, personal_required=True, replacement_required=True
    )
    expected = _remove_registration(original, legacy_name)
    if current != expected:
        raise PolicyError("retired client state drift prevents compensation")
    _atomic_replace(config, original, mode)
    restored, _ = _safe_file(config)
    if restored != original:
        raise PolicyError("legacy client compensation read-back failed")
    _validate_client_token_bindings(
        restored, personal_required=True, replacement_required=True
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "capture",
            "apply",
            "validate",
            "rollback",
            "rollback-current",
            "authorize-current",
            "pre-retirement",
            "retire",
            "restore-retirement",
            "upgrade-validate-predecessor",
            "upgrade",
            "upgrade-validate-successor",
            "upgrade-rollback",
            "governance-apply",
            "governance-rollback",
            "governance-validate",
        ),
    )
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--prestate", type=Path)
    parser.add_argument("--name", default=CLIENT_NAME)
    parser.add_argument("--url")
    parser.add_argument("--token-env")
    parser.add_argument("--result", type=Path)
    parser.add_argument("--legacy-name", default="mempalace")
    parser.add_argument("--timeout-seconds", type=int, default=30)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.name != CLIENT_NAME:
            raise PolicyError("target client name is invalid")
        if args.command in {
            "capture",
            "apply",
            "rollback",
            "rollback-current",
            "authorize-current",
            "retire",
            "upgrade",
            "upgrade-rollback",
            "governance-apply",
            "governance-rollback",
        } and args.prestate is None:
            raise PolicyError("client config prestate path is required")
        if args.command in {
            "apply",
            "validate",
            "rollback-current",
            "pre-retirement",
            "retire",
            "upgrade-validate-predecessor",
            "upgrade",
            "upgrade-validate-successor",
            "upgrade-rollback",
            "governance-apply",
            "governance-rollback",
            "governance-validate",
        } and (
            args.url is None or args.token_env is None
        ):
            raise PolicyError("target client binding is required")
        if args.command in {"rollback-current", "pre-retirement", "retire", "restore-retirement"} and args.result is None:
            raise PolicyError("client retirement result path is required")
        if args.command == "capture":
            capture(args.config, args.prestate)
        elif args.command == "authorize-current":
            authorize_current(args.config, args.prestate)
        elif args.command == "apply":
            apply(args.config, args.prestate, url=args.url, token_env=args.token_env)
        elif args.command == "validate":
            validate(args.config, url=args.url, token_env=args.token_env)
        elif args.command == "upgrade-validate-predecessor":
            upgrade_validate_predecessor(
                args.config, url=args.url, token_env=args.token_env
            )
        elif args.command == "upgrade":
            upgrade(
                args.config,
                args.prestate,
                url=args.url,
                token_env=args.token_env,
            )
        elif args.command == "upgrade-validate-successor":
            upgrade_validate_successor(
                args.config, url=args.url, token_env=args.token_env
            )
        elif args.command == "governance-validate":
            governance_validate(args.config, url=args.url, token_env=args.token_env)
        elif args.command in {"governance-apply", "governance-rollback"}:
            governance_transaction(
                args.config, args.prestate, url=args.url, token_env=args.token_env,
                rollback=args.command == "governance-rollback",
            )
        elif args.command == "upgrade-rollback":
            upgrade_rollback(
                args.config,
                args.prestate,
                url=args.url,
                token_env=args.token_env,
            )
        elif args.command == "rollback-current":
            if args.timeout_seconds < 1 or args.timeout_seconds > 3600:
                raise PolicyError("client rollback timeout is invalid")
            rollback_registration_transaction(
                args.config,
                args.prestate,
                args.result,
                url=args.url,
                token_env=args.token_env,
                legacy_name=args.legacy_name,
                timeout_seconds=args.timeout_seconds,
            )
        elif args.command == "pre-retirement":
            capture_pre_retirement(
                args.config, args.result, url=args.url, token_env=args.token_env,
                legacy_name=args.legacy_name,
            )
        elif args.command == "retire":
            if args.timeout_seconds < 1 or args.timeout_seconds > 3600:
                raise PolicyError("client retirement timeout is invalid")
            retire_transaction(
                args.config,
                args.prestate,
                args.result,
                url=args.url,
                token_env=args.token_env,
                legacy_name=args.legacy_name,
                timeout_seconds=args.timeout_seconds,
            )
        elif args.command == "restore-retirement":
            restore_retirement(
                args.config,
                args.result,
                legacy_name=args.legacy_name,
            )
        else:
            rollback(args.config, args.prestate)
        print(f"PASS: client policy {args.command} completed")
        return 0
    except (OSError, PolicyError) as error:
        print(f"FAIL: {error}", file=os.sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
