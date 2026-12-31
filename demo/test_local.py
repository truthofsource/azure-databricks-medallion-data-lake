import hashlib
import sqlite3
import unittest

from local_demo import HERE, EXPECTED, load


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.data = (HERE / "approved.jsonl").read_bytes()
        self.first = load(self.db, self.data, EXPECTED)

    def test_replay_preserves_counts(self):
        self.assertEqual(load(self.db, self.data, EXPECTED), self.first)
        self.assertEqual(self.first, [
            ("batch-001", "policy", 1, 2), ("batch-001", "training", 1, 1)])
        self.assertEqual(self.db.execute("SELECT count(*) FROM bronze").fetchone(), (3,))

    def test_conflict_rolls_back(self):
        changed = self.data.replace(b'"v1"', b'"v2"', 1)
        with self.assertRaisesRegex(ValueError, "Conflicting replay"):
            load(self.db, changed, hashlib.sha256(changed).hexdigest())
        self.assertEqual(load(self.db, self.data, EXPECTED), self.first)

    def test_duplicate_source_blocked(self):
        changed = self.data.replace(b'"A"', b'"C"', 1)
        with self.assertRaises(ValueError):
            load(self.db, changed, hashlib.sha256(changed).hexdigest())

    def test_report_does_not_include_file_ids(self):
        columns = [row[1] for row in self.db.execute("PRAGMA table_info(gold)")]
        self.assertEqual(columns, ["batch_id", "category", "documents", "source_rows"])

    def test_digest_required(self):
        with self.assertRaises(ValueError):
            load(self.db, self.data + b" ", EXPECTED)
