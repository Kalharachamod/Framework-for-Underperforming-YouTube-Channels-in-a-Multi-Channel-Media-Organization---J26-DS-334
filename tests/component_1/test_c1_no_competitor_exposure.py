"""The Component 1 dashboard UI and API never name non-owned channels or organizations.

Text checks only. Names and channel ids of every non-owned cohort member are read
from the 004 bootstrap, and the ids of the peer channels from
config/cohorts/component_1_peers.json; they are searched for in the dashboard source and
its tests, in holdout.json, the exported holdout test served by the "Holdout validation"
page (with its run 5 block, if exported, which names no neighbour), and in peers.json,
the exported peer comparison served by the "Peer comparison" page (once exported), which
names peers only as "Peer channel A, B, ...", as does the peer block of "Plan a video".
"""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
HOLDOUT_JSON = ROOT / 'backend/services/component_1/artifacts/holdout.json'
PEERS_JSON = ROOT / 'backend/services/component_1/artifacts/peers.json'
PEERS_CONFIG = ROOT / 'config/cohorts/component_1_peers.json'
SOURCES = [
    *sorted((ROOT / 'frontend/src/features/component_1').rglob('*.ts*')),
    *sorted((ROOT / 'frontend/src/features/component_1').rglob('*.css')),
    *sorted((ROOT / 'backend/api/component_1').glob('*.py')),
    *sorted((ROOT / 'backend/services/component_1').glob('*.py')),
    ROOT / 'frontend/tests/component1.test.tsx',
    ROOT / 'tests/component_1/test_c1_dashboard_api.py',
    ROOT / 'tests/component_1/test_c1_predictions_api.py',
    ROOT / 'research/component_1/modeling/export_dashboard.py',  # its output is checked in test_c1_export_dashboard.py
    HOLDOUT_JSON,  # the only dashboard file with results on the other network's channels
    *([PEERS_JSON] if PEERS_JSON.is_file() else []),  # results on the peer channels, once exported
]
# The holdout test reaches the dashboard through these; each must be among the scanned files.
HOLDOUT_SOURCES = (
    'frontend/src/features/component_1/pages/HoldoutPage.tsx',
    'frontend/src/features/component_1/api.ts',
    'backend/api/component_1/routes.py',
    'backend/api/component_1/schemas.py',
    'backend/services/component_1/predictions.py',
    'backend/services/component_1/artifacts/holdout.json',
)
# The peer comparison reaches the dashboard through these (and peers.json, once exported).
PEERS_SOURCES = (
    'frontend/src/features/component_1/pages/PeersPage.tsx',
    'frontend/src/features/component_1/components/PeerPlan.tsx',  # "Suggestions from similar channels" in Plan a video
    'frontend/src/features/component_1/components/PlanVideo.tsx',
    'frontend/src/features/component_1/textStyle.ts',
    'frontend/src/features/component_1/pages/MethodologyPage.tsx',
    'frontend/src/features/component_1/api.ts',
    'backend/api/component_1/routes.py',
    'backend/api/component_1/schemas.py',
    'backend/services/component_1/predictions.py',
    'research/component_1/modeling/export_dashboard.py',
)
# Files of numbers: a 41 among the results (a title length, a count of videos) is not the cohort size, so these are
# checked for the cohort size in words only.
DATA_FILES = ('backend/services/component_1/artifacts/peers.json',)


class C1NoCompetitorExposureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        boot = (ROOT / 'research/component_1/sql/004_bootstrap_v0_3_0.sql').read_text(encoding='utf-8')
        roles = dict(re.findall(r"\('component_1_derana_vs_cm', '0\.3\.0', '(UC[\w-]{22})', '(\w+)'\)", boot))
        seeds = re.findall(r"\('(UC[\w-]{22})', '(\w+)', '((?:[^']|'')+)'\)", boot)
        cls.ids = {cid for cid, role in roles.items() if role != 'owned'}
        cls.names = {name.replace("''", "'").strip() for cid, _, name in seeds if cid in cls.ids}
        cls.peer_ids = set(json.loads(PEERS_CONFIG.read_text(encoding='utf-8'))['channel_ids'])
        cls.texts = {p.relative_to(ROOT).as_posix(): p.read_text(encoding='utf-8') for p in SOURCES}

    def test_inputs_were_found(self):
        self.assertEqual((len(self.ids), len(self.names)), (23, 23))
        self.assertEqual(len(self.peer_ids), 15)
        self.assertGreaterEqual(len(self.texts), 10)
        for path in HOLDOUT_SOURCES + PEERS_SOURCES:
            self.assertIn(path, self.texts)

    def test_no_peer_channel_id(self):
        for path, text in self.texts.items():
            for cid in self.peer_ids:
                self.assertNotIn(cid, text, f'{path} contains a peer channel id')

    def test_the_peer_file_names_peers_by_letter_only_and_holds_no_channel_id(self):
        """peers.json (once exported): Derana channels by name, peers only as "Peer channel A, B, ...", no id at all."""
        path = 'backend/services/component_1/artifacts/peers.json'
        if path not in self.texts:
            self.skipTest('peers.json is not exported yet')
        text = self.texts[path]
        self.assertNotRegex(text, r'UC[\w-]{22}')  # no channel id at all, owned or not
        self.assertNotRegex(text, r'video_id|channel_id|observed_at|youtube\.com|youtu\.be|peer_key\.csv"')
        peers = {p['peer'] for c in json.loads(text)['channels'] for p in c['candidates']}
        self.assertTrue(peers and all(re.fullmatch(r'Peer channel [A-Z]{1,2}', p) for p in peers))

    def test_the_peer_page_uses_no_other_name_for_a_peer(self):
        """The Peer comparison page and the peer block of Plan a video call peers "Peer channel X" or similar channels."""
        for path in ('frontend/src/features/component_1/pages/PeersPage.tsx',
                     'frontend/src/features/component_1/components/PeerPlan.tsx',
                     'frontend/src/features/component_1/components/PlanVideo.tsx'):
            page = self.texts[path]
            self.assertNotRegex(page, r'(?i)rival|opponent|other (network|organi[sz]ation)', path)
            self.assertNotRegex(page, r'UC[\w-]{22}', path)
        self.assertIn('Suggestions from similar channels', self.texts['frontend/src/features/component_1/components/PeerPlan.tsx'])

    def test_the_holdout_file_has_channel_numbers_but_no_channel_id_or_video(self):
        text = self.texts['backend/services/component_1/artifacts/holdout.json']
        self.assertNotRegex(text, r'UC[\w-]{22}')  # no channel id at all, owned or not
        self.assertNotRegex(text, r'video_id|channel_id|channel_name|observed_at|youtube\.com|youtu\.be')
        self.assertRegex(text, r'"channel":1,')

    def test_the_holdout_run_5_block_names_no_neighbour(self):
        """The run 5 block (once exported) lists channels by number only: no neighbour field or name."""
        holdout = json.loads(self.texts['backend/services/component_1/artifacts/holdout.json'])
        if 'run5' not in holdout:
            self.skipTest('the holdout run 5 is not exported yet')
        text = json.dumps(holdout['run5'])
        self.assertNotIn('"neighbour"', text)
        self.assertNotIn('"similarity"', text)
        for name in {c['neighbour'] for c in holdout['channels']}:
            self.assertNotIn(name, text)
        self.assertTrue(all(set(c) == {'channel', 'videos', 'counted', 'roc_auc', 'roc_auc_run4', 'roc_auc_traditional_pooled'}
                            for c in holdout['run5']['channels']))

    def test_no_non_owned_channel_name_or_id(self):
        for path, text in self.texts.items():
            lower = text.lower()
            for name in self.names:
                self.assertNotIn(name.lower(), lower, f'{path} names a non-owned channel')
            for cid in self.ids:
                self.assertNotIn(cid, text, f'{path} contains a non-owned channel id')

    def test_no_other_organization_competitor_wording_or_cohort_size(self):
        for path, text in self.texts.items():
            self.assertNotRegex(text, r'(?i)maharaja|competitor|holdout organi[sz]ation', path)
            if path in DATA_FILES:
                self.assertNotRegex(text, r'(?i)\b41\s+(channels|members)\b', path)
            else:
                self.assertNotRegex(text, r'\b41\b', path)

    def test_no_hard_coded_local_api_address(self):
        for path, text in self.texts.items():
            if path.startswith('frontend/src/'):
                self.assertNotIn('127.0.0.1', text, path)
                self.assertNotIn('localhost:8000', text, path)


if __name__ == '__main__':
    unittest.main()
