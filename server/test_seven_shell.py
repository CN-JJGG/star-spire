"""Contract for seven curses content, runtime XML and both client locales."""
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

import test_relic_shop50
import slay_seven as seven


class SevenCatalog(unittest.TestCase):
    def test_complete_native_catalog(self):
        root = Path(seven.__file__).parent
        data = (root / "SevenShell.xml").read_text("utf-8-sig")
        self.assertEqual(data, seven.catalog())
        xml = ET.fromstring(data)
        buffs = {node.attrib["id"]: node for node in xml.findall("CBehaviorBuff")}
        self.assertEqual(len(list(seven.entries())), 66)
        names = set()
        for i, (key, item) in enumerate(seven.entries(), 1):
            with self.subTest(key=key):
                self.assertEqual(key, f"nm_{i:02}")
                self.assertTrue(item["nightmare_only"])
                self.assertTrue((root / "slay_assets/wiki/assets" / item["icon"]).is_file())
                self.assertNotIn(item["name"]["zhCN"], names)
                names.add(item["name"]["zhCN"])
                for locale in ("zhCN", "enUS"):
                    strings = seven.strings(locale)
                    for field in ("Name", "Tooltip"):
                        ref = buffs[f"NM{i}"].find(field).attrib["value"]
                        self.assertTrue(strings[ref].strip())

    def test_fatal_event_uses_defender(self):
        xml = ET.fromstring(seven.catalog())
        marker = xml.find("CEffectApplyBehavior[@id='NMSave']")
        self.assertEqual(marker.find("WhichUnit").attrib["Value"], "Caster")
        self.assertEqual(marker.find("Behavior").attrib["value"], "NMHit")
        self.assertEqual(xml.find("CBehaviorBuff[@id='NMReady']/DamageResponse").attrib["Handled"], "NMSave")
