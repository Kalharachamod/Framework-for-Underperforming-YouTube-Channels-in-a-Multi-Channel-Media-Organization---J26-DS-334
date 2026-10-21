"""Text checks for 006_dashboard_reader.sql. No SQL execution, repo imports, dotenv, network or DB.

These detect regressions only; PostgreSQL semantics are checked separately in a
disposable local container (see docs/component_1_dashboard.md).
"""
from pathlib import Path
import re
import unittest

SQL = Path(__file__).resolve().parents[2] / 'research/component_1/sql'
VIEWS = ('dashboard_channel_latest', 'dashboard_channel_daily', 'dashboard_collection_runs')
ALLOWED_LITERALS = {'owned', 'approved', 'Asia/Colombo', '60 days', '61 days'}
VIEW_TABLES = {'channels', 'organizations', 'cohort_channels', 'cohorts', 'channel_stats_history',
               'video_stats_history', 'videos', 'collection_runs'}


def code(text):
    return re.sub(r'--[^\n]*', '', text)


def literals(text):
    return re.findall(r"'((?:[^']|'')*)'", text)


def view_body(sql, name):
    return sql.split(f'CREATE VIEW c1.{name} ')[1].split(';')[0]


def owned_cte(body):
    return re.search(r'WITH owned AS \((.*?)\n\)', body, re.S).group(1)


def final_select(body):
    return body.rsplit('\nSELECT ', 1)[1].split('\nFROM ')[0]


class C1DashboardSQLStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (SQL / '006_dashboard_reader.sql').read_text(encoding='utf-8')
        cls.sql = code(cls.raw)
        cls.verify = (SQL / '006_verify_dashboard_reader.sql').read_text(encoding='utf-8')
        cls.bootstrap = (SQL / '004_bootstrap_v0_3_0.sql').read_text(encoding='utf-8')
        cls.all_sql = {p.name: code(p.read_text(encoding='utf-8')) for p in SQL.glob('*.sql')}
        cls.txns = re.findall(r'BEGIN;(.*?)COMMIT;', cls.sql, re.S)

    def test_three_separate_transactions(self):
        self.assertEqual(len(self.txns), 3)
        self.assertEqual(self.sql.count('BEGIN;'), 3)
        role, views, connect = (t.strip() for t in self.txns)
        self.assertTrue(role.startswith('CREATE ROLE c1_dashboard_reader '))
        self.assertEqual(role.count(';'), 1)
        self.assertTrue(views.startswith('SET LOCAL ROLE c1_owner;'))
        self.assertLess(views.index('SET LOCAL ROLE'), views.index('CREATE VIEW'))
        self.assertIn("GRANT CONNECT ON DATABASE %I TO c1_dashboard_reader", connect)
        self.assertNotIn('CREATE', connect)

    def test_reader_role_has_no_special_powers(self):
        self.assertEqual(re.findall(r'CREATE ROLE (\w+)', self.sql), ['c1_dashboard_reader'])
        line = re.search(r'CREATE ROLE c1_dashboard_reader ([^;]+);', self.sql).group(1).split()
        self.assertEqual(line[:7], ['LOGIN', 'NOSUPERUSER', 'NOCREATEDB', 'NOCREATEROLE', 'NOINHERIT',
                                    'NOREPLICATION', 'NOBYPASSRLS'])
        self.assertEqual(line[7:], ['CONNECTION', 'LIMIT', '5'])

    def test_no_password_mutation_definer_or_other_schemas(self):
        for text in (self.sql, code(self.verify)):
            keywords = re.sub(r"'(?:[^']|'')*'", "''", text)
            self.assertNotRegex(keywords, r'(?i)\b(?:PASSWORD|ALTER ROLE|DROP|DELETE|INSERT|UPDATE|TRUNCATE)\b')
            self.assertNotIn('SECURITY DEFINER', text.upper())
            self.assertNotRegex(text, r'(?i)\b(?:research|annotation|public|auth|storage)\s*\.')
            self.assertNotRegex(text, r'(?i)retention_purge')

    def test_reader_is_granted_three_views_usage_and_connect_only(self):
        grants = sorted(g.strip() for g in re.findall(r'GRANT ([^;\']+?) TO c1_dashboard_reader', self.sql))
        self.assertEqual(grants, [
            'CONNECT ON DATABASE %I',
            'SELECT ON c1.dashboard_channel_latest, c1.dashboard_channel_daily, c1.dashboard_collection_runs',
            'USAGE ON SCHEMA c1'])
        for name, text in self.all_sql.items():
            if name != '006_dashboard_reader.sql':
                self.assertNotIn('c1_dashboard_reader', text, name)
        # Nobody else is granted the dashboard views, and the reader gets no model view.
        for target in re.findall(r'GRANT [^;]*dashboard_[^;]* TO (\w+)', self.sql):
            self.assertEqual(target, 'c1_dashboard_reader')
        self.assertNotRegex(self.sql, r'training_observations|evaluation_observations')
        self.assertIn('REVOKE ALL ON c1.dashboard_channel_latest, c1.dashboard_channel_daily, '
                      'c1.dashboard_collection_runs FROM PUBLIC;', self.sql)
        self.assertLess(self.sql.index('REVOKE ALL ON c1.dashboard_'), self.sql.index('GRANT SELECT ON c1.dashboard_'))

    def test_views_are_owner_rights_barriers(self):
        self.assertEqual(tuple(re.findall(r'CREATE VIEW c1\.(\w+) ', self.sql)), VIEWS)
        for name in VIEWS:
            self.assertTrue(view_body(self.sql, name).startswith(
                'WITH (security_barrier = true, security_invoker = false) AS'), name)

    def test_identical_owned_filter_requires_owned_approved_and_non_holdout(self):
        ctes = [owned_cte(view_body(self.sql, name)) for name in VIEWS]
        self.assertEqual(len(set(ctes)), 1)
        cte = ctes[0]
        self.assertIn('WHERE o.is_holdout = false', cte)
        self.assertIn("m.role = 'owned' AND c.approval_status = 'approved'", cte)
        self.assertRegex(cte, r"AND NOT EXISTS \(SELECT 1 FROM c1\.cohort_channels m\s+"
                              r"WHERE m\.channel_id = ch\.channel_id AND m\.role <> 'owned'\)")
        self.assertEqual(len(re.findall(r'\bis_holdout\b', self.sql)), 3)

    def test_every_observation_and_video_read_goes_through_owned(self):
        for name in VIEWS:
            body = view_body(self.sql, name)
            tables = set(re.findall(r'\bc1\.(\w+)', body))
            self.assertTrue(tables <= VIEW_TABLES, (name, tables - VIEW_TABLES))
            history = re.findall(r'FROM c1\.(?:channel|video)_stats_history h', body)
            joined = re.findall(r'FROM c1\.(?:channel|video)_stats_history h\s+'
                                r'JOIN owned w ON w\.channel_id = h\.channel_id', body)
            self.assertEqual(len(history), len(joined), name)
            for videos in re.findall(r'FROM c1\.videos v[^)]*', body):
                self.assertEqual(videos, 'FROM c1.videos v WHERE v.channel_id = w.channel_id')
        runs = view_body(self.sql, 'dashboard_collection_runs')
        self.assertIn('AND EXISTS (SELECT 1 FROM c1.cohort_channels m JOIN owned w ON w.channel_id = m.channel_id',
                      runs)
        self.assertIn("WHERE c.approval_status = 'approved'", runs)

    def test_outputs_expose_no_organization_role_or_run_internals(self):
        for name in VIEWS:
            columns = final_select(view_body(self.sql, name))
            self.assertNotRegex(columns, r'(?i)organization|role|holdout|cohort|version|run_id|work_id|'
                                         r'summary|failure|attempt|payload|staged|lease|fence')
        for forbidden in ('summary', 'failure_code', 'staged_response', 'payload_hash', 'collection_work'):
            self.assertNotIn(forbidden, self.sql)

    def test_views_hard_code_no_channels_or_organizations(self):
        for name in VIEWS:
            self.assertTrue(set(literals(view_body(self.sql, name))) <= ALLOWED_LITERALS, name)
        for text in (self.raw, self.verify):
            self.assertNotRegex(text, r'UC[A-Za-z0-9_-]{22}')
            self.assertNotRegex(text, r'(?i)derana|maharaja')

    def test_verify_script_is_read_only_and_reads_dashboard_views_only(self):
        statements = [s.strip() for s in code(self.verify).split(';') if s.strip()]
        self.assertEqual(statements[:2], ['BEGIN READ ONLY', "SET LOCAL statement_timeout = '15s'"])
        self.assertEqual(statements[-1], 'ROLLBACK')
        for statement in statements[2:-1]:
            self.assertRegex(statement, r'^SELECT\b')
        self.assertEqual(set(re.findall(r'\bc1\.(\w+)', self.verify)), set(VIEWS))

    def test_filter_rule_selects_exactly_the_owned_bootstrap_channels(self):
        """Applies the owned CTE's rule in Python to the 004 seed (cohort approved)."""
        orgs = dict(re.findall(r"\('(\w+)', '[^']+', 'LK', (true|false)\)", self.bootstrap))
        channels = dict(re.findall(r"\('(UC[\w-]{22})', '(derana|capital_maharaja)', '", self.bootstrap))
        members = re.findall(r"\('component_1_derana_vs_cm', '0\.3\.0', '(UC[\w-]{22})', '(\w+)'\)", self.bootstrap)
        self.assertEqual((len(orgs), len(channels), len(members)), (2, 41, 41))

        def owned(memberships, holdout):
            return {cid for cid, org in channels.items()
                    if holdout[org] == 'false'
                    and any(m == cid and r == 'owned' for m, r in memberships)
                    and not any(m == cid and r != 'owned' for m, r in memberships)}

        selected = owned(members, orgs)
        self.assertEqual(len(selected), 18)
        self.assertEqual({channels[c] for c in selected}, {'derana'})
        self.assertEqual(selected, {c for c, r in members if r == 'owned'})
        # A second membership with another role removes a channel; a holdout organization removes all of it.
        one = sorted(selected)[0]
        self.assertNotIn(one, owned(members + [(one, 'competitor')], orgs))
        self.assertEqual(owned(members, {**orgs, 'derana': 'true'}), set())


if __name__ == '__main__':
    unittest.main()
