"""Run the collection's real WAR transfer and restart tasks against two localhost aliases."""

import getpass
import grp
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TESTS = Path(__file__).resolve().parent


class WarRolloutTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.events = self.root / "events"
        self.events.touch()
        self.payload = {"primary": b"new core", "agent": b"new agent"}
        self.primary_ready = True
        self.role_wars = {
            "Artemis.war": b"universal",
            "Artemis-core.war": b"new core",
            "Artemis-buildagent.war": b"new agent",
            "Artemis-aiworker.war": b"new worker",
        }
        self.manifest = self.manifest_for(self.role_wars)
        case = self

        class Endpoint(BaseHTTPRequestHandler):
            def do_GET(self):
                status = 200
                if self.path == "/balanced/management/info":
                    with case.events.open("a") as events:
                        events.write("load balancer healthy\n")
                    data = b"{}"
                elif self.path == "/management/info":
                    with case.events.open("a") as events:
                        events.write("primary info available\n")
                    data = b"{}"
                elif self.path in ("/management/health/readiness", "/custom/ready"):
                    with case.events.open("a") as events:
                        if case.primary_ready:
                            events.write("primary healthy\n")
                        else:
                            events.write("primary unavailable\n")
                            status = 503
                            case.primary_ready = True
                    data = b"{}"
                elif self.path.startswith("/release/10.9/"):
                    name = self.path.removeprefix("/release/10.9/")
                    if name == "SHA256SUMS":
                        data = case.manifest.encode()
                        status = 200 if case.manifest else 404
                    else:
                        data = case.role_wars[name]
                else:
                    data = case.payload[self.path.removeprefix("/")]
                self.send_response(status)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Endpoint)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"
        for host, data in self.payload.items():
            directory = self.root / host
            directory.mkdir()
            (directory / "artemis.war").write_bytes(b"previous")
            (directory / "source.war").write_bytes(data)
        self.dist = self.root / "dist"
        self.dist.mkdir()
        for name, data in self.role_wars.items():
            (self.dist / name).write_bytes(data)
        (self.dist / "SHA256SUMS").write_text(self.manifest)

    @staticmethod
    def manifest_for(files):
        return "".join(
            f"{hashlib.sha256(data).hexdigest()}  {name}\n"
            for name, data in files.items()
        )

    def deploy(
        self,
        *,
        release=False,
        release_version="10.9",
        universal_rollback=False,
        wrong_digest=False,
        fail_primary=False,
        download=True,
        custom_health_path=False,
        role_wars=False,
        variant="auto",
        agent_is_aiworker=False,
    ):
        hosts = {}
        for host, data in self.payload.items():
            directory = self.root / host
            hosts[host] = {
                "artemis_working_directory": str(directory),
                "artemis_version": (
                    release_version if release else str(directory / "source.war")
                ),
                "artemis_war_url": self.url + "/" + host,
            }
            if role_wars:
                # The role picks the URL, local file and digest from the release or directory on its own.
                hosts[host] = {
                    "artemis_working_directory": str(directory),
                    "artemis_version": release_version if release else str(self.dist),
                    "artemis_war_variant": variant,
                    "continuous_integration": {
                        "localci": {
                            "is_core_node": host == "primary",
                            "is_build_agent": host == "agent" and not agent_is_aiworker,
                        }
                    },
                }
                if host == "agent" and agent_is_aiworker:
                    hosts[host]["artemis_is_aiworker"] = True
                if host == "primary":
                    hosts[host]["node_id"] = 1
                continue
            # Standalone deployments can omit the digest. The inventory wrapper supplies it for each verified artifact.
            if host == "agent":
                expected = b"preflight bytes" if wrong_digest else data
                hosts[host]["artemis_war_checksum"] = (
                    "sha256:" + hashlib.sha256(expected).hexdigest()
                )
            else:
                hosts[host]["node_id"] = 1
        inventory = self.root / "hosts.yml"
        inventory.write_text(json.dumps({"all": {"hosts": hosts}}))
        variables = {
            "ansible_connection": "local",
            "ansible_become": False,
            "ansible_python_interpreter": sys.executable,
            "artemis_deployment_user_name": getpass.getuser(),
            "artemis_user_name": getpass.getuser(),
            "artemis_user_group": grp.getgrgid(os.getgid()).gr_name,
            "artemis_server_url": self.url + "/balanced",
            "artemis_server_port": urlsplit(self.url).port,
            "restart_artemis": True,
            "download_artemis_application": download,
        }
        if role_wars:
            variables["artemis_war_release_base"] = (
                self.url + "/release/{{ artemis_version }}"
            )
        if universal_rollback:
            variables["artemis_universal_rollback"] = True
        if custom_health_path:
            variables["artemis_primary_health_url"] = self.url + "/custom/ready"
        play = {
            "name": "Exercise the systemd rollout locally",
            "hosts": "all",
            "gather_facts": False,
            "vars": variables,
            "module_defaults": {
                "ansible.builtin.service": {"use": "war_fixture_service"}
            },
            "environment": {
                "http_proxy": "http://127.0.0.1:1",
                "https_proxy": "http://127.0.0.1:1",
                "no_proxy": "localhost,127.0.0.1",
                "WAR_FIXTURE_HOST": "{{ inventory_hostname }}",
                "WAR_FIXTURE_EVENTS": str(self.events),
                "WAR_FIXTURE_FAIL_PRIMARY": "yes" if fail_primary else "no",
            },
            "tasks": [
                {
                    "name": "Restart Artemis",
                    "ansible.builtin.include_role": {
                        "name": "artemis",
                        "tasks_from": "restart_artemis",
                    },
                }
            ],
        }
        playbook = self.root / "deploy.yml"
        playbook.write_text(json.dumps([play]))
        return subprocess.run(
            ["ansible-playbook", "-i", str(inventory), str(playbook)],
            cwd=self.root,
            env={
                **os.environ,
                "ANSIBLE_ROLES_PATH": str(TESTS.parent / "roles"),
                "ANSIBLE_LIBRARY": str(TESTS / "library"),
                "ANSIBLE_NOCOLOR": "1",
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=180,
        )

    def assert_staging_failed(self, run, reason):
        self.assertNotEqual(run.returncode, 0, run.stdout)
        self.assertIn(reason, run.stdout.lower())
        self.assertEqual(self.events.read_text(), "", run.stdout)
        for host in self.payload:
            self.assertEqual(
                (self.root / host / "artemis.war").read_bytes(), b"previous"
            )

    def assert_installed(self, expected):
        for host, name in expected.items():
            self.assertEqual(
                (self.root / host / "artemis.war").read_bytes(), self.role_wars[name]
            )

    def test_release_installs_the_war_of_each_node_role(self):
        run = self.deploy(release=True, role_wars=True)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assert_installed(
            {"primary": "Artemis-core.war", "agent": "Artemis-buildagent.war"}
        )

    def test_local_directory_installs_the_war_of_each_node_role(self):
        run = self.deploy(role_wars=True)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assert_installed(
            {"primary": "Artemis-core.war", "agent": "Artemis-buildagent.war"}
        )

    def test_release_installs_the_worker_war_on_an_ai_worker_node(self):
        run = self.deploy(release=True, role_wars=True, agent_is_aiworker=True)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assert_installed(
            {"primary": "Artemis-core.war", "agent": "Artemis-aiworker.war"}
        )

    def test_ai_worker_node_rejects_the_core_war(self):
        self.assert_staging_failed(
            self.deploy(
                release=True, role_wars=True, agent_is_aiworker=True, variant="core"
            ),
            "an ai worker node runs the aiworker or the universal war",
        )

    def test_universal_variant_from_a_role_war_release(self):
        run = self.deploy(release=True, role_wars=True, variant="universal")
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assert_installed({"primary": "Artemis.war", "agent": "Artemis.war"})

    def test_role_war_needs_a_manifest_entry(self):
        self.manifest = self.manifest_for(
            {"Artemis-core.war": self.role_wars["Artemis-core.war"]}
        )
        self.assert_staging_failed(
            self.deploy(release=True, role_wars=True), "no unique sha256sums entry"
        )

    def test_release_without_manifest_rejects_role_wars(self):
        self.manifest = ""
        self.assert_staging_failed(
            self.deploy(release=True, role_wars=True), "no unique sha256sums entry"
        )

    def test_release_download_checks_the_manifest_digest(self):
        self.manifest = self.manifest_for(
            {**self.role_wars, "Artemis-buildagent.war": b"other bytes"}
        )
        self.assert_staging_failed(
            self.deploy(release=True, role_wars=True), "checksum"
        )

    def test_universal_release_checks_a_published_digest(self):
        self.manifest = self.manifest_for({"Artemis.war": b"other bytes"})
        self.assert_staging_failed(
            self.deploy(release=True, role_wars=True, variant="universal"), "checksum"
        )

    def test_local_directory_checks_the_manifest_digest(self):
        (self.dist / "Artemis-core.war").write_bytes(b"tampered")
        self.assert_staging_failed(
            self.deploy(role_wars=True), "the staged war does not match"
        )

    def test_bad_secondary_release_stays_online(self):
        self.assert_staging_failed(
            self.deploy(release=True, wrong_digest=True), "checksum"
        )

    def test_local_transfer_uses_verified_source_digest(self):
        self.assert_staging_failed(
            self.deploy(wrong_digest=True), "the staged war does not match"
        )

    def test_successful_update(self):
        # Give rsync an equal-size/equal-time stale target.
        for host, data in self.payload.items():
            directory = self.root / host
            (directory / "artemis.war.new").write_bytes(b"x" * len(data))
            shutil.copystat(directory / "source.war", directory / "artemis.war.new")
        self.primary_ready = False
        run = self.deploy()
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertEqual(
            self.events.read_text().splitlines(),
            [
                "agent stopped",
                "primary stopped",
                "primary restarted",
                "primary unavailable",
                "primary healthy",
                "agent restarted",
            ],
        )
        for host, data in self.payload.items():
            self.assertEqual((self.root / host / "artemis.war").read_bytes(), data)
            self.assertEqual(
                (self.root / host / "artemis.war.old").read_bytes(), b"previous"
            )

    def test_healthy_load_balancer_cannot_release_secondaries(self):
        self.primary_ready = False
        run = self.deploy(release=True, custom_health_path=True)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertEqual(
            self.events.read_text().splitlines(),
            [
                "agent stopped",
                "primary stopped",
                "primary restarted",
                "primary unavailable",
                "primary healthy",
                "agent restarted",
            ],
        )

    def test_failed_primary_holds_other_nodes_stopped(self):
        run = self.deploy(fail_primary=True)
        self.assertNotEqual(run.returncode, 0, run.stdout)
        self.assertIn("simulated primary startup failure", run.stdout)
        self.assertEqual(
            self.events.read_text().splitlines(),
            ["agent stopped", "primary stopped", "primary restarted"],
        )

        retry = self.deploy()
        self.assertEqual(retry.returncode, 0, retry.stdout)
        for host in self.payload:
            self.assertEqual(
                (self.root / host / "artemis.war.old").read_bytes(), b"previous"
            )

    def test_old_release_rollback_uses_its_public_endpoint(self):
        run = self.deploy(release=True, release_version="9.2")
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertEqual(
            self.events.read_text().splitlines()[-2:],
            ["primary info available", "agent restarted"],
        )

    def test_unversioned_universal_rollback_uses_legacy_endpoint(self):
        run = self.deploy(universal_rollback=True)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertEqual(
            self.events.read_text().splitlines()[-2:],
            ["primary info available", "agent restarted"],
        )

    def test_modern_tagged_universal_rollback_waits_for_readiness(self):
        run = self.deploy(release=True, universal_rollback=True)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertEqual(
            self.events.read_text().splitlines()[-2:],
            ["primary healthy", "agent restarted"],
        )

    def test_restart_without_download(self):
        run = self.deploy(download=False)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertEqual(
            self.events.read_text().splitlines(),
            [
                "agent stopped",
                "primary stopped",
                "primary restarted",
                "primary healthy",
                "agent restarted",
            ],
        )
        for host in self.payload:
            self.assertEqual(
                (self.root / host / "artemis.war").read_bytes(), b"previous"
            )
            self.assertFalse((self.root / host / "artemis.war.new").exists())


if __name__ == "__main__":
    unittest.main()
