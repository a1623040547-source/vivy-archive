import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from preflight import DIMENSIONS, digest, screen, snapshot


class ScreeningTests(unittest.TestCase):
    def check(self, profile, run):
        return screen(profile, run, self.files)

    def store(self, data):
        ref = digest(data)
        (self.files / ref).write_bytes(data)
        return ref

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.files = Path(folder.name)
        self.profile = snapshot({**dict.fromkeys(DIMENSIONS, 'fixture'),
                                 'cases': {'a': ['index'], 'b': []}})
        self.positive = dict(id='a', expected=['index'], observed=True, selected=['index'],
                             used=True, input_tokens=10, elapsed_ms=8, artifacts={
                                 'plain': dict(ref=self.store(b'original'), accepted=False),
                                 'assisted': dict(ref=self.store(b'revised'), accepted=True)})
        self.negative = dict(id='b', expected=[], observed=True, selected=[], input_tokens=8, elapsed_ms=3)
        self.run = dict(snapshot=copy.deepcopy(self.profile), cases=[self.positive, self.negative])

    def test_same_pair_cannot_win_twice(self):
        profile = snapshot({**self.profile, 'cases': {'a': ['index'], 'b': [], 'c': ['index']}})
        extra = copy.deepcopy(self.positive)
        extra['id'] = 'c'
        run = dict(snapshot=profile, cases=[self.positive, self.negative, extra])
        report = self.check(profile, run)
        self.assertEqual(report['totals']['wins'], 1)
        self.assertIn('invalid_artifact_pair', report['reasons'])
        self.assertEqual(report['decision'], 'skip')
        extra['artifacts']['assisted']['ref'] = self.store(b'another revision')
        self.assertEqual(self.check(profile, run)['totals']['wins'], 2)

    def test_off_target_gain_cannot_qualify(self):
        # Four unused hits and one unrelated win clear aggregate retrieval thresholds.
        cases = [dict(self.positive, id=str(i), used=False) for i in range(4)]
        cases += [dict(self.positive, selected=['experiment']), self.negative]
        profile = snapshot({**self.profile, 'cases': {c['id']: c['expected'] for c in cases}})
        report = self.check(profile, dict(snapshot=profile, cases=cases))
        self.assertEqual(report['totals']['hits'], 4)
        self.assertEqual(report['totals']['extras'], 1)
        self.assertEqual(report['totals']['wins'], 0)
        self.assertEqual(report['totals']['off_target_wins'], 1)
        self.assertEqual(report['decision'], 'skip')
        self.assertIn('no_paired_gain', report['reasons'])

    def test_snapshot_changes(self):
        self.assertEqual(self.check(self.profile, self.run)['decision'], 'independent_review')
        for name in self.profile:
            with self.subTest(name=name):
                report = self.check({**self.profile, name: 'changed'}, self.run)
                self.assertEqual(report['decision'], 'skip')
                self.assertEqual(report['changed'], [name])

    def test_not_exposed_or_not_used(self):
        self.positive.update(observed=False, selected=None)
        report = self.check(self.profile, self.run)
        self.assertEqual(report['totals']['targets'], 0)
        self.assertEqual(report['totals']['invalid'], 0)
        self.assertIn('incomplete_coverage', report['reasons'])
        self.positive.update(observed=True, selected=['index'], used=False)
        report = self.check(self.profile, self.run)
        self.assertEqual(report['totals']['hits'], 1)
        self.assertEqual(report['totals']['paired'], 0)
        self.assertEqual(report['decision'], 'skip')

    def test_invalid_is_not_abstention(self):
        self.negative['selected'] = None
        report = self.check(self.profile, self.run)
        self.assertEqual(report['totals']['negative_errors'], 1)
        self.assertIn('invalid_selection', report['reasons'])

    def test_no_gain_and_unbound_evidence(self):
        self.positive['artifacts']['assisted']['accepted'] = False
        del self.run['snapshot']
        self.assertEqual(self.check(self.profile, self.run)['reasons'],
                         ['unbound_history', 'no_paired_gain'])

    def test_dropped_case_or_changed_answer(self):
        self.negative['expected'] = ['experiment']
        self.assertIn('case_manifest_changed', self.check(self.profile, self.run)['reasons'])
        self.run['cases'].pop()
        self.assertIn('case_manifest_changed', self.check(self.profile, self.run)['reasons'])

    def test_bad_references_on_either_side(self):
        arms = self.positive['artifacts']
        for side, other in [('plain', 'assisted'), ('assisted', 'plain')]:
            valid = arms[side]['ref']
            for bad in [arms[other]['ref'], '   ', True, None, {}, '../outside',
                        digest(b'absent'), self.store(b''), self.store(b'  \n')]:
                with self.subTest(side=side, bad=bad):
                    arms[side]['ref'] = bad
                    report = self.check(self.profile, self.run)
                    self.assertEqual(report['decision'], 'skip')
                    self.assertEqual(report['totals']['paired'], 0)
                    self.assertEqual(report['totals']['wins'], 0)
                    self.assertIn('invalid_artifact_pair', report['reasons'])
            arms[side]['ref'] = valid

    def test_tampering_and_missing_store(self):
        self.assertEqual(screen(self.profile, self.run)['decision'], 'skip')
        ref = self.positive['artifacts']['assisted']['ref']
        (self.files / ref).write_bytes(b'original')
        self.assertEqual(self.check(self.profile, self.run)['decision'], 'skip')

    def test_invalid_pair_blocks_an_otherwise_winning_batch(self):
        extra = copy.deepcopy(self.positive)
        extra['id'] = 'c'
        extra['artifacts']['assisted']['ref'] = ' '
        profile = snapshot({**dict.fromkeys(DIMENSIONS, 'fixture'),
                            'cases': {'a': ['index'], 'b': [], 'c': ['index']}})
        report = self.check(profile, dict(snapshot=profile, cases=[self.positive, self.negative, extra]))
        self.assertEqual(report['totals']['wins'], 1)
        self.assertEqual(report['reasons'], ['invalid_artifact_pair'])
        self.assertEqual(report['decision'], 'skip')

    def test_duplicates_rejected(self):
        self.run['cases'].append(self.positive)
        with self.assertRaises(ValueError):
            self.check(self.profile, self.run)
