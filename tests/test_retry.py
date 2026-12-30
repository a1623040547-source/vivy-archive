"""Transfer the cookbook experiment to a tenant's retry queue."""
import sqlite3
import unittest


class RetryChecks(unittest.TestCase):
    def test_due_work(self):
        db = sqlite3.connect(':memory:', cached_statements=0)
        self.addCleanup(db.close)
        db.execute('CREATE TABLE job(tenant INT, state TEXT, retry_at INT, bytes INT)')
        rows = [(i % 31, 'waiting' if i % 7 == 0 else 'done',
                 None if i % 53 == 0 else i % 1009, i + 1) for i in range(20000)]
        rows.extend([(5, 'waiting', 500, 1), (5, 'waiting', None, 2)])
        db.executemany('INSERT INTO job VALUES(?,?,?,?)', rows)
        db.commit()
        due = [b for t, s, r, b in rows if t == 5 and s == 'waiting' and r is not None and r <= 500]
        query = "SELECT count(*),sum(bytes) FROM job WHERE state='waiting' AND tenant=? AND retry_at<=?"
        self.assertNotEqual(db.execute(query.replace('<=', '<'), (5, 500)).fetchone(),
                            (len(due), sum(due)))

        def measure(sql, params):
            calls = 0

            def tick():
                nonlocal calls
                calls += 1

            db.set_progress_handler(tick, 1)
            try:
                result = db.execute(sql, params).fetchone()
            finally:
                db.set_progress_handler(None, 0)
            return result, calls

        def run():
            result, reads = measure(query, (5, 500))
            self.assertEqual(result, (len(due), sum(due)))
            pages = db.execute('PRAGMA page_count').fetchone()[0]
            db.execute('BEGIN')
            try:
                _, writes = measure('INSERT INTO job VALUES(?,?,?,?)', (5, 'waiting', 490, 3))
            finally:
                db.rollback()
            return reads, writes, pages

        before = run()
        db.execute("CREATE INDEX retry ON job(tenant,retry_at,bytes) WHERE state='waiting'")
        after = run()
        print('SQLite', sqlite3.sqlite_version, 'due', (len(due), sum(due)),
              'page size', db.execute('PRAGMA page_size').fetchone()[0],
              'read callbacks, write callbacks, pages', before, after)
        self.assertLess(after[0], before[0])
        self.assertGreater(after[1], before[1])
        self.assertGreater(after[2], before[2])
