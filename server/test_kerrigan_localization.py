"""SC2 combat strings, including dynamic keys that the XML validator cannot see."""
from collections import Counter
from pathlib import Path
import re
import sys
import unittest

AP = Path(__file__).resolve().parents[1] / "runtime/Runtime/Archipelago"
sys.path.insert(0, str(AP))
import slay_kerrigan_combat as combat
import slay_kerrigan_swarm as swarm
import slay_mapcache as cache
import slay_tactical_supplies as supplies


class CombatStrings(unittest.TestCase):
    def table(self, data):
        pairs = [line.split("=", 1) for line in data.decode("utf-8-sig").splitlines() if line]
        self.assertEqual(len(pairs), len(dict(pairs)), "duplicate SC2 text key")
        return dict(pairs)

    def bilingual(self, zh, en):
        self.assertEqual(zh.keys(), en.keys())
        for key, value in zh.items():
            with self.subTest(key=key):
                self.assertRegex(value, r"[\u4e00-\u9fff]")
                self.assertTrue(en[key].strip())
                self.assertNotRegex(en[key], r"[\u4e00-\u9fff]")
                # Word order differs across languages. Keep gameplay values and rich text in sync.
                tokens = r"<[^>]+>|\d+(?:\.\d+)?%?"
                self.assertEqual(Counter(re.findall(tokens, value)), Counter(re.findall(tokens, en[key])))

    def test_kerrigan_overlays(self):
        zh, en = (self.table(cache._kh_strings(locale)) for locale in ("zhCN", "enUS"))
        self.bilingual(zh, en)
        self.assertEqual(zh, swarm.strings() | combat.strings())
        script = (AP / "SpireKerriganSwarm.galaxy").read_text("utf8")
        keys = set(re.findall(r'StringExternal\("(Slay/Kh/\w+)"\)', script))
        keys.update("Slay/Kh/" + token for token in re.findall(r'KhNotice\("(\w+)"\)', script))
        for idx in range(1, 7):
            key = f"Slay/Kh/Will{idx}"
            keys.add(key)
            for lang in (zh, en):
                self.assertIn(lang[f"Behavior/Name/KhWill{idx}"], lang[key])
        for xml in (combat.catalog(), swarm.catalog()):
            keys.update(re.findall(r'"((?:Behavior|Button|Unit)/(?:Name|Tooltip|Description)/K[ht]\w+)"', xml))
        self.assertFalse(keys - zh.keys())
        self.assertIn("粉碎勒握", zh["Behavior/Tooltip/KtEcho"])
        self.assertIn("虫道网络", zh["Slay/Kh/Nydus"])

    def test_journey_relics_and_recruitment(self):
        from slay_kerrigan_catalog import relic_entries, QUEENS, QUEEN_TECH
        from slay_kerrigan import queen_offer
        relics=list(relic_entries().values())
        self.assertEqual(len(relics),11)
        for r in relics:
            for field in ('name','description'):
                self.assertRegex(r[field]['zhCN'], r'[\u4e00-\u9fff]')
                self.assertNotRegex(r[field]['enUS'], r'[\u4e00-\u9fff]')
        for key,i in QUEEN_TECH.items():
            row=queen_offer(key)
            self.assertIn(QUEENS[i-1][0],row['name'])
            self.assertIn(QUEENS[i-1][1],row['description'])
            self.assertNotRegex(row['description'],r'kh_queen|AP_|/Tooltip/|/Name/')

    def test_palace_map_and_hud(self):
        zh, en = (self.table((cache._PALACE / f"{locale}.txt").read_bytes()) for locale in ("zhCN", "enUS"))
        self.bilingual(zh, en)
        script = cache._COURT_SCRIPT.read_text("utf8")
        self.assertNotRegex(script, r'"[^"\n]*[\u4e00-\u9fff]')
        keys = set(re.findall(r'StringExternal\("([^"]+)"\)', script))
        for xml in (cache._PALACE / "Base.SC2Data/GameData").glob("*.xml"):
            keys.update(re.findall(r'"((?:Behavior|Unit)/(?:Name|RankName|Description|Tooltip)/Spire\w+)"',
                                   xml.read_text("utf8")))
        self.assertFalse(keys - zh.keys())

    def test_contract_panel(self):
        script = (AP / "APRogueRelicExpansion.galaxy").read_text("utf8")
        start = script.index("void APRG_LayoutContracts(")
        end = script.index("void APRG_BountyOnDeath(", start)
        keys = set(re.findall(r'StringExternal\("(Slay/Tactical/\w+)"\)', script[start:end]))
        keys.update(f"Slay/Tactical/Contract{kind}" for kind in range(10, 17))
        labels = []
        for locale in ("zhCN", "enUS"):
            values = self.table(supplies.game_strings(locale))
            labels.append({key: values[key] for key in keys})
        self.bilingual(*labels)


if __name__ == "__main__":
    unittest.main()
