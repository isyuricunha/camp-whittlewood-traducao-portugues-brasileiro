import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from test_bytecode import fixture
from deployment import build, verified_output
from toolkit import digest, line


class DeploymentTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        work = self.root / "translation-work"
        translations = work / "translations"
        translations.mkdir(parents=True)
        self.source = self.root / "EN/data.win"
        self.source.parent.mkdir()
        self.source.write_bytes(fixture())
        self.batch = translations / "batch-0001.jsonl"
        self.row = {
            "id": "fixture", "category": "diálogo", "row": 1, "EN": "Example line.",
            "PTBR": "Texto sintético.", "references": [
                {"code": "fixture_scene", "literal": 0, "offset": 0}
            ],
        }
        self.batch.write_text(line(self.row), encoding="utf-8")
        (translations / "manifest.json").write_text(line({
            "source_sha256": digest(self.source.read_bytes()),
            "batches": [{"file": self.batch.name}],
        }), encoding="utf-8")
        notice = work / "vendor/russo-one/OFL.txt"
        notice.parent.mkdir(parents=True)
        shutil.copyfile(Path(__file__).resolve().parents[1] / "vendor/russo-one/OFL.txt", notice)
        self.status = {"generation": "fixture", "entries": 1, "pending": 0, "review": 0}

    def check(self, **kwargs):
        return self.status

    def set_translation(self, value):
        self.row["PTBR"] = value
        self.batch.write_text(line(self.row), encoding="utf-8")
        self.status["pending"] = int(not value)

    def test_incomplete_build_preserves_existing_complete_output(self):
        with patch("deployment.rewrite_strings", return_value=b"native fixture") as native:
            self.set_translation("")
            with self.assertRaisesRegex(ValueError, "Build incompleto"):
                build(self.root, self.source, [], self.check, line, digest)
            self.assertFalse((self.root / "PTBR").exists())
            native.assert_not_called()

            self.set_translation("Texto sintético.")
            build(self.root, self.source, [], self.check, line, digest)
            result = verified_output(self.root, self.check, line, digest)
            self.assertTrue(result["complete"])
            output = self.root / "PTBR/data.win"
            self.assertEqual(output.read_bytes(), b"native fixture")
            self.set_translation("")
            with self.assertRaisesRegex(ValueError, "Build incompleto"):
                build(self.root, self.source, [], self.check, line, digest)
            self.assertEqual(output.read_bytes(), b"native fixture")

    def test_verification_rejects_stale_or_damaged_output(self):
        with patch("deployment.rewrite_strings", return_value=b"native fixture"):
            build(self.root, self.source, [], self.check, line, digest)
        self.set_translation("Texto sintético revisto.")
        with self.assertRaisesRegex(ValueError, "desatualizado"):
            verified_output(self.root, self.check, line, digest)
        self.set_translation("Texto sintético.")
        (self.root / "PTBR/data.win").write_bytes(b"damaged")
        with self.assertRaisesRegex(ValueError, "desatualizado"):
            verified_output(self.root, self.check, line, digest)

    def test_forged_completion_cannot_override_pending_catalog(self):
        (self.root / "translation-work/build-manifest.json").write_text(
            json.dumps({"complete": True}), encoding="utf-8"
        )
        self.set_translation("")
        with self.assertRaisesRegex(ValueError, "Build incompleto"):
            verified_output(self.root, self.check, line, digest)
