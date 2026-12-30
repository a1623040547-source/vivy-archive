import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pack import pack


class EditionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.book = json.loads(Path('books/cookbook.json').read_text())
        self.unit = self.book['units'][0]

    def test_agent_and_reader_share_evidence(self):
        pack(self.book, self.root)
        catalog = json.loads((self.root / 'catalog.json').read_bytes())
        for unit in self.book['units']:
            key = unit['id']
            card = json.loads((self.root / (key + '.card')).read_bytes())
            self.assertNotIn('body', card)
            self.assertNotIn(unit['body'], str(catalog))
            self.assertEqual(card['evidence'], unit['evidence'])
            self.assertEqual(card['version'], self.book['version'])
            self.assertEqual(json.loads((self.root / (key + '.page')).read_bytes()), unit)
            for target in card['related']:
                self.assertIn(key, catalog['incoming'][target])

    def invalid(self):
        with self.assertRaises(ValueError):
            pack(self.book, self.root)
        self.assertFalse(list(self.root.iterdir()))

    def test_replay_directory_only_advertises_packed_fixtures(self):
        pack(self.book, self.root)
        catalog = json.loads((self.root / 'catalog.json').read_bytes())
        replays = {p.stem: p.stem + '/replay' for p in self.root.glob('*.replay')}
        self.assertEqual(catalog['replays'], replays)
        self.assertTrue(replays)
        for key in catalog['titles']:
            card = json.loads((self.root / (key + '.card')).read_bytes())
            self.assertEqual(replays.get(key), card.get('replay'))

    def test_duplicate(self):
        self.book['units'].append(self.unit)
        self.invalid()

    def test_broken_reference(self):
        self.unit['related'].append('absent')
        self.invalid()

    def test_bad_source(self):
        self.unit['evidence'][0]['url'] = 'file:///private'
        self.invalid()

    def test_output_budget(self):
        self.unit['method'] = 'x' * 4100
        self.invalid()

    def test_id_is_not_a_path(self):
        self.unit['id'] = '../outside'
        self.invalid()

    def test_reference_claims(self):
        experiment = self.book['units'][2]
        for value, wrong in [('30,913 to 35', '30,913 to 350,000'), ('9407', '9408'),
                             ('30,213', '30,214'), ('9907', '9908')]:
            with self.subTest(value=value):
                original = experiment['body']
                experiment['body'] = original.replace(value, wrong)
                self.invalid()
                experiment['body'] = original
        experiment['reproduction']['cases'][0]['callbacks'][1] = 350000
        experiment['body'] = original.replace('30,913 to 35', '30,913 to 350,000')
        self.invalid()

    def test_replay_inputs_require_review(self):
        replay = self.book['units'][2]['reproduction']
        target, control = replay['cases']
        for obj, key, old, new in [
            (target, 'query', 'project=7', 'project=8'),
            (control, 'query', 'tick=20', 'tick=21'),
            (replay, 'seed', '10000', '1000'),
            (replay, 'intervention', 'tick DESC', 'tick ASC'),
            (replay, 'measure', 'callback, 1)', 'callback, 10)'),
        ]:
            with self.subTest(key=key, old=old):
                original = obj[key]
                obj[key] = original.replace(old, new)
                self.invalid()
                obj[key] = original

    def test_reviewed_bindings(self):
        links = self.book['units'][2]['evidence']
        links[0]['url'] = 'https://example.invalid/irrelevant'
        self.invalid()
        links[0] = self.unit['evidence'][0]
        self.invalid()

    def test_incomplete_reproduction(self):
        self.unit["reproduction"] = {"environment": "unspecified"}
        self.invalid()

    def test_replay_budget(self):
        self.book["units"][2]["reproduction"]["negative"] = "x" * 4100
        self.invalid()
