"""Run from the repository root: python pair_eval.py VIVY_ROOT LOCAL_WEIGHTS OUT_DIR."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic_ns

from preflight import METHOD, digest, encode, screen, snapshot

NATIVE = Path('application/skills/archive/native')
CASES = Path('tests/decisions.json')


def embedded(tasks):
    seed = (NATIVE / 'ArchiveSeed.java').read_text().split('"')[1]
    archive = base64.b64decode(seed, validate=True)
    if archive != Path('books/cookbook.v1.gz').read_bytes():
        raise ValueError('Embedded edition differs from release data')
    data = json.loads(gzip.decompress(archive))
    with TemporaryDirectory() as folder:
        harness = Path(folder) / 'Rank.java'
        harness.write_text(Path('tests/Rank.java').read_text()
                           .replace('dev.vivy.archive', 'app.vivy.android').replace('Terms', 'ArchiveTerms'))
        subprocess.run(['javac', '-d', folder, NATIVE / 'ArchiveTerms.java', harness], check=True)
        rank = runpy.run_path('tests/test_index.py')['rank']
        matches = rank(data['catalog.json'], tasks, folder, entry='app.vivy.android.Rank')
    if len(matches) != len(tasks):
        raise ValueError('Incomplete rank receipt')
    return data, [ids.split() for ids in matches]


def evaluate(host, weights, out):
    cases = json.loads(CASES.read_bytes())
    data, matches = embedded([q for _, q, _, _ in cases])
    mlx = runpy.run_path(str(host / 'bench/local-mlx.py'))
    model, tokenizer = mlx['load'](str(weights.resolve(strict=True)))
    import importlib.metadata
    identity = hashlib.sha256()
    for path in sorted([*weights.glob('*.safetensors'), *weights.glob('*.json')]):
        identity.update(path.name.encode())
        with path.open('rb') as file:
            for block in iter(lambda: file.read(1 << 20), b''):
                identity.update(block)
    config = dict(model=identity.hexdigest(), environment='mlx-lm/'+importlib.metadata.version('mlx-lm'),
                  tools='none', strategy=METHOD, family='decision-records', budget='greedy-96',
                  benchmark=digest(CASES.read_bytes()+Path(__file__).read_bytes()),
                  cases={k: gold for k, _, gold, _ in cases},
                  limits=dict(input_tokens=2000, elapsed_ms=60000))
    profile_inputs = dict(host_adapter=digest((host/'bench/local-mlx.py').read_bytes()),
                          rank=digest(Path('tests/Rank.java').read_bytes()),
                          postings=digest(Path('tests/test_index.py').read_bytes()))
    config['benchmark'] = digest(encode([config['benchmark'],profile_inputs]))
    profile = snapshot(config)
    if digest(encode(data['catalog.json'])) != profile['index']:
        raise ValueError('Catalog differs from snapshot')
    artifacts = out / 'artifacts'
    artifacts.mkdir(parents=True, exist_ok=False)
    rows = []
    for index, ((key, query, gold, answer), ranked) in enumerate(zip(cases, matches)):
        selected = ranked[:1]
        payload = [data[i+'.method']['payload'] for i in selected]
        refs = [digest(p.encode()) for p in payload]
        if refs != [profile['methods'][i] for i in selected]:
            raise ValueError('Unexpected method')
        arms = {}
        order = ['plain','assisted'] if selected else ['plain']
        for name in (order[::-1] if index % 2 else order):
            messages = []
            if name == 'assisted':
                messages.append(dict(role='system', content=payload[0]))
            fields = {str:'string', int:'integer', list:'array'}
            schema = ', '.join(k+': '+fields[type(v)] for k,v in answer.items())
            instruction = ' Return only valid JSON without code fences. Object fields: '+schema+'.'
            messages.append(dict(role='user', content=query+instruction))
            prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                                   enable_thinking=False)
            tokens = tokenizer.encode(prompt, add_special_tokens=False)
            start = monotonic_ns()
            raw = mlx['generate'](model, tokenizer, prompt=tokens, max_tokens=96,
                                  sampler=mlx['make_sampler'](temp=0))
            ms = (monotonic_ns()-start)//1000000
            ref = digest(raw.encode())
            (artifacts / ref).write_text(raw)
            try:
                result = json.loads(raw)
                accepted = result == answer and all(type(result[k]) is type(v) for k,v in answer.items())
            except ValueError:
                accepted = False
            arms[name] = dict(ref=ref, prompt_sha256=digest(prompt.encode()), accepted=accepted, input_tokens=len(tokens), elapsed_ms=ms,
                              output_reencoded=len(tokenizer.encode(raw, add_special_tokens=False)))
        cost = arms.get('assisted', {})
        rows.append(dict(id=key, expected=gold, ranked=ranked, selected=selected, observed=True,
                         used=bool(selected), artifacts=arms, method_refs=refs,
                         input_tokens=cost.get('input_tokens',0), elapsed_ms=cost.get('elapsed_ms',0)))
        print(key, ranked, [(a, v['accepted'], v['input_tokens']) for a,v in arms.items()], flush=True)
    run = dict(snapshot=profile, cases=rows, inputs=profile_inputs)
    summary = {}
    for policy in ['plain','assisted']:
        outputs = [row['artifacts'].get(policy,row['artifacts']['plain']) for row in rows]
        summary[policy] = {field: sum(o[field] for o in outputs)
                           for field in ['accepted','input_tokens','output_reencoded','elapsed_ms']}
    summary['calls'] = sum(len(r['artifacts']) for r in rows)
    summary['reused_plain'] = [r['id'] for r in rows if not r['used']]
    summary['identical'] = [r['id'] for r in rows if r['used'] and
                            r['artifacts']['plain']['ref']==r['artifacts']['assisted']['ref']]
    (out/'summary.json').write_bytes(encode(summary))
    for key, obj in [('config',config),('run',run),('screen',screen(profile,run,artifacts))]:
        (out / (key+'.json')).write_bytes(encode(obj))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('host','weights','out'):
        parser.add_argument(field, type=Path)
    evaluate(**vars(parser.parse_args()))
