"""Transfer the experiment chapter to mixed-order unread threads."""
import sqlite3
import unittest


class InboxTest(unittest.TestCase):
    def test_unread_threads(self):
        db = sqlite3.connect(':memory:', cached_statements=0)
        self.addCleanup(db.close)
        db.execute('CREATE TABLE thread(id INTEGER PRIMARY KEY, account INTEGER, unread INTEGER, updated INTEGER)')
        data = [(i, i % 17, i % 4 != 0, i // 170) for i in range(1, 30001)]
        db.executemany('INSERT INTO thread VALUES(?,?,?,?)', data)
        expected = [r[0] for r in sorted(data, key=lambda r: (-r[3], r[0])) if r[1] == 3 and r[2]][:7]
        read = ('SELECT id FROM thread WHERE account=3 AND unread=1 '
                'ORDER BY updated DESC, id ASC LIMIT 7')
        report = 'SELECT count(*) FROM thread WHERE updated=20'

        def run(sql):
            count = 0
            def tick():
                nonlocal count
                count += 1
            db.set_progress_handler(tick, 1)
            try:
                rows = [r[0] for r in db.execute(sql)]
            finally:
                db.set_progress_handler(None, 0)
            return rows, count

        def trial():
            result, work = run(read)
            self.assertEqual(result, expected)
            total, scan = run(report)
            self.assertEqual(total, [170])
            pages = db.execute('PRAGMA page_count').fetchone()[0]
            db.execute('SAVEPOINT snapshot')
            _, write = run('INSERT INTO thread VALUES(30001,3,1,185)')
            db.execute('ROLLBACK TO snapshot')
            db.execute('RELEASE snapshot')
            return dict(read=work, control=scan, write=write, pages=pages)

        before = trial()
        db.execute('CREATE INDEX unread_order ON thread(account, unread, updated DESC, id ASC)')
        after = trial()
        wrong, wrong_cost = run(read.replace('id ASC', 'id DESC'))
        self.assertNotEqual(wrong, expected)
        self.assertLess(after['read'], before['read'])
        print('SQLite', sqlite3.sqlite_version, 'ordered IDs', expected, before, after,
              'wrong direction', wrong, wrong_cost)
