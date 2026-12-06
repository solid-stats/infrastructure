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
payload = None if body is None else json.dumps(body).encode()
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

    def start(self, baseline=False):
        env = {
            "HOME": "/data",
            "HF_HOME": "/opt/mempalace-hf",
            "HF_HUB_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            "MEMPALACE_BACKEND": "qdrant",
            "MEMPALACE_QDRANT_URL": "http://qdrant:6333",
            "MEMPALACE_QDRANT_NAMESPACE": self.name,
            "MEMPALACE_DATA_DIR": "/data/palace",
            "MEMPALACE_EMBEDDING_DEVICE": "cpu",
            "MEMPALACE_EMBEDDING_MODEL": "embeddinggemma",
            "MEMPALACE_MCP_HTTP_TOKEN": self.token,
        }
        args = [
            "run", "--pull=never", "-d", "--name", self.name, "--network", self.name,
            "--user", "1000:1000", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--tmpfs", "/tmp:rw",
            "--mount", f"type=volume,source={self.name},target=/data",
        ]
        if baseline:
            command = ["mempalace-mcp"]
        else:
            env["SOLIDSTATS_GOVERNANCE_SHA256"] = hashlib.sha256(GOVERNOR.read_bytes()).hexdigest()
            args += ["--mount", f"type=bind,source={GOVERNOR},target=/governance.py,readonly"]
            command = ["python3", "-B", "/governance.py"]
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
        self.assertEqual(outgoing["outgoing"], incoming["incoming"])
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
        self.assertEqual(FIXTURE.tool("solidstats_get_drawer_links", drawer_id=target_id)["incoming"], [])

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
