from pathlib import Path
import tempfile
import unittest

from test_bytecode import fixture
from catalog import category, profile_catalog, speaker_evidence
from gamemaker import GameData


class CatalogTest(unittest.TestCase):
    def profile(self, lines):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "fixture_scene.gml").write_text(lines, encoding="utf-8")
            return profile_catalog(GameData(fixture()), directory)

    def test_display_literal_enters_pending_batch(self):
        rows, review = self.profile('dialogue = ["Example line."];')
        self.assertEqual(review, [])
        self.assertEqual(rows[0]["EN"], "Example line.")
        self.assertEqual(rows[0]["PTBR"], "")
        self.assertEqual(rows[0]["context"][0]["code"], "fixture_scene")

    def test_save_state_marker_is_not_a_display_label(self):
        code = "gml_Object_obj_save_Step_0"
        self.assertEqual(category('            slot1Time = "saved";', code), "interno")
        self.assertEqual(category('            displayString = "Slot 1: ";', code), "interface")
        self.assertEqual(category('            option[0] = "saved";', code), "interface")
        self.assertIsNone(category('            slot1Time = "Other";', code))

    def test_non_presentation_literal_stays_in_review(self):
        rows, review = self.profile('if (state == "Example line.") break;')
        self.assertEqual(rows, [])
        self.assertEqual(review[0]["presentation_uses"], 0)

    def test_inconsistent_decompilation_stays_in_review(self):
        rows, review = self.profile('dialogue = ["Example line."];\nif (state == "Example line.") break;')
        self.assertEqual(rows, [])
        self.assertEqual(len(review), 1)

    def test_speaker_array_distinguishes_character_selectors(self):
        lines = ['dialogue = ["Hi Conis!", "I helped him."];', 'speaker = [0, 1];']
        speakers = speaker_evidence("fixture_scene", lines, 0, 2, ("obj_buggs", "obj_annabel"))
        self.assertEqual([s["object"] for s in speakers], ["obj_buggs", "obj_annabel"])
        self.assertEqual(speakers[1]["gender"], "unknown")
        self.assertEqual(speakers[1]["evidence"]["line"], 2)

    def test_unresolved_and_mismatched_selectors_stay_unknown(self):
        self.assertEqual(speaker_evidence("scene", ['dialogue = ["Hi"];', 'speaker = [-1];'],
                                          0, 1, ("obj_buggs",)), [None])
        self.assertEqual(speaker_evidence("scene", ['dialogue = ["Hi"];', 'other.speaker = [0];'],
                                          0, 1, ("obj_buggs",)), [None])
