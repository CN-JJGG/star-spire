"""Check the localized dialogue overlay without modifying any SC2 install."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"))
import slay_campaign_dialogue as dialogue


class CampaignDialogTest(unittest.TestCase):
    def test_text_is_keyed_and_preserves_edits(self):
        for data in dialogue.catalog().values():
            for key, (original, zh) in data["lines"].items():
                self.assertRegex(zh, "[一-鿿]")
                row = f"{key}={original}\r\n{key}=已有译文\r\n".encode()
                actual = dialogue.subtitles(row, data["lines"])
                self.assertEqual(actual.decode("utf-8-sig"), f"{key}={zh}\r\n{key}=已有译文\r\n")
                self.assertEqual(actual, dialogue.subtitles(actual, data["lines"]))

    def test_vo_paths(self):
        names = set()
        for data in dialogue.catalog().values():
            for member, asset in data.get("voices", {}).items():
                self.assertNotIn("..", Path(member).parts)
                self.assertIn("/zhcn.sc2assets/", asset)
                self.assertTrue(asset.endswith(".ogg"))
                names.add(Path(member).name.lower())
        self.assertTrue(dialogue.CUTS.keys() <= names)
        self.assertNotIn("odintoo.ogg", names)
