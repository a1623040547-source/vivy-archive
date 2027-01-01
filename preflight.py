"""Offline screening of de-identified, paired Archive evaluations. No runtime hook."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from pack import encode, pack

ROOT = Path(__file__).resolve().parent
DIMENSIONS = ('model', 'environment', 'tools', 'strategy', 'budget', 'family', 'benchmark')


COSTS = ('input_tokens', 'elapsed_ms')
METHOD = 'method-v1'


def valid_limits(limits):
    return (isinstance(limits, dict) and set(limits) == set(COSTS)
            and all(type(n) is int and n > 0 for n in limits.values()))


def method_payload(unit):
    """Offline context only. The author's sources and example results are not task evidence."""
    return encode(dict(when=unit['when'], method=unit['method'],
                       scope='Use only if relevant. Support claims with task evidence.'))


def digest(value):
    return hashlib.sha256(value).hexdigest()


def targets(cases, units):
    if not isinstance(cases, dict) or not cases:
        raise ValueError('Missing case manifest')
    for key, labels in cases.items():
        if (not isinstance(key, str) or not key or not isinstance(labels, list)
                or not all(isinstance(x, str) and x in units for x in labels)
                or len(set(labels)) != len(labels)):
            raise ValueError('Invalid case manifest')
    return digest(encode(sorted((k, sorted(v)) for k, v in cases.items())))


def snapshot(config):
    """Capture the actual shipped inputs, including index changes within one edition."""
    if any(not isinstance(config.get(k), str) or not config[k].strip() for k in DIMENSIONS):
        raise ValueError('Missing evaluation identity')
    book = json.loads((ROOT / 'books/cookbook.json').read_bytes())
    with TemporaryDirectory() as tmp:
        pack(book, Path(tmp))
        catalog = (Path(tmp) / 'catalog.json').read_bytes()
    units = sorted(u['id'] for u in book['units'])
    policy = {}
    if 'limits' in config:
        if not valid_limits(config['limits']):
            raise ValueError('Expected positive integer input_tokens and elapsed_ms limits')
        policy['limits'] = dict(config['limits'])
    if config['strategy'] == METHOD:
        policy['methods'] = {unit['id']: digest(method_payload(unit)) for unit in book['units']}
    return {**{k: config[k] for k in DIMENSIONS}, 'schema': 1, **policy,
            'book': book['id'], 'edition': book['version'], 'content': digest(encode(book)),
            'index': digest(catalog), 'units': units, 'targets': targets(config.get('cases'), units),
            'matcher': {f: digest((ROOT / 'src' / f).read_bytes())
                        for f in ('Book.java', 'Terms.java')},
            'embedded': {f: digest((ROOT / 'application/skills/archive/native' / f).read_bytes())
                         for f in ('ArchiveBook.java', 'ArchiveTerms.java', 'ArchiveCatalog.java')}}


def verified_pair(arms, directory):
    """Resolve opaque content references locally, without following caller paths."""
    if directory is None or not isinstance(arms, dict):
        return False
    refs = set()
    for name in ('plain', 'assisted'):
        arm = arms.get(name)
        if not isinstance(arm, dict) or type(arm.get('accepted')) is not bool:
            return False
        ref = arm.get('ref')
        if not isinstance(ref, str) or not re.fullmatch('[0-9a-f]{64}', ref) or ref in refs:
            return False
        path = directory / ref
        try:
            if directory.is_symlink() or path.is_symlink() or not path.is_file():
                return False
            checksum = hashlib.sha256()
            has_content = False
            with path.open('rb') as source:
                for block in iter(lambda: source.read(65536), b''):
                    checksum.update(block)
                    has_content |= bool(block.strip())
            if not has_content or checksum.hexdigest() != ref:
                return False
        except OSError:
            return False
        refs.add(ref)
    return True


def screen(current, run, artifact_dir=None):
    """An eligible result still needs independent evaluation. Unknown is not failure."""
    reasons = []
    recorded = run.get('snapshot') or {}
    changed = [k for k in current if recorded.get(k) != current[k]]
    if changed:
        reasons.append('profile_changed' if recorded else 'unbound_history')
    limits = current.get('limits')
    if recorded and (not valid_limits(limits) or not valid_limits(recorded.get('limits'))):
        reasons.append('unbound_cost_limits')
    seen = {}
    counted_pairs = set()
    units = recorded.get('units', current['units'])
    totals = dict(targets=0, hits=0, extras=0, negatives=0, negative_errors=0,
                  invalid=0, invalid_pairs=0, unobserved=0, complete=0, paired=0, wins=0, off_target_wins=0, losses=0,
                  input_tokens=0, elapsed_ms=0)
    for row in run['cases']:
        key = row['id']
        if not isinstance(key, str) or not key or key in seen:
            raise ValueError('Missing or duplicate case ID')
        seen[key] = row['expected']
        for metric in COSTS:
            value = row[metric]
            if type(value) is not int or value < 0:
                raise ValueError(metric)
            totals[metric] += value
        expected = row['expected']
        gold = set(expected)
        used = row.get('used', False)
        if type(used) is not bool and 'invalid_used_flag' not in reasons:
            reasons.append('invalid_used_flag')
        if row.get('observed') is not True:
            totals['unobserved'] += 1
            continue
        selected = row['selected']
        invalid = (not isinstance(selected, list)
                   or not all(isinstance(x, str) and x in units for x in selected)
                   or len(set(selected)) != len(selected))
        choice = set() if invalid else set(selected)
        totals['invalid'] += invalid
        totals['targets'] += len(gold)
        totals['hits'] += len(choice & gold)
        totals['extras'] += len(choice - gold)
        totals['negatives'] += not gold
        totals['negative_errors'] += not gold and (invalid or bool(choice) or used is True)
        totals['complete'] += bool(gold) and choice == gold
        # A displayed candidate is not evidence that it informed an artifact.
        if used is not True:
            continue
        # Reject unbound use, but still account for costs and verified losses.
        if not choice and 'used_without_selection' not in reasons:
            reasons.append('used_without_selection')
        if row['input_tokens'] == 0 and 'missing_input_cost' not in reasons:
            reasons.append('missing_input_cost')
        if current['strategy'] == METHOD:
            refs = [current['methods'].get(name) for name in selected] if choice else []
            if (None in refs or row.get('method_refs') != refs) and 'method_context_changed' not in reasons:
                reasons.append('method_context_changed')
        arms = row.get('artifacts', {})
        if not verified_pair(arms, artifact_dir):
            totals['invalid_pairs'] += 1
            continue
        pair = frozenset(arms[name]['ref'] for name in ('plain', 'assisted'))
        if pair in counted_pairs:
            totals['invalid_pairs'] += 1
            continue
        counted_pairs.add(pair)
        delta = int(arms['assisted']['accepted']) - int(arms['plain']['accepted'])
        totals['paired'] += 1
        # Only a used, relevant selection can earn credit. Keep every regression.
        if delta > 0:
            totals['wins' if choice & gold else 'off_target_wins'] += 1
        totals['losses'] += delta < 0

    if not seen or targets(seen, units) != current['targets']:
        reasons.append('case_manifest_changed')
    t = totals
    if valid_limits(limits):
        reasons.extend(k + '_over_budget' for k in COSTS if t[k] > limits[k])
    if not t['targets'] or not t['negatives'] or t['unobserved']:
        reasons.append('incomplete_coverage')
    if t['invalid']:
        reasons.append('invalid_selection')
    if t['invalid_pairs']:
        reasons.append('invalid_artifact_pair')
    if 5 * t['hits'] < 4 * (t['hits'] + t['extras']):
        reasons.append('precision_below_80pct')
    if 2 * t['hits'] < t['targets']:
        reasons.append('recall_below_50pct')
    if 10 * t['negative_errors'] > t['negatives']:
        reasons.append('negative_errors_above_10pct')
    if t['wins'] <= t['losses']:
        reasons.append('no_paired_gain')
    return dict(target=current, evidence=digest(encode(run)), changed=changed, totals=t,
                reasons=reasons, decision='skip' if reasons else 'independent_review')


def profile_key(profile):
    """Opaque selector, sensitive to every frozen dimension and shipped input."""
    return digest(json.dumps(profile, sort_keys=True, separators=(',', ':')).encode())


def compile_profiles(dest, reviews):
    """Only source-reviewed, artifact-backed runs may advertise a manual method."""
    book = json.loads((ROOT / 'books/cookbook.json').read_bytes())
    profiles = {}
    for folder, approved in reviews.items():
        config = json.loads((folder / 'config.json').read_bytes())
        profile = snapshot(config)
        run = json.loads((folder / 'run.json').read_bytes())
        report = screen(profile, run, folder / 'artifacts')
        if (profile['strategy'] != METHOD or report['decision'] != 'independent_review'
                or profile_key(report) != approved):
            raise ValueError('Unapproved or stale evaluation')
        profiles[profile_key(profile)] = METHOD
    pack(book, dest)
    for unit in book['units']:
        payload = method_payload(unit)
        (dest / (unit['id'] + '.method')).write_bytes(encode({
            'status': 'found', 'strategy': METHOD, 'payload': payload.decode(),
            'sha256': digest(payload)}))
    (dest / 'profiles.json').write_bytes(encode(profiles))


# Pin independently approved report digests here. Evidence stays outside APK assets.
APPROVED = {}


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--assets':
        compile_profiles(Path(sys.argv[2]), APPROVED)
        sys.exit(0)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('config', type=Path)
    cli.add_argument('run', type=Path, nargs='?')
    cli.add_argument('--selector', action='store_true', help='print the exact package query')
    cli.add_argument('--method', metavar='ID', help='emit only the method-v1 context for one unit')
    args = cli.parse_args()
    profile = snapshot(json.loads(args.config.read_bytes()))
    if args.selector:
        if args.run or args.method:
            cli.error('Use --selector with only the frozen configuration')
        print('@profile/' + profile_key(profile))
        sys.exit(0)
    if args.method is not None:
        if args.run or args.method not in profile.get('methods', {}):
            cli.error('Use --method with strategy method-v1, a known unit ID and no run file')
        units = json.loads((ROOT / 'books/cookbook.json').read_bytes())['units']
        payload = method_payload(next(u for u in units if u['id'] == args.method))
        if digest(payload) != profile['methods'][args.method]:
            cli.error('Book changed while preparing context')
        sys.stdout.buffer.write(payload)
        sys.exit(0)
    output = profile
    if args.run:
        output = screen(profile, json.loads(args.run.read_bytes()), args.run.parent / 'artifacts')
    print(json.dumps(output, indent=2))
