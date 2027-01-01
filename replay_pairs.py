"""Replay frozen decisions against current bundled data without loading model weights."""
import json
import sys
from pathlib import Path

from pair_eval import CASES, embedded
from preflight import digest, encode, screen, snapshot


def check(out):
    read = lambda name: json.loads((out / (name+'.json')).read_bytes())
    config, run = read('config'), read('run')
    cases = json.loads(CASES.read_bytes())
    key = digest(CASES.read_bytes()+Path('pair_eval.py').read_bytes())
    if (config['benchmark'] != digest(encode([key,run['inputs']])) or
            run['inputs']['rank'] != digest(Path('tests/Rank.java').read_bytes()) or
            run['inputs']['postings'] != digest(Path('tests/test_index.py').read_bytes())):
        raise ValueError('Benchmark changed')
    profile = snapshot(config)
    if profile != run['snapshot'] or len(cases) != len(run['cases']):
        raise ValueError('Profile or coverage changed')
    data, ranks = embedded([q for _,q,_,_ in cases])
    if digest(encode(data['catalog.json'])) != profile['index']:
        raise ValueError('Index changed')
    for (key, _, gold, expected), row, rank in zip(cases,run['cases'],ranks):
        if (row['id'],row['expected'],row['ranked'],row['selected']) != (key,gold,rank,rank[:1]):
            raise ValueError('Selection changed: '+key)
        arms = row['artifacts']
        if set(arms) != ({'plain','assisted'} if rank else {'plain'}) or row['used'] is not bool(rank):
            raise ValueError('Missing observation: '+key)
        for result in arms.values():
            ref = result['ref']
            if len(ref)!=64 or not all(c in '0123456789abcdef' for c in ref):
                raise ValueError('Invalid reference')
            path = out / 'artifacts' / ref
            if path.is_symlink() or digest(path.read_bytes()) != ref:
                raise ValueError('Output changed: '+key)
            try:
                value = json.loads(path.read_bytes())
                accepted = value == expected and all(type(value[k]) is type(v) for k,v in expected.items())
            except ValueError:
                accepted = False
            if result['accepted'] is not accepted:
                raise ValueError('Grade changed: '+key)
    summary = read('summary')
    for name in ('plain','assisted'):
        outputs = [r['artifacts'].get(name,r['artifacts']['plain']) for r in run['cases']]
        for field in ('accepted','input_tokens','output_reencoded','elapsed_ms'):
            if sum(o[field] for o in outputs) != summary[name][field]:
                raise ValueError('Summary changed: '+field)
    report = screen(profile,run,out/'artifacts')
    if report != read('screen'):
        raise ValueError('Decision changed')
    costs = [arm for row in run['cases'] for arm in row['artifacts'].values()]
    return dict(decision=report['decision'],calls=len(costs),
                recorded_input=sum(x['input_tokens'] for x in costs),
                recorded_generation_ms=sum(x['elapsed_ms'] for x in costs))


if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1]))))
