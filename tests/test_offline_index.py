import json
import unittest
from pathlib import Path

from offline_index import Index, SyntheticReview
from preflight import digest
from review_index import verify_selection


class ReviewTest(unittest.TestCase):
    def test_replay_requires_current_index_and_selection(self):
        units = {u['id']:u for u in json.loads(Path('books/cookbook.json').read_bytes())['units']}
        units.update(json.loads(Path('tests/lab.json').read_bytes()))
        examples = json.loads(Path('tests/author_examples.json').read_bytes())
        first, second = list(units)[:2]
        cases = [('case', first, [first], {})]
        candidate = {'ids': [first]}
        rows = [{'arms': {'candidate': candidate}}]
        version = Index(units, units, examples).version
        verify_selection(version, cases, rows)
        units[first]['method'] += ' revised'
        with self.assertRaisesRegex(ValueError, 'Index version'):
            verify_selection(Index(units, units, examples).version, cases, rows)
        candidate['ids'] = [second]
        with self.assertRaisesRegex(ValueError, 'Selection mismatch'):
            verify_selection(version, cases, rows)

    def test_author_review_and_revocation(self):
        units = {u['id']:u for u in json.loads(Path('books/cookbook.json').read_bytes())['units']}
        units.update(json.loads(Path('tests/lab.json').read_bytes()))
        old = Index(units, units, {})
        trial = SyntheticReview(old, ['a','b'])
        query = 'A curator must audit a transcript for a transcription error'
        self.assertEqual(old.select(query), [])
        args = ('a', [], [], digest(b'synthetic work product'), 47)
        trial.record(*args)
        self.assertFalse(trial.events)
        trial.enabled = True
        trial.record(*args)
        trial.record(*args)
        self.assertEqual(len(trial.events),1)
        self.assertNotIn(query,json.dumps(trial.events))
        with self.assertRaises(ValueError):
            trial.record('b', [], ['index'], digest(b'x'), 23)
        # Only editor-authored, synthetic examples qualify. No implicit label on missed exposure.
        self.assertEqual(trial.propose([]),{})
        review = [('a','provenance',True,'Audit a transcript against its source recording for transcription errors.')]
        candidate = Index(units,units,trial.propose(review))
        self.assertNotEqual(candidate.version,old.version)
        self.assertEqual(candidate.select(query),['provenance'])
        self.assertEqual(old.select(query),[])
        self.assertEqual(trial.events['a']['version'],old.version)
        trial.revoke()
        trial.record(*args)
        self.assertEqual((trial.events,trial.propose(review)),({},{}))
        self.assertEqual(Index(units,units,trial.propose(review)).version,old.version)
        self.assertEqual(Index(units,[],{}).select('provenance'),[])
