"""Text checks for run_health.sql. No SQL execution, repo imports, dotenv, network or DB."""
from pathlib import Path
import re
import unittest

SQL = Path(__file__).resolve().parents[2] / 'research/component_1/sql'


def code(text):
    return re.sub(r'--[^\n]*', '', text)


class C1RunHealthSQLStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (SQL / 'run_health.sql').read_text(encoding='utf-8')
        cls.sql = code(cls.raw)
        # psql meta-commands are not SQL statements.
        cls.statements = [s.strip() for s in re.sub(r'(?m)^\\.*$', '', cls.sql).split(';') if s.strip()]

    def test_read_only_transaction_always_rolled_back(self):
        self.assertEqual(self.statements[0], 'BEGIN READ ONLY')
        self.assertEqual(self.statements[-1], 'ROLLBACK')
        for statement in self.statements[1:-1]:
            self.assertRegex(statement, r'^(SET LOCAL statement_timeout|SELECT)\b')
        keywords = re.sub(r"'(?:[^']|'')*'", "''", self.sql)
        self.assertNotRegex(keywords, r'(?i)\b(INSERT|UPDATE|DELETE|TRUNCATE|GRANT|REVOKE|ALTER|CREATE|DROP|COMMIT|SET ROLE)\b')

    def test_reads_only_collector_readable_run_tables(self):
        sources = set(re.findall(r'\b(?:FROM|JOIN)\s+(c1\.\w+)', self.sql))
        self.assertEqual(sources, {'c1.cohorts', 'c1.collection_runs', 'c1.collection_work'})
        for column in ('staged_response', 'outcomes', 'summary', 'lease_owner', 'payload_hash'):
            self.assertNotRegex(self.sql, rf'\b{column}\b')

    def test_reports_status_attempts_and_failure_codes(self):
        for name in ('r.status', 'r.attempts_reserved', 'w.status', 'w.failure_code',
                     "'TOTAL_BUDGET'", "'DISCOVERY_BUDGET'", "'RETRY_LIMIT'", 'Night without a run'):
            self.assertIn(name, self.sql)
        self.assertIn('GROUP BY r.collection_date, w.phase, w.status, w.failure_code', self.sql)


if __name__ == '__main__':
    unittest.main()
