"""Text checks for 007, 008 and 009 (model reader). No SQL execution, repo imports, dotenv, network or DB.

These detect regressions only; they do not parse or execute PostgreSQL.
"""
from pathlib import Path
import re
import unittest

SQL = Path(__file__).resolve().parents[2] / 'research/component_1/sql'
CUTOFF = "'2026-12-14 00:00:00+05:30'"


def code(text):
    return re.sub(r'--[^\n]*', '', text)


def statements(text):
    return [s.strip() for s in code(text).split(';') if s.strip()]


def keywords(text):
    return re.sub(r"'(?:[^']|'')*'", "''", code(text))


class C1ModelReaderCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (SQL / '007_model_reader_check.sql').read_text(encoding='utf-8')
        cls.sql = code(cls.raw)

    def test_read_only_transaction_always_rolled_back(self):
        parts = statements(self.raw)
        self.assertEqual(parts[0], 'BEGIN READ ONLY')
        self.assertEqual(parts[-1], 'ROLLBACK')
        for statement in parts[1:-1]:
            self.assertRegex(statement, r'^(SET LOCAL statement_timeout|SELECT)\b')
        self.assertNotRegex(keywords(self.raw), r'(?i)\b(INSERT|UPDATE|DELETE|TRUNCATE|GRANT|REVOKE|ALTER|CREATE|DROP|COMMIT|SET ROLE|SET SESSION)\b')

    def test_reads_training_view_and_catalog_only(self):
        sources = set(re.findall(r'\b(?:FROM|JOIN)\s+([\w.]+)', self.sql))
        self.assertEqual(sources, {'c1.training_observations', 'pg_class', 'pg_namespace',
                                   'information_schema.columns'})
        # The holdout view appears only inside one privilege check, never as a source.
        self.assertEqual(self.sql.count('evaluation_observations'), 1)
        self.assertIn("has_table_privilege('c1.evaluation_observations', 'SELECT')", self.sql)

    def test_expected_results_and_cutoff(self):
        for column in ('login_role', 'c1_selectable_expected_training_only', 'c1_writable_expected_0',
                       'evaluation_select_expected_false', 'channels_expected_18',
                       'organizations_expected_derana', 'duplicate_observations_expected_0'):
            self.assertIn(column, self.sql)
        self.assertEqual(self.sql.count(CUTOFF), 2)
        self.assertIn("table_name = 'training_observations'", self.sql)


class C1ModelReaderGrantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.revoke = (SQL / '008_model_reader_training_only.sql').read_text(encoding='utf-8')
        cls.grant = (SQL / '009_model_reader_grant_evaluation.sql').read_text(encoding='utf-8')

    def check_shape(self, raw, change):
        parts = statements(raw)
        self.assertEqual(parts[:3], ['BEGIN', 'SET LOCAL ROLE c1_owner', change])
        self.assertEqual(parts[-1], 'COMMIT')
        self.assertTrue(parts[3].startswith('DO $verify$'))
        self.assertIn('RAISE EXCEPTION', parts[3])
        body = keywords(raw)
        self.assertEqual(len(re.findall(r'\b(?:GRANT|REVOKE)\b', body)), 1)
        self.assertNotRegex(body, r'(?i)\b(INSERT|UPDATE|DELETE|TRUNCATE|ALTER|CREATE|DROP|PASSWORD)\b')
        self.assertNotIn('training_observations', change)

    def test_008_revokes_holdout_view_only(self):
        self.check_shape(self.revoke, 'REVOKE SELECT ON c1.evaluation_observations FROM c1_model_reader')
        self.assertIn("IF has_table_privilege('c1_model_reader', 'c1.evaluation_observations', 'SELECT')",
                      self.revoke)
        self.assertIn("OR NOT has_table_privilege('c1_model_reader', 'c1.training_observations', 'SELECT')",
                      self.revoke)

    def test_009_restores_holdout_view_only(self):
        self.check_shape(self.grant, 'GRANT SELECT ON c1.evaluation_observations TO c1_model_reader')
        self.assertIn("IF NOT has_table_privilege('c1_model_reader', 'c1.evaluation_observations', 'SELECT')",
                      self.grant)
        self.assertIn("OR NOT has_table_privilege('c1_model_reader', 'c1.training_observations', 'SELECT')",
                      self.grant)

    def test_009_is_documented_as_evaluation_time_only(self):
        self.assertIn('Run only at evaluation time', self.grant)
        self.assertIn('009_model_reader_grant_evaluation.sql grants it back', self.revoke)


if __name__ == '__main__':
    unittest.main()
