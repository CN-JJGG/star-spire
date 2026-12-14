"""Exercise the real AP startup calculations with capture-only chat."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'capture-mission-init.py'


class MissionInitCaptureTest(unittest.TestCase):
    def test_outlaws_packets_and_engine_ack_boundary(self):
        result = subprocess.run(
            [sys.executable, '-B', str(SCRIPT), '--mission', '2', '--difficulty', '3'],
            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        transcript = json.loads(result.stdout)
        self.assertEqual(transcript['mission_id'], 2)
        before = transcript['before_engine_ack']
        after = transcript['after_engine_ack']
        self.assertEqual([packet.split()[0] for packet in before], [
            '?SetOptions', '?GiveResources', '?GiveTerranTech', '?GiveZergTech',
            '?GiveProtossTech', '?GiveMiscTech', *(['?SetColor'] * 5), '?APRogue', '?LoadFinished',
        ])
        self.assertEqual(before[0].split()[1], 'B')
        self.assertEqual(before[6:11], [
            '?SetColor rr 2', '?SetColor ks 6', '?SetColor pz 4', '?SetColor da 2', '?SetColor nova 14',
        ])
        self.assertEqual(before[-1], '?LoadFinished')
        self.assertEqual(after[0], '?SlayContracts 0 1')
        self.assertIn('?SlayDehaka 0', after)
        self.assertTrue(after[-1].startswith('?SlayStukovHero '))
        self.assertNotIn('?LoadFinished', after)

    def test_unknown_mission_does_not_produce_a_transcript(self):
        result = subprocess.run(
            [sys.executable, '-B', str(SCRIPT), '--mission', '999999'],
            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertIn('Unknown mission ID: 999999', result.stderr)
