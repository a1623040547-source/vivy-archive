"""Check synthetic comparison receipts, without contacting any model."""
import json
import math
import sys
from pathlib import Path
from offline_index import Index
from preflight import digest


def verify_selection(version, cases, rows):
    book = json.loads(Path('books/cookbook.json').read_bytes())
    units = {u['id']: u for u in book['units']}
    units.update(json.loads(Path('tests/lab.json').read_bytes()))
    examples = json.loads(Path('tests/author_examples.json').read_bytes())
    index = Index(units, units, examples)
    if index.version != version:
        raise ValueError('Index version mismatch')
    for (key, query, _, _), row in zip(cases, rows):
        if row['arms']['candidate']['ids'] != index.select(query):
            raise ValueError('Selection mismatch: '+key)


def check(held, folder):
    def load(name):
        return json.loads((folder/name).read_bytes())
    manifest = load('frozen.json')
    for name in ('offline_index.py','compare_index.py','tests/lab.json','tests/author_examples.json',
                 'books/cookbook.v1.gz','application/skills/archive/native/ArchiveTerms.java'):
        if digest(Path(name).read_bytes()) != manifest[name]:
            raise ValueError('Changed experiment: '+name)
    if digest(held.read_bytes()) != manifest['held']:
        raise ValueError('Changed holdout')
    rows = load('rows.json')
    cases = json.loads(held.read_bytes())
    logs = load('synthetic.json')
    if not rows or len(rows)!=len(cases) or len(logs)!=len(rows):
        raise ValueError('Incomplete coverage')
    verify_selection(manifest['index'], cases, rows)
    totals = {}
    calls = tokens = elapsed = fields = 0
    for row,(key,_,gold,answer) in zip(rows,cases):
        if row['id']!=key or row['gold']!=gold or set(row['arms'])!={'plain','simple','candidate'}:
            raise ValueError('Case mismatch')
        fields+=len(answer)
        chosen = row['arms']['candidate']
        if logs[key]!=dict(case=key,version=manifest['index'],ranked=chosen['ids'],used=chosen['ids'],
                           result=chosen['result'],tokens=chosen['tokens']):
            raise ValueError('Observation mismatch')
        seen = set()
        for name,arm in row['arms'].items():
            ref = arm['result']
            if len(ref)!=64 or any(c not in '0123456789abcdef' for c in ref):
                raise ValueError('Invalid reference')
            path = folder/ref
            if path.is_symlink() or digest(path.read_bytes())!=ref:
                raise ValueError('Changed output')
            try:
                obj=json.loads(path.read_bytes())
                passed=obj==answer and all(type(obj[k]) is type(v) for k,v in answer.items())
            except ValueError:
                obj=None
                passed=False
            if passed is not arm['ok']:
                raise ValueError('Grade mismatch')
            src=row['arms'][arm['generated_for']]
            for f in ('prompt','result','tokens','ms','generated_for'):
                if src[f]!=arm[f]:
                    raise ValueError('Bad reuse')
            if name==arm['generated_for']:
                if arm['prompt'] in seen:
                    raise ValueError('Repeated generation')
                seen.add(arm['prompt'])
                calls+=1
                tokens+=arm['tokens']
                elapsed+=arm['ms']
            ids=set(arm['ids'])
            t=totals.setdefault(name,dict(correct=0,fields=0,hits=0,extra=0,complete=0,rejected=0,tokens=0,ms=0))
            t['correct']+=passed
            if isinstance(obj,dict):
                t['fields']+=sum(type(obj.get(k)) is type(v) and obj[k]==v for k,v in answer.items())
            t['hits']+=len(ids.intersection(gold))
            t['extra']+=len(ids.difference(gold))
            t['complete']+=bool(gold) and ids==set(gold)
            t['rejected']+=not gold and not ids
            t['tokens']+=arm['tokens']
            t['ms']+=arm['ms']
    return dict(arms=totals,fields=fields,calls=calls,input_tokens=tokens,generation_ms=elapsed,
                targets=sum(len(r['gold']) for r in rows),
                lookup_p95_us=sorted(r['lookup_ns'] for r in rows)[math.ceil(.95*len(rows))-1]/1000)


if __name__=='__main__':
    print(json.dumps(check(Path(sys.argv[1]),Path(sys.argv[2]))))
