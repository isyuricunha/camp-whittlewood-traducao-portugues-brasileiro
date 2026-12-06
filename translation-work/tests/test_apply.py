from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import journal
from journal import Journal
from manual import apply, validate_text
from toolkit import digest, line


class ApplyTest(unittest.TestCase):
    def test_scale_tiny_updates_preserve_unrelated_batches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "translation-work/translations"
            directory.mkdir(parents=True)
            paths = [directory / f"batch-{i:04}.jsonl" for i in range(1, 101)]
            manifest = {"batches": [{"file": path.name} for path in paths]}
            for path in paths:
                rows = [
                    {"id": path.stem if i == 0 else f"{path.stem}:{i}",
                     "EN": f"Fixture line {i}. This is a representative bytecode text entry.",
                     "PTBR": "", "context": [{"code": f"fixture_scene_{i}", "line": i + 1}]}
                    for i in range(500)
                ]
                path.write_bytes("".join(map(line, rows)).encode())
            (directory / "manifest.json").write_bytes(line(manifest).encode())
            untouched = [(p.read_bytes(), p.stat().st_mtime_ns) for p in paths[1:]]
            for i in range(500):
                payload = {"generation": digest(line(manifest).encode()),
                           "entries": [{"id": paths[0].stem, "PTBR": f"Fixture {i}"}]}
                result = apply(root, directory, payload, lambda: None, line, digest, overwrite=True)
                self.assertEqual(result["batches_changed"], 1)
            self.assertEqual(untouched, [(p.read_bytes(), p.stat().st_mtime_ns) for p in paths[1:]])
            transaction = Journal(root)
            snapshots = transaction.snapshots()
            self.assertEqual(len(snapshots), transaction.MAX_SNAPSHOTS)
            self.assertLessEqual(sum(size for _, size in snapshots), transaction.MAX_BYTES)
            self.assertFalse(transaction.active.exists())
            with transaction.locked():
                self.assertEqual(transaction.rollback()["files"], 1)
            self.assertIn(b"Fixture 498", paths[0].read_bytes())

    def test_redo_after_interrupted_promotion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = [root / f"translation-work/translations/batch-{i:04}.jsonl" for i in (1, 2)]
            paths[0].parent.mkdir(parents=True)
            for path in paths:
                path.write_bytes(b"before")
            transaction = Journal(root)
            writes = {p.relative_to(root).as_posix(): (b"before", b"after") for p in paths}

            def interrupt(path, data):
                if path == paths[1]:
                    raise OSError("simulated interruption")
                original_replace(path, data)

            original_replace = journal.replace
            with transaction.locked():
                with patch("journal.replace", side_effect=interrupt):
                    with self.assertRaisesRegex(OSError, "interruption"):
                        transaction.commit(writes)
                self.assertEqual(paths[0].read_bytes(), b"after")
                self.assertEqual(paths[1].read_bytes(), b"before")
                with self.assertRaisesRegex(ValueError, "Transação pendente"):
                    transaction.prune(dry_run=True)
                self.assertEqual(transaction.recover(), 2)
                self.assertEqual(transaction.recover(), 0)
            self.assertTrue(all(path.read_bytes() == b"after" for path in paths))

    def test_protects_newlines_and_glyphs(self):
        validate_text("Sample\nline", "Ação\nÓtimo")
        with self.assertRaisesRegex(ValueError, "Quebras de linha"):
            validate_text("Sample\nline", "Fixture")
        with self.assertRaisesRegex(ValueError, "Glifos"):
            validate_text("Sample", "→")

    def test_gc_preserves_receipts_in_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "translation-work/translations/batch-0001.jsonl"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"fixture")
            transaction = Journal(root)
            name = path.relative_to(root).as_posix()
            with transaction.locked():
                transaction.commit({name: (b"fixture", b"one")})
                transaction.commit({name: (b"one", b"two")})
                transaction.MAX_SNAPSHOTS = 1
                original = transaction.snapshots()
                preview = transaction.prune(dry_run=True)
                self.assertEqual(transaction.snapshots(), original)
                self.assertEqual(preview["bytes"], original[-1][1])
                self.assertEqual(transaction.prune()["snapshots"], 1)
                self.assertEqual(transaction.rollback()["files"], 1)
            self.assertEqual(path.read_bytes(), b"one")

    def test_partial_payload_and_retry_preserve_source_fields(self):
        import json

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "translation-work/translations"
            folder.mkdir(parents=True)
            path = folder / "batch-0001.jsonl"
            manifest = {"batches": [{"file": path.name}]}
            (folder / "manifest.json").write_bytes(line(manifest).encode())
            data = [
                {"id": "first", "EN": "First", "PTBR": "", "context": {"speaker": "fixture"}},
                {"id": "second", "EN": "Second", "PTBR": "", "context": {"speaker": "other"}},
            ]
            path.write_bytes("".join(map(line, data)).encode())
            generation = digest(line(manifest).encode())
            payload = {"generation": generation,
                       "entries": [{"id": "first", "PTBR": "Primeiro"}, {"id": "second", "PTBR": "→"}]}
            result = apply(root, folder, payload, lambda: None, line, digest)
            self.assertEqual(result["applied"], ["first"])
            self.assertIn("second", result["rejected"])
            applied = [json.loads(raw) for raw in path.read_bytes().splitlines()]
            self.assertEqual(applied[0], dict(data[0], PTBR="Primeiro"))
            self.assertEqual(applied[1], data[1])
            for invalid in (
                dict(payload, generation="stale"),
                dict(payload, entries=[payload["entries"][0], payload["entries"][0]]),
            ):
                before = path.read_bytes()
                with self.assertRaises(ValueError):
                    apply(root, folder, invalid, lambda: None, line, digest)
                self.assertEqual(path.read_bytes(), before)
            retry = {"generation": generation, "entries": [{"id": "second", "PTBR": "Segundo"}]}
            self.assertEqual(apply(root, folder, retry, lambda: None, line, digest)["applied"], ["second"])
            self.assertEqual(apply(root, folder, retry, lambda: None, line, digest)["batches_changed"], 0)
            complain = {"generation": generation, "entries": [{"id": "second", "PTBR": "Outra versão"}]}
            self.assertIn("second", apply(root, folder, complain, lambda: None, line, digest)["rejected"])

    def test_gc_rejects_corrupt_receipt_without_deleting_any_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            name = "translation-work/translations/batch-0001.jsonl"
            path = root / name
            path.parent.mkdir(parents=True)
            path.write_bytes(b"before")
            transaction = Journal(root)
            with transaction.locked():
                transaction.commit({name: (b"before", b"after")})
                newest = transaction.snapshots()[0][0]
                newest.write_text("{}", encoding="utf-8")
                with self.assertRaises((ValueError, KeyError)):
                    transaction.prune()
                self.assertTrue(newest.is_file())
                self.assertEqual(path.read_bytes(), b"after")
