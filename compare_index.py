"""Offline, one inference per distinct prompt. Run from this checkout."""
import argparse
import json
import runpy
from pathlib import Path
from time import monotonic_ns

from offline_index import Index, SyntheticReview
from pair_eval import embedded
from preflight import digest, encode


def run(held, sha, out, host, weights):
    raw = held.read_bytes()
    if digest(raw)!=sha:
        raise ValueError('Unfrozen holdout')
    cases = json.loads(raw)
    book = json.loads(Path('books/cookbook.json').read_bytes())
    units = {u['id']:u for u in book['units']}
    lab = json.loads(Path('tests/lab.json').read_bytes())
    units.update(lab)
    examples = json.loads(Path('tests/author_examples.json').read_bytes())
    index = Index(units, units, examples)
    lab_only = Index(lab,lab,{})
    data, ranks = embedded([q for _,q,_,_ in cases])
    paths = ['offline_index.py','compare_index.py','tests/author_examples.json','tests/lab.json',
             'books/cookbook.v1.gz','application/skills/archive/native/ArchiveTerms.java']
    manifest = {p:digest(Path(p).read_bytes()) for p in paths}
    manifest.update(held=sha, index=index.version)
    out.mkdir(exist_ok=False)
    (out/'frozen.json').write_bytes(encode(manifest))
    mlx = runpy.run_path(str(host/'bench/local-mlx.py'))
    model, tok = mlx['load'](str(weights.resolve(strict=True)))
    queue = SyntheticReview(index, [c[0] for c in cases])
    queue.enabled = True
    records = []
    for i,(key,q,gold,answer) in enumerate(cases):
        if not set(gold)<=units.keys():
            raise ValueError('Unknown gold ID')
        types = {int:'integer',str:'string',float:'number',bool:'boolean',list:'array',dict:'object'}
        schema = ', '.join(k+': '+types[type(v)] for k,v in answer.items())
        user = dict(role='user',content=q+' Return only valid JSON without code fences. Object fields: '+schema+'.')
        start = monotonic_ns()
        selected = index.select(q)
        row = dict(id=key,gold=gold,lookup_ns=monotonic_ns()-start,arms={})
        # Both arms can reach the synthetic second book. Keep first-book lookup unchanged.
        old = ranks[i][:1]+lab_only.select(q)[:1]
        arms = [('plain',[],''),('simple',old,'\n'.join(data[k+'.method']['payload'] if k not in lab
                else lab[k]['method'] for k in old)),('candidate',selected,index.context(selected))]
        cache = {}
        for name,ids,guidance in arms[i%3:]+arms[:i%3]:
            messages = ([dict(role='system',content=guidance)] if guidance else [])+[user]
            prompt = tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False)
            ref = digest(prompt.encode())
            if ref not in cache:
                tokens = tok.encode(prompt,add_special_tokens=False)
                t = monotonic_ns()
                raw = mlx['generate'](model,tok,prompt=tokens,max_tokens=96,sampler=mlx['make_sampler'](temp=0))
                elapsed = (monotonic_ns()-t)//1000000
                result = digest(raw.encode())
                (out/result).write_bytes(raw.encode())
                try:
                    obj = json.loads(raw)
                    ok = obj==answer and all(type(obj[k]) is type(v) for k,v in answer.items())
                except ValueError:
                    ok = False
                cache[ref] = dict(prompt=ref,result=result,tokens=len(tokens),ms=elapsed,ok=ok,generated_for=name)
            row['arms'][name] = dict(cache[ref],ids=ids)
        arm = row['arms']['candidate']
        queue.record(key,selected,selected,arm['result'],arm['tokens'])
        records.append(row)
        (out/'rows.json').write_bytes(encode(records))
    (out/'synthetic.json').write_bytes(encode(queue.events))
    queue.revoke()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('held','sha','out','host','weights'):
        p.add_argument(name,type=str if name=='sha' else Path)
    run(**vars(p.parse_args()))
