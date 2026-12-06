import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_bytecode import fixture
from preflight import load_receipts, resolve_cli
from toolkit import ROOT


class PreflightTest(unittest.TestCase):
    def test_crlf_hash_matches_canonical_git_and_tampering_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copyfile(ROOT / ".gitattributes", root / ".gitattributes")
            work = root / "translation-work"
            work.mkdir()
            support = json.loads((ROOT / "translation-work/runtime-support.json").read_bytes())
            toolchain = json.loads((ROOT / "translation-work/toolchain.json").read_bytes())
            files = dict(toolchain["files"], **{
                "translation-work/runtime-support.json": {"mode": "lf"},
                "translation-work/toolchain.json": support["toolchain"],
                "translation-work/engine-shapes.json": toolchain["shapes"],
            })
            for name, receipt in files.items():
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                raw = (ROOT / name).read_bytes()
                if receipt["mode"] == "lf":
                    raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                target.write_bytes(raw)
            load_receipts(root)
            subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(root), "add", "."], check=True, capture_output=True)
            for name, receipt in files.items():
                indexed = subprocess.check_output(["git", "-C", str(root), "show", ":" + name])
                local = (root / name).read_bytes()
                self.assertEqual(indexed, local.replace(b"\r\n", b"\n") if receipt["mode"] == "lf" else local)
            shape = work / "engine-shapes.json"
            original = shape.read_bytes()
            shape.write_bytes(original.replace(b'"bytecode": 17', b'"bytecode": 18'))
            with self.assertRaisesRegex(ValueError, "engine-shapes.json"):
                load_receipts(root)
            shape.write_bytes(original)
            native = work / "tests/fixtures/blank.win"
            native.write_bytes(native.read_bytes() + b"X")
            with self.assertRaisesRegex(ValueError, "fixtures/blank.win"):
                load_receipts(root)

    def test_missing_executable_has_own_diagnostic(self):
        with self.assertRaisesRegex(ValueError, "Dependência ausente"):
            resolve_cli("this-camp-fixture-should-not-exist")
