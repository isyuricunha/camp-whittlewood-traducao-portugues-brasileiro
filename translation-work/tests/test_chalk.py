import tempfile
from pathlib import Path
import unittest

from chalk import NAMES, SOURCE_SHA256, assets, rewrite_chalk


class ChalkTest(unittest.TestCase):
    def test_asset_inventory_and_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(assets(root, "fixture"), {})
            folder = root / "translation-work/assets/tutorial-chalk"
            folder.mkdir(parents=True)
            for name in NAMES:
                (folder / name).write_bytes(name.encode())
            before = assets(root, SOURCE_SHA256)
            self.assertEqual(set(before), set(NAMES))
            (folder / NAMES[0]).write_bytes(b"changed")
            self.assertNotEqual(assets(root, SOURCE_SHA256), before)
            with self.assertRaisesRegex(ValueError, "source revision"):
                assets(root, "other")
            (folder / NAMES[0]).unlink()
            with self.assertRaisesRegex(ValueError, "missing"):
                assets(root, SOURCE_SHA256)

    def test_no_assets_leaves_binary_intact(self):
        self.assertEqual(rewrite_chalk(None, b"unchanged", [], {}), b"unchanged")
