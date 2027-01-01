import copy
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from preflight import DIMENSIONS, compile_profiles, digest, profile_key, screen, snapshot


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
        self.config = {**dict.fromkeys(DIMENSIONS, 'fixture'),
                       'limits': {'input_tokens': 100, 'elapsed_ms': 100},
                       'cases': {'a': ['index'], 'b': []}}
        self.profile = snapshot(self.config)
        self.positive = dict(id='a', expected=['index'], observed=True, selected=['index'],
                             used=True, input_tokens=10, elapsed_ms=8, artifacts={
                                 'plain': dict(ref=self.store(b'original'), accepted=False),
                                 'assisted': dict(ref=self.store(b'revised'), accepted=True)})
        self.negative = dict(id='b', expected=[], observed=True, selected=[], input_tokens=8, elapsed_ms=3)
        self.run = dict(snapshot=copy.deepcopy(self.profile), cases=[self.positive, self.negative])

    def test_package_profiles(self):
        dest = self.files / 'assets'
        compile_profiles(dest, {})
        self.assertEqual(json.loads((dest / 'profiles.json').read_bytes()), {})
        context = json.loads((dest / 'index.method').read_bytes())
        config = dict(self.config, strategy='method-v1')
        profile = snapshot(config)
        self.assertEqual(digest(context['payload'].encode()), profile['methods']['index'])
        self.assertEqual(context['sha256'], profile['methods']['index'])
        self.run['snapshot'] = profile
        self.positive['method_refs'] = [context['sha256']]
        approval = profile_key(self.check(profile, self.run))
        folder = self.files / 'review'
        folder.mkdir()
        (folder / 'artifacts').mkdir()
        for arm in self.positive['artifacts'].values():
            ref = arm['ref']
            (folder / 'artifacts' / ref).write_bytes((self.files / ref).read_bytes())
        (folder / 'config.json').write_text(json.dumps(config))
        (folder / 'run.json').write_text(json.dumps(self.run))
        with self.assertRaises(ValueError):
            compile_profiles(dest, {folder: 'unreviewed'})
        compile_profiles(dest, {folder: approval})
        entries = json.loads((dest / 'profiles.json').read_bytes())
        self.assertEqual(entries, {profile_key(profile): 'method-v1'})
        for name in ('model', 'family', 'tools', 'edition', 'index', 'content', 'matcher', 'embedded'):
            self.assertNotIn(profile_key({**profile, name: 'changed'}), entries)
        self.positive['artifacts']['assisted']['accepted'] = False
        (folder / 'run.json').write_text(json.dumps(self.run))
        with self.assertRaises(ValueError):
            compile_profiles(dest, {folder: profile_key(self.check(profile, self.run))})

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
        profile = snapshot({**self.config,
                            'cases': {'a': ['index'], 'b': [], 'c': ['index']}})
        report = self.check(profile, dict(snapshot=profile, cases=[self.positive, self.negative, extra]))
        self.assertEqual(report['totals']['wins'], 1)
        self.assertEqual(report['reasons'], ['invalid_artifact_pair'])
        self.assertEqual(report['decision'], 'skip')

    def test_duplicates_rejected(self):
        self.run['cases'].append(self.positive)
        with self.assertRaises(ValueError):
            self.check(self.profile, self.run)

    def test_caps_include_controls_and_are_frozen_before_grading(self):
        self.config['limits'].update(input_tokens=18, elapsed_ms=11)
        profile = snapshot(self.config)
        self.run['snapshot'] = copy.deepcopy(profile)
        self.assertEqual(self.check(profile, self.run)['decision'], 'independent_review')
        self.negative.update(input_tokens=9, elapsed_ms=4)
        report = self.check(profile, self.run)
        self.assertEqual(report['reasons'], ['input_tokens_over_budget', 'elapsed_ms_over_budget'])
        self.assertEqual(report['decision'], 'skip')
        self.config['limits'].update(input_tokens=50, elapsed_ms=50)
        changed = self.check(snapshot(self.config), self.run)
        self.assertEqual(changed['changed'], ['limits'])
        self.assertEqual(changed['decision'], 'skip')

    def test_old_reports_keep_counts_but_cannot_claim_budget_compliance(self):
        del self.config['limits']
        profile = snapshot(self.config)
        self.run['snapshot'] = profile
        report = self.check(profile, self.run)
        self.assertEqual(report['totals']['wins'], 1)
        self.assertEqual(report['reasons'], ['unbound_cost_limits'])
        self.assertEqual(report['decision'], 'skip')

    def test_cost_types_and_zero_used_input(self):
        for value in [False, True, None, '12', 0, -1, 1.5]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                snapshot(dict(self.config, limits=dict(input_tokens=value, elapsed_ms=12)))
        for limits in [{}, {'input_tokens': 20}, {'input_tokens': 1, 'elapsed_ms': 1, 'other': 2}]:
            with self.assertRaises(ValueError):
                snapshot(dict(self.config, limits=limits))
        self.positive.update(input_tokens=0)
        self.assertIn('missing_input_cost', self.check(self.profile, self.run)['reasons'])

    def test_method_cli_and_context_binding(self):
        config = dict(self.config, strategy='method-v1')
        profile = snapshot(config)
        path = self.files / 'config.json'
        path.write_text(json.dumps(config))
        command = [sys.executable, str(Path(__file__).resolve().parents[1] / 'preflight.py'),
                   str(path), '--method']
        data = subprocess.check_output(command + ['index'])
        self.assertEqual(set(json.loads(data)), {'when', 'method', 'scope'})
        self.assertEqual(digest(data), profile['methods']['index'])
        self.assertNotEqual(subprocess.run(command + ['index/replay'], capture_output=True).returncode, 0)
        self.run['snapshot'] = profile
        for refs in [None, [], [profile['methods']['experiment']], [digest(data + b' extra')]]:
            self.positive['method_refs'] = refs
            self.assertIn('method_context_changed', self.check(profile, self.run)['reasons'])
        self.positive['method_refs'] = [digest(data)]
        self.assertEqual(self.check(profile, self.run)['decision'], 'independent_review')

    def test_used_empty_control_cannot_hide_verified_loss(self):
        profile = snapshot(dict(self.config, strategy='method-v1'))
        self.run['snapshot'] = profile
        self.positive['method_refs'] = [profile['methods']['index']]
        self.negative.update(used=True, input_tokens=0, artifacts={
            'plain': dict(ref=self.store(b'old'), accepted=True),
            'assisted': dict(ref=self.store(b'new'), accepted=False)})
        for selected in [[], None, ['unknown'], ['index', 'index']]:
            with self.subTest(selected=selected):
                self.negative['selected'] = selected
                report = self.check(profile, self.run)
                self.assertEqual(report['decision'], 'skip')
                self.assertIn('used_without_selection', report['reasons'])
                self.assertIn('missing_input_cost', report['reasons'])
                self.assertIn('method_context_changed', report['reasons'])
                self.assertEqual(report['totals']['negative_errors'], 1)
                self.assertEqual(report['totals']['losses'], 1)
        self.negative.update(selected=[], method_refs=[], input_tokens=5)
        del self.negative['artifacts']
        report = self.check(profile, self.run)
        self.assertIn('used_without_selection', report['reasons'])
        self.assertIn('invalid_artifact_pair', report['reasons'])

    def test_used_flag_is_optional_but_strictly_boolean(self):
        for value in [None, 0, 1, 'true', 'false', [], {}]:
            with self.subTest(value=value):
                self.negative['used'] = value
                report = self.check(self.profile, self.run)
                self.assertEqual(report['decision'], 'skip')
                self.assertIn('invalid_used_flag', report['reasons'])
        self.negative['used'] = False
        self.assertEqual(self.check(self.profile, self.run)['decision'], 'independent_review')
        self.negative.update(observed=False, used=1)
        self.assertIn('invalid_used_flag', self.check(self.profile, self.run)['reasons'])
