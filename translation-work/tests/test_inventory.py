import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gamemaker import GameData
from inventory import ANCHOR, ICON_SWITCH, inject, inventory_rows, make_row, rewrite_inventory


class InventoryTest(unittest.TestCase):
    def test_inject_preserves_lookup_and_dynamic_count(self):
        original = ANCHOR + "\n" + ICON_SWITCH
        rows = [
            dict(make_row("scout id card", "Scout ID Card", False), PTBR="Fixture"),
            dict(make_row("camp flag (", "Camp Flag (", True), PTBR="Teste ("),
        ]
        result = inject(original, rows)
        self.assertIn(ANCHOR, result)
        self.assertTrue(result.endswith(ICON_SWITCH))
        self.assertIn('string_copy(optionString, 12, string_length(optionString))', result)
        self.assertNotIn("ds_list_replace", result)

    @unittest.skipUnless(all(os.environ.get(key) for key in
                            ("WHITTLEWOOD_TEST_DATA", "WHITTLEWOOD_TEST_UTMT", "WHITTLEWOOD_TEST_GML")),
                         "Requer binário, ferramenta e desmontagem da amostra")
    def test_real_inventory_recompile(self):
        source = Path(os.environ["WHITTLEWOOD_TEST_DATA"])
        original = source.read_bytes()
        rows = inventory_rows(GameData(original), Path(os.environ["WHITTLEWOOD_TEST_GML"]))
        self.assertEqual(len(rows), 37)
        for number, row in enumerate(rows):
            row["PTBR"] = f"Fixture {number}" + (" (" if row.get("inventory_prefix") else "")
        output = rewrite_inventory(original, rows, [os.environ["WHITTLEWOOD_TEST_UTMT"]])
        self.assertIn("Fixture 0", GameData(output).strings)
        self.assertEqual(source.read_bytes(), original)
