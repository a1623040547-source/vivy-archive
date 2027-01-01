"""Paired offline checks for the packaged chapter, matcher and SQLite controls."""
import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

from pack import pack


def rank(index, requests, classes, groups=True, entry='dev.vivy.archive.Rank'):
    rows = [('exact', term, key) for term, keys in index['terms'].items() for key in keys]
    if groups:
        rows.extend(('field', key, field) for key, fields in index['fields'].items() for field in fields)
        rows.extend(('mask', word) for word in index['compounds'])
        rows.extend(('concept', alias, group) for group, aliases in index['concepts'].items()
                    for alias in aliases)
        rows.extend(('match', *group) for group in index['matches'])
    rows.extend(('query', q) for q in requests)
    return subprocess.check_output(['java', '-cp', classes, entry],
        input=''.join('\t'.join(row) + '\n' for row in rows), encoding='utf-8').splitlines()


class LookupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.book = json.loads(Path('books/cookbook.json').read_text())
        pack(self.book, self.root)

    def test_groups(self):
        subprocess.run(['javac', '-d', self.root, 'src/Terms.java', 'tests/Rank.java'], check=True)
        index = json.loads((self.root / 'catalog.json').read_text())
        queries = ['最近五条笔记打开很慢', '给列表加索引后回调次数少了，手机会更快吗',
                   'recent notes slow to open', '服务暂停', '写笔记', 'SQL callbacks',
                   'Show a list of files', 'Slow replies', '给笔记本换电池']
        self.assertEqual(rank(index, queries, self.root, False)[:2], ['', ''])
        self.assertEqual(rank(index, queries, self.root),
                         ['decision experiment', 'experiment', 'decision experiment',
                          '', '', 'experiment', '', '', ''])

        queries = ['笔记本开机很慢', '笔记同步很慢排查网络', 'latest notes take forever to load',
                   '记录仪打开速度很慢', '笔记列表上传迟缓', 'Sorting a video collection is slow',
                   '笔记本电脑打开慢，另一个项目的列表加载也慢']
        self.assertEqual(rank(index, queries, self.root),
                         ['', '', 'decision experiment', '', '', '', 'decision experiment'])

        queries = ['笔记加载并不慢，照片显示很慢', '笔记加载很慢，手机没有卡顿',
                   'No delay opening notes', 'No signal and loading entries takes ages',
                   'Notes open instantly but refreshing photos is slow',
                   '索引和回调只是书后名词表', 'Does adding an index improve UI latency?']
        self.assertEqual(rank(index, queries, self.root),
                         ['', 'decision experiment', '', 'decision experiment', '', '', 'experiment'])

        queries = ["I don’t know why it's so slow to load these notes", "I don't think loading notes is slow",
                   "不知道为什么最近刷新记录很慢", "不清楚为何打开笔记没有延迟",
                   "I have no idea why there is no lag when loading the list", "笔记加载没变慢",
                   "We cannot tell why the list is slow to open", "我没说打开笔记慢"]
        self.assertEqual(rank(index, queries, self.root),
                         ['decision experiment', '', 'decision experiment', '', '', '',
                          'decision experiment', ''])

        queries = ['列表打开并不慢我想知道为什么', '不清楚为什么打开笔记要等很久',
                   'Can a database index reduce delays in retry checks?',
                   'No delays opening the list', '加载记录不慢为什么打开笔记很慢']
        self.assertEqual(rank(index, queries, self.root),
                         ['', 'decision experiment', 'experiment', '', 'decision experiment'])

        fields = ('title', 'when', 'method', 'avoid', 'verify')
        originals = [(u[name], u['id']) for u in self.book['units'] for name in fields]
        self.assertEqual(rank(index, [text for text, _ in originals], self.root),
                         [key for _, key in originals])
        self.assertEqual(rank(index, ['ordered pizza', 'one decision', 'chapter two humans'],
                              self.root), ['', '', ''])

    def test_invalid_reference(self):
        self.book['units'][0]['matches'] = [['collection', 'missing']]
        with self.assertRaises(ValueError):
            pack(self.book, self.root)

    def test_replay(self):
        card = json.loads((self.root / 'experiment.card').read_text())
        self.assertEqual(card['replay'], 'experiment/replay')
        self.assertNotIn('reproduction', card)
        replay = json.loads((self.root / 'experiment.replay').read_text())
        self.assertEqual(replay['version'], card['version'])
        fixture = replay['reproduction']
        db = sqlite3.connect(':memory:', cached_statements=0)
        self.addCleanup(db.close)
        db.execute(fixture['table'])
        db.executemany('INSERT INTO note VALUES(?,?,?)', ((i, i % 100, i // 200) for i in range(1, 10001)))

        def measure(statement):
            calls = 0
            def step():
                nonlocal calls
                calls += 1
            db.set_progress_handler(step, 1)
            try:
                rows = [r[0] for r in db.execute(statement)]
            finally:
                db.set_progress_handler(None, 0)
            return rows, calls

        def trial():
            rows = [measure(item['query']) for item in fixture['cases']]
            missing_tie = measure(fixture['cases'][0]['query'].replace(', id DESC', ''))
            pages = db.execute('PRAGMA page_count').fetchone()[0]
            db.execute('SAVEPOINT write_check')
            work = measure('INSERT INTO note VALUES(10001,1,50)')[1]
            db.execute('ROLLBACK TO write_check')
            db.execute('RELEASE write_check')
            return rows, missing_tie, pages, work

        before = trial()
        db.execute(fixture['intervention'])
        after = trial()
        for n, case in enumerate(fixture['cases']):
            self.assertEqual(before[0][n][0], case['expected'])
            self.assertEqual(after[0][n][0], case['expected'])
            if sqlite3.sqlite_version == '3.43.2':
                self.assertEqual([before[0][n][1], after[0][n][1]], case['callbacks'])
        if sqlite3.sqlite_version == '3.43.2':
            reviewed = json.loads(Path('books/cookbook.review.json').read_text())['experiment']
            self.assertEqual([before[1][0][-1], after[1][0][-1]], reviewed['unstableLast'])
            self.assertNotEqual(before[1][0], after[1][0])
            self.assertLess(after[1][1], before[1][1])
        print(sqlite3.sqlite_version, 'baseline', before, 'indexed', after)
