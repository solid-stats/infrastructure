#!/usr/bin/env python3
"""Exercise the governed writer against disposable, digest-checked local containers.

Pass --isolated with the verified local OCI artifact and baked offline model.
--baseline starts the pinned upstream command to establish a genuine RED.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
GOVERNOR = ROOT / "scripts" / "solidstats_memory_governance.py"
QDRANT = (
    "ghcr.io/qdrant/qdrant/qdrant"
    "@sha256:51ba04282d5c43568bd0ba8cd85212e603dea473bf56df76fe01cff4d33f511e"
)
TOOL_NAMES = {
    "mempalace_add_drawer",
    "mempalace_check_duplicate",
    "mempalace_get_drawer",
    "mempalace_list_drawers",
    "mempalace_list_rooms",
    "mempalace_search",
    "solidstats_edit_drawer_content",
    "solidstats_get_drawer_links",
    "solidstats_change_drawer_link",
}
SERVER_ARGS = [
    "--palace", "/data/palace", "--backend", "qdrant", "--transport", "http",
    "--host", "0.0.0.0", "--port", "8765",
]
REQUEST = """\
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

path, token, body = json.load(sys.stdin)
headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
if token is not None:
    headers["Authorization"] = "Bearer " + token
payload = None if body is None else b'' if body == '' else json.dumps(body).encode()
try:
    response = urlopen(Request("http://127.0.0.1:8765" + path, payload, headers), timeout=25)
except HTTPError as error:
    response = error
with response:
    raw = response.read().decode()
    if response.headers.get_content_type() == "application/json" and raw:
        raw = json.loads(raw)
    print(json.dumps([response.status, raw]))
"""

FAULT_LAUNCHER = """\
import os
from pathlib import Path
import runpy
import sys

sys.argv = sys.argv[1:]
namespace = runpy.run_path(sys.argv[0], run_name="fixture_governance")
marker = Path("/data/palace/.governance-test-fault")

def interrupt(stage):
    if marker.is_file() and marker.read_text() == stage:
        marker.unlink()
        os._exit(79)

writer_class = namespace["Governance"]
original_write = writer_class.write_record
def write(self, col, old, content, **fields):
    interrupt("before_drawer")
    result = original_write(self, col, old, content, **fields)
    interrupt("after_drawer")
    return result
writer_class.write_record = write

links_class = namespace["LinkIndex"]
original_recover = links_class.recover
def recover(self, writer, col):
    with self.transaction() as connection:
        pending = connection.execute("SELECT 1 FROM solidstats_drawer_intent").fetchone()
    result = original_recover(self, writer, col)
    if pending:
        interrupt("after_index")
    return result
links_class.recover = recover

curator_class = namespace["Curator"]
original_step = curator_class.apply_step
def step(self, col, entry):
    result = original_step(self, col, entry)
    if entry["type"] == "retire":
        interrupt("after_curator_retirement")
    return result
curator_class.apply_step = step

backup_class = namespace["BackupProbe"]
original_backup = backup_class.recover
def cleanup(self, col):
    with self.index.transaction() as connection:
        pending = connection.execute("SELECT 1 FROM solidstats_backup_probe_intent").fetchone()
    if pending:
        interrupt("before_backup_cleanup")
    return original_backup(self, col)
backup_class.recover = cleanup

raise SystemExit(namespace["main"]())
"""

PAIRED_RESTORE = """\
import hashlib
import json
from pathlib import Path
import sys
import tarfile
import tempfile

sys.path.insert(0, "/source")
from solidstats_memory_backup_oracle import require_frozen_governance_graph
from unified_memory_recovery import Qdrant, digest, tree_digest
from mempalace.backends.base import BackendMismatchError, PalaceRef
from mempalace.backends.qdrant import QdrantBackend, _QdrantConfig

source_namespace, target_namespace = sys.argv[1:]
original = Path("/frozen/palace")
destination = Path("/data/palace")
if destination.exists():
    raise RuntimeError("Synthetic restore destination must be empty")
backend = QdrantBackend()
palace = PalaceRef(id=str(destination), local_path=str(destination))
url = "http://qdrant:6333"
source_config = _QdrantConfig(url=url, namespace=source_namespace)
target_config = _QdrantConfig(url=url, namespace=target_namespace)
name = "mempalace_drawers"
original_collection = backend._remote_collection_name(palace=palace, collection_name=name, config=source_config)
target_collection = backend._remote_collection_name(palace=palace, collection_name=name, config=target_config)
qdrant = Qdrant(url, "synthetic-isolated")
existing = {row["name"] for row in qdrant.call("GET", "/collections")["collections"]}
if existing != {original_collection} or qdrant.call("GET", "/aliases")["aliases"]:
    raise RuntimeError("Unexpected synthetic collection or alias inventory")
before = qdrant.fingerprint(original_collection)
if before["count"] < 2:
    raise RuntimeError("Restore fixture is incomplete")

with tempfile.TemporaryDirectory() as work:
    package = Path(work)
    require_frozen_governance_graph(original, scratch=package)
    before_tree = tree_digest(original)
    snapshot_info = qdrant.call("POST", "/collections/" + original_collection + "/snapshots")
    snapshot = package / "qdrant.snapshot"
    qdrant.call("GET", "/collections/" + original_collection + "/snapshots/" + snapshot_info["name"], output=snapshot)
    archive_path = package / "mempalace-metadata.tar"
    with tarfile.open(archive_path, "w") as archive:
        archive.add(original, arcname="palace")
    after_tree = tree_digest(original)
    members = {item.name: digest(item) for item in (snapshot, archive_path)}
    manifest = {
        "schema": "solidstats-memory-recurring-backup/v1",
        "backup_id": "isolated-governance-fixture",
        "collection": original_collection,
        "snapshot": snapshot_info["name"],
        "writer_replicas": 1,
        "writer_generation": 1,
        "writer_pods_sha256": hashlib.sha256(b"isolated-governed-writer").hexdigest(),
        "metadata_source_before_sha256": before_tree,
        "metadata_source_after_sha256": after_tree,
        "metadata_archive_sha256": tree_digest(original),
        "members": members,
    }
    manifest_path = package / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, separators=(",", ":"), sort_keys=True) + "\\n")
    checked = dict(members, **{"manifest.json": digest(manifest_path)})
    sums = package / "SHA256SUMS"
    sums.write_text("".join(f"{value}  {filename}\\n" for filename, value in sorted(checked.items())))
    if {item.name for item in package.iterdir()} != {*checked, "SHA256SUMS"}:
        raise RuntimeError("Synthetic paired package inventory differs")
    for line in sums.read_text().splitlines():
        checksum, filename = line.split("  ", 1)
        if digest(package / filename) != checksum:
            raise RuntimeError("Synthetic paired package checksum differs")
    with tarfile.open(archive_path) as archive:
        archive.extractall(destination.parent, filter="data")
    if len({before_tree, after_tree, tree_digest(destination)}) != 1:
        raise RuntimeError("Frozen and restored local metadata tree differs")
    require_frozen_governance_graph(destination, scratch=package)
    try:
        backend._validate_marker_target(palace, target_config)
    except BackendMismatchError:
        pass
    else:
        raise RuntimeError("A different target incorrectly accepted the pre-restore marker")
    if target_collection in {row["name"] for row in qdrant.call("GET", "/collections")["collections"]}:
        raise RuntimeError("The isolated restore target already exists")
    qdrant.recover(target_collection, snapshot)
    if qdrant.fingerprint(target_collection) != before or qdrant.fingerprint(original_collection) != before:
        raise RuntimeError("Restored Qdrant IDs, payloads or vectors differ")
    if qdrant.call("GET", "/aliases")["aliases"]:
        raise RuntimeError("Isolated restore unexpectedly published a collection alias")
    backend._write_marker(palace, target_config)
    backend._validate_marker_target(palace, target_config)

print(json.dumps({"restored": True, "points": before["count"], "alias_published": False}))
"""


def docker(*args, input_text=None, check=True, timeout=40):
    result = subprocess.run(
        ["docker", *args], input=input_text, text=True, capture_output=True,
        encoding="utf-8", check=False, timeout=timeout,
    )
    if check and result.returncode:
        # Docker diagnostics can include argument values. Report the operation
        # and exit status, while explicit synthetic container logs are opt-in.
        raise RuntimeError(f"Local Docker {args[0]} failed ({result.returncode})")
    return result.stdout.strip()


def declared_image(image, digest):
    info = json.loads(docker("image", "inspect", image))[0]
    identities = {info["Id"]}
    identities.update(item.rsplit("@", 1)[-1] for item in info.get("RepoDigests") or [])
    if digest not in identities:
        raise RuntimeError("Local image does not match the independently verified digest")
    return info["Id"]


class Runtime:
    def __init__(self, options, cleanup):
        self.options = options
        self.cleanup = cleanup
        self.name = f"solidstats-governance-{secrets.token_hex(6)}"
        self.qdrant = f"{self.name}-qdrant"
        self.token = secrets.token_hex(24)
        self.backup_token = secrets.token_hex(24)
        self.image = declared_image(options.mempalace_image, options.mempalace_digest)
        qdrant_image = declared_image(QDRANT, QDRANT.rsplit("@", 1)[1])
        docker("network", "create", "--internal", self.name)
        cleanup.callback(docker, "network", "rm", self.name)
        for volume in (self.name, self.qdrant):
            docker("volume", "create", volume)
            cleanup.callback(docker, "volume", "rm", volume)
        docker(
            "run", "--pull=never", "-d", "--name", self.qdrant, "--network", self.name,
            "--network-alias", "qdrant",
            "--mount", f"type=volume,source={self.qdrant},target=/qdrant/storage",
            qdrant_image,
        )
        cleanup.callback(docker, "rm", "-f", self.qdrant)
        docker(
            "run", "--pull=never", "--rm", "--network", "none", "--user", "0:0",
            "--mount", f"type=volume,source={self.name},target=/data",
            "--entrypoint", "sh", self.image, "-ec",
            "mkdir -p /data/palace/.cache/huggingface && chown -R 1000:1000 /data",
        )
        self.start(baseline=True)
        cleanup.callback(docker, "rm", "-f", self.name, check=False)
        self.wait_ready()
        if not self.options.baseline:
            self.seed_archive()
            docker("rm", "-f", self.name)
            self.start()
            self.wait_ready()

    def seed_archive(self):
        fixture = self.tool(
            "mempalace_add_drawer", wing="infrastructure-archive", room="historical",
            content="Synthetic archived deployment history used only for the immutable boundary test.",
            source_file="infrastructure/fixtures/history.md",
        )
        if not fixture.get("success"):
            raise RuntimeError("The native server failed to seed the isolated archive fixture")
        self.archive = self.tool("mempalace_get_drawer", drawer_id=fixture["drawer_id"])

    def start(self, baseline=False, *, volume=None, namespace=None):
        env = {
            "HOME": "/data",
            "HF_HOME": "/opt/mempalace-hf",
            "HF_HUB_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            "MEMPALACE_BACKEND": "qdrant",
            "MEMPALACE_QDRANT_URL": "http://qdrant:6333",
            "MEMPALACE_QDRANT_NAMESPACE": namespace or self.name,
            "MEMPALACE_DATA_DIR": "/data/palace",
            "MEMPALACE_EMBEDDING_DEVICE": "cpu",
            "MEMPALACE_EMBEDDING_MODEL": "embeddinggemma",
            "MEMPALACE_MCP_HTTP_TOKEN": self.token,
            "SOLIDSTATS_BACKUP_PROBE_TOKEN": self.backup_token,
        }
        args = [
            "run", "--pull=never", "-d", "--name", self.name, "--network", self.name,
            "--user", "1000:1000", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--tmpfs", "/tmp:rw",
            "--mount", f"type=volume,source={volume or self.name},target=/data",
        ]
        if baseline:
            command = ["mempalace-mcp"]
        else:
            env["SOLIDSTATS_GOVERNANCE_SHA256"] = hashlib.sha256(GOVERNOR.read_bytes()).hexdigest()
            args += ["--mount", f"type=bind,source={GOVERNOR},target=/governance.py,readonly"]
            command = ["python3", "-B", "-c", FAULT_LAUNCHER, "/governance.py"]
        for key, value in env.items():
            args += ["-e", f"{key}={value}"]
        docker(*args, "--entrypoint", command[0], self.image, *command[1:], *SERVER_ARGS)

    def wait_ready(self):
        deadline = time.monotonic() + 55
        while time.monotonic() < deadline:
            try:
                status, _ = self.http("/healthz", None, None)
                if status == 200:
                    return
            except RuntimeError:
                if docker("inspect", "-f", "{{.State.Running}}", self.name) != "true":
                    break
            time.sleep(0.5)
        if self.options.container_logs:
            print(docker("logs", self.name, check=False), file=sys.stderr)
        raise RuntimeError("Pinned synthetic writer did not reach unauthenticated health")

    def docker_restart(self):
        docker("restart", self.name)
        self.wait_ready()

    def http(self, path, token, body):
        output = docker(
            "exec", "-i", self.name, "python3", "-B", "-c", REQUEST,
            input_text=json.dumps([path, token, body]),
        )
        return json.loads(output)

    def restore_pair(self):
        target = self.name + "-restored"
        docker("stop", self.name)
        if docker("inspect", "-f", "{{.State.Running}}", self.name) != "false":
            raise RuntimeError("The isolated writer was not fenced")
        docker("volume", "create", target)
        self.cleanup.callback(docker, "volume", "rm", target)
        result = docker(
            "run", "--pull=never", "--rm", "--network", self.name, "--user", "0:0",
            "--mount", f"type=volume,source={self.name},target=/frozen,readonly",
            "--mount", f"type=volume,source={target},target=/data",
            "--mount", f"type=bind,source={ROOT / 'scripts'},target=/source,readonly",
            "--entrypoint", "python3", self.image, "-B", "-c", PAIRED_RESTORE, self.name, target,
            timeout=65,
        )
        docker(
            "run", "--pull=never", "--rm", "--network", "none", "--user", "0:0",
            "--mount", f"type=volume,source={target},target=/data",
            "--entrypoint", "chown", self.image, "-R", "1000:1000", "/data",
        )
        docker("rm", self.name)
        self.start(volume=target, namespace=target)
        self.cleanup.callback(docker, "rm", "-f", self.name, check=False)
        self.wait_ready()
        return json.loads(result)

    def arm_fault(self, stage):
        docker("exec", "-i", self.name, "python3", "-B", "-c",
               "from pathlib import Path; import sys; "
               "Path('/data/palace/.governance-test-fault').write_text(sys.stdin.read())",
               input_text=stage)

    def curator(self, actions, digest=None):
        canonical = json.dumps(actions, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        digest = digest or hashlib.sha256(canonical.encode()).hexdigest()
        output = docker(
            "exec", "-i", self.name, "python3", "-B", "/governance.py", "--curator-apply",
            input_text=json.dumps({"actions": actions, "approval_digest": digest}), check=False,
        )
        return json.loads(output)

    def rpc(self, method, params=None):
        status, response = self.http("/mcp", self.token, {
            "jsonrpc": "2.0", "id": 1, "method": method, "params": params or {},
        })
        if status != 200 or not isinstance(response, dict):
            raise RuntimeError(f"Unexpected MCP transport status {status}")
        return response

    def tool(self, name, **arguments):
        reply = self.rpc("tools/call", {"name": name, "arguments": arguments})
        if "error" in reply:
            return reply["error"]
        return json.loads(reply["result"]["content"][0]["text"])


class TransportTests(unittest.TestCase):

    def test_paired_restore_keeps_both_directions_and_archive_identical(self):
        created = FIXTURE.tool(
            "mempalace_add_drawer", wing="devops", room="operations",
            content="Paired package recovery preserves the links and vectors of this unique validation drawer.",
        )
        self.assertTrue(created.get("success"), created)
        source_id = created["drawer_id"]
        target_id = FIXTURE.archive["drawer_id"]
        old = FIXTURE.tool("mempalace_get_drawer", drawer_id=source_id)
        result = FIXTURE.tool(
            "solidstats_change_drawer_link", source_drawer_id=source_id,
            expected_revision=old["revision"], target_drawer_id=target_id,
            relation_type="supports", action="add",
            explanation="Evidence is mirrored by solid-stats/infrastructure@current:docs/runtime.md.",
        )
        self.assertTrue(result.get("success"), result)

        def observe():
            return (
                FIXTURE.tool("mempalace_get_drawer", drawer_id=source_id),
                FIXTURE.tool("mempalace_get_drawer", drawer_id=target_id),
                FIXTURE.tool("solidstats_get_drawer_links", drawer_id=source_id),
                FIXTURE.tool("solidstats_get_drawer_links", drawer_id=target_id),
            )

        before = observe()
        self.assertEqual(len(before[2]["outgoing"]), 1)
        self.assertIn(before[2]["outgoing"][0], before[3]["incoming"])
        evidence = FIXTURE.restore_pair()
        self.assertTrue(evidence["restored"])
        self.assertFalse(evidence["alias_published"])
        self.assertGreaterEqual(evidence["points"], 2)
        self.assertEqual(observe(), before)
        FIXTURE.docker_restart()
        self.assertEqual(observe(), before)
        route = "/internal/backup-writer-check"
        self.assertEqual(FIXTURE.http(route, FIXTURE.backup_token, "")[0], 200)

    def test_scoped_registry(self):
        initialized = FIXTURE.rpc("initialize", {"protocolVersion": "2025-03-26"})
        self.assertEqual(initialized["result"]["serverInfo"]["version"], "3.11.0")
        names = {tool["name"] for tool in FIXTURE.rpc("tools/list")["result"]["tools"]}
        self.assertEqual(names, TOOL_NAMES, "interactive server registry must be the exact allowlist")

    def test_direct_call_and_bearer_boundaries(self):
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        for token in (None, "invalid-synthetic-bearer"):
            self.assertEqual(FIXTURE.http("/mcp", token, request)[0], 401)
        self.assertEqual(FIXTURE.http("/healthz", None, None)[0], 200)
        for name in ("mempalace_update_drawer", "mempalace_delete_drawer", "mempalace_kg_add"):
            reply = FIXTURE.rpc("tools/call", {"name": name, "arguments": {}})
            self.assertEqual(reply["error"]["code"], -32601)

    def test_exact_content_edit_compare_and_set(self):
        content = "A synthetic project finding for the revision persistence case."
        created = FIXTURE.tool(
            "mempalace_add_drawer", wing="devops", room="decisions", content=content,
        )
        self.assertTrue(created["success"], created)
        drawer_id = created["drawer_id"]
        old = FIXTURE.tool("mempalace_get_drawer", drawer_id=drawer_id)
        self.assertEqual(old["content"], content)
        self.assertIn("revision", old, "an exact read must return the current revision")
        replacements = [content + "\nFirst revision.", content + "\nSecond revision."]
        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(
                lambda value: FIXTURE.tool(
                    "solidstats_edit_drawer_content", drawer_id=drawer_id,
                    expected_revision=old["revision"], content=value,
                ),
                replacements,
            ))
        self.assertEqual(sum(result.get("success") is True for result in outcomes), 1)
        self.assertIn("revision_conflict", [result.get("code") for result in outcomes])
        changed = FIXTURE.tool("mempalace_get_drawer", drawer_id=drawer_id)
        self.assertIn(changed["content"], replacements)
        for key in ("drawer_id", "wing", "room"):
            self.assertEqual(old[key], changed[key])
        self.assertEqual(old["metadata"], changed["metadata"])
        restored = FIXTURE.tool(
            "solidstats_edit_drawer_content", drawer_id=drawer_id,
            expected_revision=changed["revision"], content=content,
        )
        self.assertTrue(restored["success"], restored)
        FIXTURE.docker_restart()
        latest = FIXTURE.tool("mempalace_get_drawer", drawer_id=drawer_id)
        self.assertEqual(latest["content"], content)
        self.assertNotIn(latest["revision"], (old["revision"], changed["revision"]))
        stale = FIXTURE.tool(
            "solidstats_edit_drawer_content", drawer_id=drawer_id,
            expected_revision=old["revision"], content=replacements[0],
        )
        self.assertEqual(stale["code"], "revision_conflict")

    def test_current_revision_preserves_existing_correction_history(self):
        content = (
            "Task: Keep the same decision\n"
            "Sources:\n"
            "- solid-stats/infrastructure@abc:path\n"
            "Revisions:\n"
            "- corrected typo at r1\n"
            "Decision: remain isolated"
        )
        created = FIXTURE.tool(
            "mempalace_add_drawer", wing="devops", room="decisions", content=content,
        )
        self.assertTrue(created.get("success"), created)
        drawer_id = created["drawer_id"]
        old = FIXTURE.tool("mempalace_get_drawer", drawer_id=drawer_id)
        self.assertEqual(old["content"], content)

        def edit(record, body):
            return FIXTURE.tool(
                "solidstats_edit_drawer_content", drawer_id=drawer_id,
                expected_revision=record["revision"], content=body,
            )

        invalid_history = {
            "omission": content.replace("Revisions:\n- corrected typo at r1\n", ""),
            "replacement": content.replace("corrected typo at r1", "different event at r2"),
            "truncation": content.replace("corrected typo at r1", "corrected typo"),
            "duplicate": content.replace("Decision:", "Revisions:\n- another version\nDecision:"),
        }
        for scenario, candidate in invalid_history.items():
            with self.subTest(scenario=scenario):
                self.assertEqual(edit(old, candidate).get("code"), "protected_field")
                self.assertEqual(FIXTURE.tool("mempalace_get_drawer", drawer_id=drawer_id), old)

        appended = content.replace("Decision:", "- clarified scope at r2\nDecision:")
        outcome = edit(old, appended)
        self.assertTrue(outcome.get("success"), outcome)
        latest = FIXTURE.tool("mempalace_get_drawer", drawer_id=drawer_id)
        self.assertEqual(latest["content"], appended)
        self.assertNotEqual(latest["revision"], old["revision"])

        legitimate = appended.replace("remain isolated", "retain the existing isolation")
        outcome = edit(latest, legitimate)
        self.assertTrue(outcome.get("success"), outcome)
        final = FIXTURE.tool("mempalace_get_drawer", drawer_id=drawer_id)
        self.assertEqual(final["content"], legitimate)
        for key in ("drawer_id", "wing", "room", "metadata"):
            self.assertEqual(final[key], old[key])

    def test_immutable_archive_and_legacy_chunk_metadata(self):
        archive = FIXTURE.tool("mempalace_get_drawer", drawer_id=FIXTURE.archive["drawer_id"])
        self.assertEqual({key: value for key, value in archive.items() if key != "revision"},
                         FIXTURE.archive)
        edit = FIXTURE.tool(
            "solidstats_edit_drawer_content", drawer_id=archive["drawer_id"],
            expected_revision=archive["revision"], content="Unauthorised archive replacement.",
        )
        self.assertEqual(edit["code"], "wrong_destination")
        self.assertEqual(FIXTURE.tool("mempalace_get_drawer", drawer_id=archive["drawer_id"]), archive)

        content = "Classification: manual\nSources: solid-stats/infrastructure@fixture:docs/runbook.md\n"
        content += "The synthetic helmchart verifies metadata correspondence at the chunk boundary. " * 22
        created = FIXTURE.tool("mempalace_add_drawer", wing="frontend", room="operations", content=content)
        self.assertTrue(created["success"], created)
        old = FIXTURE.tool("mempalace_get_drawer", drawer_id=created["drawer_id"])
        self.assertGreater(old["chunks"], 1)
        self.assertEqual(FIXTURE.tool("mempalace_get_drawer", drawer_id=old["chunk_ids"][0])["code"],
                         "invalid_input")
        protected_edit = FIXTURE.tool(
            "solidstats_edit_drawer_content", drawer_id=old["drawer_id"],
            expected_revision=old["revision"], content=content.replace("manual", "automated"),
        )
        self.assertEqual(protected_edit["code"], "protected_field")
        new_content = content.replace("synthetic helmchart", "synthetic deployment")
        new = FIXTURE.tool(
            "solidstats_edit_drawer_content", drawer_id=old["drawer_id"],
            expected_revision=old["revision"], content=new_content,
        )
        self.assertTrue(new["success"], new)
        self.assertEqual(new["content"], new_content)
        self.assertEqual(new["chunk_ids"], old["chunk_ids"])
        self.assertEqual(new["metadata"], old["metadata"])

    def test_links_both_directions(self):
        created = FIXTURE.tool(
            "mempalace_add_drawer", wing="devops", room="operations",
            content="Synthetic non-redundant retained archive relationship for deployment records.",
        )
        self.assertTrue(created["success"], created)
        source = FIXTURE.tool("mempalace_get_drawer", drawer_id=created["drawer_id"])
        target_id = FIXTURE.archive["drawer_id"]
        change = FIXTURE.tool(
            "solidstats_change_drawer_link", source_drawer_id=source["drawer_id"],
            expected_revision=source["revision"], target_drawer_id=target_id,
            relation_type="applies_to", action="add",
            explanation="Confirmed against solid-stats/infrastructure@current:docs/runtime.md.",
        )
        self.assertTrue(change.get("success"), "the active writer must create the exact archive link")
        outgoing = FIXTURE.tool("solidstats_get_drawer_links", drawer_id=source["drawer_id"])
        incoming = FIXTURE.tool("solidstats_get_drawer_links", drawer_id=target_id)
        self.assertEqual(len(outgoing["outgoing"]), 1)
        self.assertEqual(outgoing["outgoing"], [
            link for link in incoming["incoming"] if link["source_drawer_id"] == source["drawer_id"]
        ])
        self.assertEqual(outgoing["outgoing"][0]["target_drawer_id"], target_id)
        self.assertEqual(outgoing["outgoing"][0]["relation_type"], "applies_to")
        archive = FIXTURE.tool("mempalace_get_drawer", drawer_id=target_id)
        self.assertEqual({key: value for key, value in archive.items() if key != "revision"},
                         FIXTURE.archive)
        FIXTURE.docker_restart()
        self.assertEqual(FIXTURE.tool("solidstats_get_drawer_links", drawer_id=target_id), incoming)
        retire = FIXTURE.tool(
            "solidstats_change_drawer_link", source_drawer_id=source["drawer_id"],
            expected_revision=change["revision"], target_drawer_id=target_id,
            relation_type="applies_to", action="retire",
        )
        self.assertTrue(retire.get("success"), retire)
        self.assertNotIn(source["drawer_id"], [
            link["source_drawer_id"]
            for link in FIXTURE.tool("solidstats_get_drawer_links", drawer_id=target_id)["incoming"]
        ])


    def test_interrupted_link_projection_reconciles_exact_state(self):
        created = FIXTURE.tool(
            "mempalace_add_drawer", wing="devops", room="operations",
            content="One synthetic recovery scenario writes and indexes an archive relation in stages.",
        )
        self.assertTrue(created.get("success"), created)
        source_id = created["drawer_id"]
        target_id = FIXTURE.archive["drawer_id"]
        outcomes = {"before_drawer": 0, "after_drawer": 1, "after_index": 2}
        for stage, count in outcomes.items():
            source = FIXTURE.tool("mempalace_get_drawer", drawer_id=source_id)
            FIXTURE.arm_fault(stage)
            with self.assertRaises(RuntimeError):
                FIXTURE.tool(
                    "solidstats_change_drawer_link", source_drawer_id=source_id,
                    expected_revision=source["revision"], target_drawer_id=target_id,
                    relation_type=stage, action="add",
                    explanation="Verified via solid-stats/infrastructure@current:docs/runtime.md.",
                )
            FIXTURE.docker_restart()
            outgoing = FIXTURE.tool("solidstats_get_drawer_links", drawer_id=source_id)["outgoing"]
            incoming = FIXTURE.tool("solidstats_get_drawer_links", drawer_id=target_id)["incoming"]
            self.assertEqual(len(outgoing), count)
            self.assertEqual(outgoing, [link for link in incoming if link["source_drawer_id"] == source_id])

    def test_interrupted_backup_fixture_cleanup_resumes_before_health(self):
        route = "/internal/backup-writer-check"
        before = FIXTURE.tool("mempalace_list_drawers", wing="devops", limit=30)
        FIXTURE.arm_fault("before_backup_cleanup")
        with self.assertRaises(RuntimeError):
            FIXTURE.http(route, FIXTURE.backup_token, "")
        FIXTURE.docker_restart()
        self.assertEqual(FIXTURE.tool("mempalace_list_drawers", wing="devops", limit=30), before)
        self.assertEqual(FIXTURE.http(route, FIXTURE.backup_token, "")[0], 200)

    def test_backup_only_role_and_exact_fixture_cleanup(self):
        route = "/internal/backup-writer-check"
        for token in (None, FIXTURE.token, "unrelated-synthetic-credential"):
            self.assertEqual(FIXTURE.http(route, token, "")[0], 401)
        self.assertEqual(FIXTURE.http(route, FIXTURE.backup_token, {"drawer_id": "forged"})[0], 400)
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        self.assertEqual(FIXTURE.http("/mcp", FIXTURE.backup_token, request)[0], 401)
        before = FIXTURE.tool("mempalace_list_drawers", wing="devops", limit=30)
        status, evidence = FIXTURE.http(route, FIXTURE.backup_token, "")
        self.assertEqual(status, 200)
        self.assertEqual(evidence, {
            "success": True,
            "checks": ["created", "read", "scope", "deleted", "absent"],
        })
        after = FIXTURE.tool("mempalace_list_drawers", wing="devops", limit=30)
        self.assertEqual(before, after)

    def test_curator_binds_exact_actions_and_archive_boundary(self):
        def create(body, room="migrations"):
            created = FIXTURE.tool("mempalace_add_drawer", wing="devops", room=room, content=body)
            self.assertTrue(created.get("success"), created)
            return FIXTURE.tool("mempalace_get_drawer", drawer_id=created["drawer_id"])

        def action(kind, drawer, **fields):
            return {
                "action": kind, "drawer_id": drawer["drawer_id"],
                "expected_revision": drawer["revision"], "reason": "Synthetic approved check",
                "retire": [], **fields,
            }

        source = create("The temporary sentinel is suitable for the curator role transition check.")
        move = action("relocate", source, destination={"wing": "devops", "room": "incidents"})
        self.assertEqual(FIXTURE.curator([move], "0" * 64)["code"], "approval_mismatch")
        self.assertEqual(FIXTURE.tool("mempalace_get_drawer", drawer_id=source["drawer_id"]), source)
        tool = FIXTURE.rpc("tools/call", {"name": "solidstats_curator_apply", "arguments": {}})
        self.assertEqual(tool["error"]["code"], -32601)
        self.assertTrue(FIXTURE.curator([move]).get("success"))
        self.assertEqual(FIXTURE.curator([move])["code"], "approval_replayed")
        relocated = FIXTURE.tool("mempalace_get_drawer", drawer_id=source["drawer_id"])
        self.assertEqual(relocated["room"], "incidents")
        self.assertEqual(relocated["content"], source["content"])
        self.assertEqual(FIXTURE.curator([action("invalidate", source)])["code"], "revision_conflict")
        self.assertTrue(FIXTURE.curator([action("invalidate", relocated)]).get("success"))
        invalidated = FIXTURE.tool("mempalace_get_drawer", drawer_id=source["drawer_id"])
        self.assertEqual(invalidated["code"], "wrong_destination")
        public = FIXTURE.tool("mempalace_list_drawers", wing="devops", room="incidents", limit=30)
        self.assertNotIn(source["drawer_id"], [item["drawer_id"] for item in public["drawers"]])
        similar = FIXTURE.tool("mempalace_check_duplicate", content=source["content"])
        self.assertTrue(all(item["id"] != source["drawer_id"] for item in similar["matches"]))

        target = create("The unneeded ephemeral sample is distinct from the original role transition sentinel.")
        archive = FIXTURE.tool("mempalace_get_drawer", drawer_id=FIXTURE.archive["drawer_id"])
        self.assertEqual(FIXTURE.curator([action("delete", archive)])["code"], "wrong_destination")
        owner = create("One live worker guard owns an incoming navigation line before deletion.", "conventions")
        linked = FIXTURE.tool(
            "solidstats_change_drawer_link", source_drawer_id=owner["drawer_id"],
            expected_revision=owner["revision"], relation_type="applies_to",
            target_drawer_id=target["drawer_id"], action="add",
            explanation="The owning row proves the active relationship during exact delete acceptance.",
        )
        self.assertTrue(linked.get("success"), linked)
        self.assertEqual(FIXTURE.curator([action("delete", target)])["code"], "approval_mismatch")
        deletion = action("delete", target, retire=[{
            "source_drawer_id": linked["drawer_id"], "target_drawer_id": target["drawer_id"],
            "relation_type": "applies_to", "expected_revision": linked["revision"],
        }])
        FIXTURE.arm_fault("after_curator_retirement")
        with self.assertRaises(ValueError):
            FIXTURE.curator([deletion])
        FIXTURE.docker_restart()
        self.assertEqual(FIXTURE.curator([deletion])["code"], "approval_replayed")
        self.assertEqual(FIXTURE.tool("mempalace_get_drawer", drawer_id=target["drawer_id"])["code"],
                         "missing_record")
        self.assertEqual(FIXTURE.tool("solidstats_get_drawer_links", drawer_id=owner["drawer_id"])["outgoing"], [])
        self.assertEqual(FIXTURE.tool("mempalace_get_drawer", drawer_id=archive["drawer_id"]), archive)

    def test_invalid_destinations_and_duplicate_prevention(self):
        content = "A synthetic duplicate for the isolated concurrency acceptance."
        for wing, room in (("devops", "uat-caller"), ("infrastructure-archive", "decisions"),
                           ("personal", "decisions"), ("DevOps", "decisions")):
            outcome = FIXTURE.tool("mempalace_add_drawer", wing=wing, room=room, content=content)
            self.assertEqual(outcome.get("code"), "wrong_destination")
        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(
                lambda _: FIXTURE.tool(
                    "mempalace_add_drawer", wing="devops", room="contracts", content=content,
                ),
                range(2),
            ))
        self.assertTrue(outcomes[0].get("success") or outcomes[1].get("success"), outcomes)
        drawers = FIXTURE.tool("mempalace_list_drawers", wing="devops", room="contracts", limit=20)
        self.assertEqual(drawers["total"], 1)


class SourceTests(unittest.TestCase):
    def test_fixture_images_and_lifecycle_boundaries(self):
        writer = (ROOT / "k8s/memory/20-mempalace.yaml").read_text(encoding="utf-8")
        qdrant = (ROOT / "k8s/memory/10-qdrant.yaml").read_text(encoding="utf-8")
        self.assertIn("type: Recreate", writer)
        self.assertIn("replicas: 1", writer)
        self.assertIn(QDRANT, qdrant)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated", action="store_true")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--mempalace-image")
    parser.add_argument("--mempalace-digest")
    parser.add_argument("--container-logs", action="store_true")
    options, unittest_args = parser.parse_known_args()
    if not options.isolated:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(SourceTests)
        return int(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
    if not (options.mempalace_image and options.mempalace_digest):
        parser.error("--isolated requires --mempalace-image and --mempalace-digest")
    global FIXTURE
    with ExitStack() as cleanup:
        FIXTURE = Runtime(options, cleanup)
        tests = unittest_args or ["TransportTests"]
        return int(not unittest.main(argv=[sys.argv[0], *tests], exit=False, verbosity=2)
                   .result.wasSuccessful())


if __name__ == "__main__":
    sys.exit(main())
