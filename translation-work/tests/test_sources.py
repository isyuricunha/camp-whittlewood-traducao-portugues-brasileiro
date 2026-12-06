import unittest

from test_bytecode import fixture
from sources import reconcile


def row(identifier, text, translation="", category="diálogo"):
    return {"id": identifier, "EN": text, "PTBR": translation, "category": category,
            "context": [{"code": "fixture_scene", "category": category}]}


class SourceSyncTest(unittest.TestCase):
    def test_preserves_unaffected_translation_and_tracks_changed_history(self):
        original = [[row("a", "first", "Primeira"), row("b", "second", "Segunda")],
                    [row("c", "third", "Terceira")]]
        batches, diff = reconcile(original, [row("b", "changed"), row("a", "first"),
                                             row("d", "new")], 2)
        self.assertEqual([[r["id"] for r in batch] for batch in batches], [["a", "b"], ["d"]])
        self.assertEqual(batches[0][0]["PTBR"], "Primeira")
        self.assertEqual(batches[0][1]["PTBR"], "")
        self.assertEqual([entry["type"] for entry in diff], ["changed", "removed", "added"])
        self.assertEqual(diff[0]["before"]["PTBR"], "Segunda")
        self.assertEqual(diff[0]["before"]["EN"], "second")

    def test_moved_english_does_not_reuse_translation_ambiguously(self):
        batches, diff = reconcile([[row("a", "one", "Um"), row("b", "two", "Dois")]],
                                  [row("a", "two"), row("b", "one")], 2)
        self.assertEqual([entry["type"] for entry in diff], ["ambiguous", "ambiguous"])
        self.assertTrue(all(not r["PTBR"] for r in batches[0]))

    def test_changed_category_requires_review(self):
        batches, diff = reconcile([[row("a", "one", "Um")]],
                                  [row("a", "one", category="interface")], 500)
        self.assertEqual(diff[0]["type"], "changed")
        self.assertEqual(batches[0][0]["PTBR"], "")

    def test_binary_and_new_batch_restore_together(self):
        from pathlib import Path
        import tempfile
        from journal import Journal

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "EN/data.win"
            source.parent.mkdir()
            source.write_bytes(b"\xffbefore")
            batch = root / "translation-work/translations/batch-0100.jsonl"
            journal = Journal(root)
            with journal.locked():
                journal.commit({"EN/data.win": (b"\xffbefore", b"\xaaafter"),
                                "translation-work/translations/batch-0100.jsonl": (None, b"fixture")})
                self.assertEqual(source.read_bytes(), b"\xaaafter")
                self.assertEqual(batch.read_bytes(), b"fixture")
                self.assertEqual(journal.rollback()["files"], 2)
            self.assertEqual(source.read_bytes(), b"\xffbefore")
            self.assertFalse(batch.exists())

    def test_steam_discovery_verifies_app_id_and_alternate_library(self):
        import os
        from pathlib import Path
        import tempfile
        from unittest.mock import patch

        from sources import source_path

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            steam = root / "Steam home"
            steamapps = steam / "steamapps"
            steamapps.mkdir(parents=True)
            library = root / "Alternate Steam library"
            folder = library / "steamapps/common/Camp Whittlewood"
            folder.mkdir(parents=True)
            (folder / "CampWhittlewood.exe").touch()
            (folder / "data.win").touch()
            (steamapps / "libraryfolders.vdf").write_text(f'"libraryfolders"\n{{\n"path" "{library.as_posix()}"\n}}',
                                                          encoding="utf-8")
            manifest = library / "steamapps/appmanifest_4813190.acf"
            with patch.dict(os.environ, {"WHITTLEWOOD_STEAM_ROOT": str(steam)}):
                manifest.write_text('"appid" "11111"\n"installdir" "Camp Whittlewood"\n', encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Instalação ausente"):
                    source_path(root / "EN/data.win", discover=True)
                manifest.write_text('"appid" "4813190"\n"installdir" "Camp Whittlewood"\n', encoding="utf-8")
                self.assertEqual(source_path(root / "EN/data.win", discover=True), folder / "data.win")
