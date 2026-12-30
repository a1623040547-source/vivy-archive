import copy
import unittest

from preflight import DIMENSIONS, screen, snapshot


class ScreeningTests(unittest.TestCase):
    def setUp(self):
        self.profile = snapshot({**dict.fromkeys(DIMENSIONS, 'fixture'),
                                 'cases': {'a': ['index'], 'b': []}})
        self.positive = dict(id='a', expected=['index'], observed=True, selected=['index'],
                             used=True, input_tokens=10, elapsed_ms=8, artifacts={
                                 'plain': dict(ref='p', accepted=False),
                                 'assisted': dict(ref='a', accepted=True)})
        self.negative = dict(id='b', expected=[], observed=True, selected=[], input_tokens=8, elapsed_ms=3)
        self.run = dict(snapshot=copy.deepcopy(self.profile), cases=[self.positive, self.negative])

    def test_snapshot_changes(self):
        self.assertEqual(screen(self.profile, self.run)['decision'], 'independent_review')
        for name in self.profile:
            with self.subTest(name=name):
                report = screen({**self.profile, name: 'changed'}, self.run)
                self.assertEqual(report['decision'], 'skip')
                self.assertEqual(report['changed'], [name])

    def test_not_exposed_or_not_used(self):
        self.positive.update(observed=False, selected=None)
        report = screen(self.profile, self.run)
        self.assertEqual(report['totals']['targets'], 0)
        self.assertEqual(report['totals']['invalid'], 0)
        self.assertIn('incomplete_coverage', report['reasons'])
        self.positive.update(observed=True, selected=['index'], used=False)
        report = screen(self.profile, self.run)
        self.assertEqual(report['totals']['hits'], 1)
        self.assertEqual(report['totals']['paired'], 0)
        self.assertEqual(report['decision'], 'skip')

    def test_invalid_is_not_abstention(self):
        self.negative['selected'] = None
        report = screen(self.profile, self.run)
        self.assertEqual(report['totals']['negative_errors'], 1)
        self.assertIn('invalid_selection', report['reasons'])

    def test_no_gain_and_unbound_evidence(self):
        self.positive['artifacts']['assisted']['accepted'] = False
        del self.run['snapshot']
        self.assertEqual(screen(self.profile, self.run)['reasons'],
                         ['unbound_history', 'no_paired_gain'])

    def test_dropped_case_or_changed_answer(self):
        self.negative['expected'] = ['experiment']
        self.assertIn('case_manifest_changed', screen(self.profile, self.run)['reasons'])
        self.run['cases'].pop()
        self.assertIn('case_manifest_changed', screen(self.profile, self.run)['reasons'])

    def test_duplicates_rejected(self):
        self.run['cases'].append(self.positive)
        with self.assertRaises(ValueError):
            screen(self.profile, self.run)
