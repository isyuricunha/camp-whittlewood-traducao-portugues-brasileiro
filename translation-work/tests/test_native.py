import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gamemaker import GameData
from native import rewrite_strings


@unittest.skipUnless(
    os.environ.get("WHITTLEWOOD_TEST_DATA") and os.environ.get("WHITTLEWOOD_TEST_UTMT"),
    "Requer WHITTLEWOOD_TEST_DATA e WHITTLEWOOD_TEST_UTMT",
)
class RealNativeTest(unittest.TestCase):
    def test_lossless_roundtrip_and_long_string(self):
        source = Path(os.environ["WHITTLEWOOD_TEST_DATA"])
        command = [os.environ["WHITTLEWOOD_TEST_UTMT"]]
        original = source.read_bytes()
        self.assertEqual(rewrite_strings(source, {}, command), original)
        replacement = "X" * 401
        rebuilt = rewrite_strings(source, {161: replacement}, command)
        self.assertGreater(len(rebuilt), len(original))
        self.assertEqual(GameData(rebuilt).strings[161], replacement)
        self.assertEqual(source.read_bytes(), original)

    def test_portuguese_font_and_text_in_same_rebuild(self):
        from font import PT_GLYPHS

        source = Path(os.environ["WHITTLEWOOD_TEST_DATA"])
        command = [os.environ["WHITTLEWOOD_TEST_UTMT"]]
        baseline = GameData(source.read_bytes())
        rebuilt = GameData(rewrite_strings(source, {161: PT_GLYPHS}, command, extend_font=True))
        self.assertEqual(rebuilt.glyphs(), baseline.glyphs() | set(PT_GLYPHS))
        self.assertEqual(rebuilt.strings[161], PT_GLYPHS)
        self.assertEqual(source.read_bytes(), baseline.data)

    def test_full_workspace_in_disposable_copy(self):
        import json
        import shutil
        import subprocess
        import tempfile

        repository = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory(prefix="whittlewood-full-fixture-") as temp:
            snapshot = Path(temp)
            work = snapshot / "translation-work"
            shutil.copytree(repository / "translation-work", work, ignore=shutil.ignore_patterns("__pycache__"))
            en = snapshot / "EN"
            en.mkdir()
            shutil.copyfile(os.environ["WHITTLEWOOD_TEST_DATA"], en / "data.win")
            for batch in (work / "translations").glob("batch-*.jsonl"):
                records = [json.loads(raw) for raw in batch.read_bytes().splitlines()]
                for entry in records:
                    entry["PTBR"] = entry["EN"]
                encoded = "".join(json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"
                                  for row in records)
                batch.write_text(encoded, encoding="utf-8", newline="\n")
            command = [sys.executable, str(work / "toolkit.py")]
            build = subprocess.check_output(command + ["build", "--utmt", os.environ["WHITTLEWOOD_TEST_UTMT"]],
                                            cwd=snapshot)
            proof = json.loads(build)
            self.assertGreater(proof["entries"], 1000)
            self.assertEqual(proof["pending"], 0)
            self.assertEqual(set(proof["outputs"]), {"data.win", "OFL-Russo-One.txt"})
            verify = subprocess.check_output(command + ["verify-output"], cwd=snapshot)
            self.assertEqual(json.loads(verify), proof)
            (en / "data.win").unlink()
            ci = subprocess.check_output(command + ["verify-output"], cwd=snapshot)
            self.assertEqual(json.loads(ci), proof)

    def test_new_source_compares_persisted_catalog_after_en_replacement(self):
        import hashlib
        import json
        import shutil
        import subprocess
        import tempfile

        repository = Path(__file__).resolve().parents[2]
        original = Path(os.environ["WHITTLEWOOD_TEST_DATA"])
        launcher = os.environ["WHITTLEWOOD_TEST_UTMT"]
        index = 161
        old = GameData(original.read_bytes()).strings[index]
        new = "Synthetic source revision."
        data = rewrite_strings(original, {index: new}, [launcher])
        with tempfile.TemporaryDirectory(prefix="whittlewood-sync-fixture-") as temp:
            snapshot = Path(temp)
            work = snapshot / "translation-work"
            shutil.copytree(repository / "translation-work", work, ignore=shutil.ignore_patterns("__pycache__"))
            source = snapshot / "EN/data.win"
            source.parent.mkdir()
            source.write_bytes(data)
            command = [sys.executable, str(work / "toolkit.py"), "sync", "--utmt", launcher,
                       "--expected-sha256", hashlib.sha256(data).hexdigest()]
            manifest = work / "translations/manifest.json"
            baseline = manifest.read_bytes()
            forecast = json.loads(subprocess.check_output(command + ["--dry-run"], cwd=snapshot))
            self.assertEqual(forecast["counts"], {"changed": 1})
            self.assertEqual(forecast["changes"][0]["before"]["EN"], old)
            self.assertEqual(forecast["changes"][0]["after"]["EN"], new)
            self.assertEqual(manifest.read_bytes(), baseline)
            self.assertEqual(json.loads(subprocess.check_output(command, cwd=snapshot)), forecast)
            self.assertNotEqual(manifest.read_bytes(), baseline)
            self.assertEqual(source.read_bytes(), data)
