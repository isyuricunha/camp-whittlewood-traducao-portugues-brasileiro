from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit

import test_deployment
from deployment import build
from release import Github, notes, publish
from toolkit import digest, line


class SimulatedGithub:
    def __init__(self, root):
        self.root = root
        self.releases = {}
        self.tags = {}
        self.assets = {}
        self.requests = []
        self.interrupt_publish = False

    def request(self, request, timeout):
        uri = urlsplit(request.full_url)
        method = request.method
        path = uri.path
        base = "/repos/fixture/camp"
        self.requests.append((method, uri.hostname, path, uri.query))
        if not request.get_header("Authorization"):
            raise AssertionError("Authorization ausente")
        if path == base and method == "GET":
            result = {"default_branch": "main"}
        elif path == base + "/commits/main" and method == "GET":
            result = {"sha": self.tip}
        elif path.startswith(base + "/commits/v") and method == "GET":
            result = {"sha": self.tags[path.rsplit("/", 1)[1]]}
        elif path == base + "/releases":
            if method == "GET":
                result = list(self.releases.values())
            else:
                result = json.loads(request.data)
                result["id"] = len(self.releases) + 1
                self.releases[result["id"]] = result
        elif path.startswith(base + "/git/ref/tags/"):
            tag = path.rsplit("/", 1)[1]
            if tag not in self.tags:
                raise HTTPError(request.full_url, 404, "fixture missing", {}, None)
            result = {"object": {"type": "commit", "sha": self.tags[tag]}}
        elif path.startswith(base + "/releases/"):
            number = int(path.split("/")[5])
            if path.endswith("/assets"):
                if method == "POST":
                    assert uri.hostname == "uploads.github.com" and uri.query == "name=PTBR.zip"
                    result = {"name": "PTBR.zip", "size": len(request.data), "state": "uploaded",
                              "digest": "sha256:" + sha256(request.data).hexdigest()}
                    self.assets[number] = [result]
                else:
                    result = self.assets.get(number, [])
            else:
                result = self.releases[number]
                if method == "PATCH":
                    if self.interrupt_publish:
                        self.interrupt_publish = False
                        raise HTTPError(request.full_url, 503, "Interrupted", {}, None)
                    result.update(json.loads(request.data))
                    tag = result["tag_name"]
                    self.tags[tag] = result["target_commitish"]
                    subprocess.run(["git", "-C", str(self.root), "tag", tag, self.tags[tag]], check=True)
        else:
            raise AssertionError((method, path))
        return BytesIO(json.dumps(result).encode())


class GithubReleaseTest(unittest.TestCase):
    def commit(self, root):
        subprocess.run(["git", "-C", str(root), "add", "."], check=True)
        subprocess.run(["git", "-C", str(root), "-c", "user.name=Fixture", "-c",
                        "user.email=fixture@example.invalid", "commit", "-qm", "Fixture"], check=True)
        return subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"]).decode().strip()

    def test_two_releases_retry_and_unexpected_asset(self):
        deployment = test_deployment.DeploymentTest()
        deployment.setUp()
        self.addCleanup(deployment.doCleanups)
        root = deployment.root
        (root / ".gitignore").write_text(".translation-state/\n")
        subprocess.run(["git", "-C", str(root), "init", "-qb", "main"], check=True)
        server = SimulatedGithub(root)
        api = Github("fixture/camp", "mock-token", server.request)

        def run():
            return publish(root, api, server.tip, "refs/heads/main", deployment.check, line, digest)

        with patch("deployment.rewrite_strings", return_value=b"native fixture one"):
            build(root, deployment.source, [], deployment.check, line, digest)
        server.tip = self.commit(root)
        server.interrupt_publish = True
        with self.assertRaisesRegex(ValueError, "HTTP 503"):
            run()
        self.assertTrue(server.releases[1]["draft"])
        self.assertEqual(len(server.assets[1]), 1)
        self.assertEqual(run(), {"unchanged": False, "tag": "v1.0.0"})
        self.assertEqual(len(server.releases), 1)
        self.assertEqual(sum(call[1] == "uploads.github.com" for call in server.requests), 1)
        self.assertEqual(run(), {"unchanged": True, "tag": "v1.0.0"})

        deployment.set_translation("Texto revisto.")
        with patch("deployment.rewrite_strings", return_value=b"native fixture two"):
            build(root, deployment.source, [], deployment.check, line, digest)
        old_tip = server.tip
        candidate = self.commit(root)
        with self.assertRaisesRegex(ValueError, "branch padrão avançou"):
            publish(root, api, candidate, "refs/heads/main", deployment.check, line, digest)
        server.tip = candidate
        self.assertNotEqual(old_tip, candidate)
        self.assertEqual(run(), {"unchanged": False, "tag": "v1.0.1"})
        self.assertEqual(run(), {"unchanged": True, "tag": "v1.0.1"})
        server.tags["v1.0.1"] = old_tip
        with self.assertRaisesRegex(ValueError, "tag publicada diverge"):
            run()
        server.tags["v1.0.1"] = candidate
        latest = server.releases[2]
        self.assertIn("Diálogos", latest["body"])
        self.assertIn("v1.0.0...v1.0.1", latest["body"])
        self.assertIn("https://discord.gg/uFEwSMwUYb", latest["body"])
        server.assets[2].append({"name": "LICENSE"})
        with self.assertRaisesRegex(ValueError, "Conjunto inesperado"):
            run()
        self.assertIn(("GET", "api.github.com", "/repos/fixture/camp", ""), server.requests)
        tree = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD^{tree}"]).decode().strip()
        unrelated = subprocess.check_output([
            "git", "-C", str(root), "-c", "user.name=Fixture", "-c",
            "user.email=fixture@example.invalid", "commit-tree", tree, "-m", "Unrelated fixture",
        ]).decode().strip()
        subprocess.run(["git", "-C", str(root), "tag", "v9.0.0", unrelated], check=True)
        server.tags["v9.0.0"] = unrelated
        server.releases[3] = {"id": 3, "tag_name": "v9.0.0", "draft": False, "prerelease": False}
        with self.assertRaisesRegex(ValueError, "não é ancestral"):
            run()

    def test_http_403_is_not_a_missing_tag(self):
        def denied(request, timeout):
            raise HTTPError(request.full_url, 403, "fixture forbidden", {}, None)

        with self.assertRaisesRegex(ValueError, "HTTP 403"):
            Github("fixture/camp", "mock-token", denied).get("/git/ref/tags/v1.0.0", missing=True)


    def test_get_retry_and_repository_404_fail_closed(self):
        attempts = []

        def flaky(request, timeout):
            attempts.append(request.full_url)
            if len(attempts) == 1:
                raise HTTPError(request.full_url, 503, "temporary", {}, None)
            return BytesIO(b'{"default_branch":"main"}')

        with patch("release.time.sleep") as delay:
            self.assertEqual(Github("fixture/camp", "test", flaky).get(), {"default_branch": "main"})
            delay.assert_called_once_with(1)
        self.assertEqual(attempts, ["https://api.github.com/repos/fixture/camp"] * 2)

        def missing(request, timeout):
            raise HTTPError(request.full_url, 404, "missing", {}, None)

        api = Github("fixture/camp", "test", missing)
        with self.assertRaisesRegex(ValueError, "HTTP 404"):
            api.get()
        self.assertIsNone(api.get("/git/ref/tags/v1.0.0", missing=True))

    def test_native_only_changes_have_factual_changelog(self):
        content = {"fixture-id": ("diálogo", "Mesmo texto")}
        body = notes("https://github.com/fixture/camp", "v1.0.1", "v1.0.0", content, content, "a" * 64)
        self.assertIn("sem alteração no texto", body)
        self.assertNotIn("**Diálogos**", body)
        self.assertIn("/compare/v1.0.0...v1.0.1", body)
        self.assertLess(body.index("Download"), body.index("Pix"))
