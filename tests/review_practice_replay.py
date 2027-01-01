"""Run from the repository root against the frozen, synthetic comparison."""
import json
import sys
from pathlib import Path
from dataclasses import replace

from practice_review import Scope, Grant, Batch
from review_practice import evaluate


def main(folder,labels):
    rows=json.loads(next(x[7:] for x in labels.read_text().splitlines() if x.startswith('review=')))
    scope=Scope('synthetic','lab','paired review','h01')
    grant=Grant(scope,'g1',50)
    batch=Batch(scope,grant.revision,tuple(rows))
    grants={scope:grant}
    index=json.loads((folder/'compare/frozen.json').read_bytes())['index']
    def check(case='h01',version=index,ratings=batch,clock=lambda:20):
        return evaluate(folder/'hold.json',folder/'compare',case,version,ratings,
                        grant,grants.get,clock,5)
    result=check()
    assert len(result)==1
    row=result[0]
    assert row['label']=='irrelevant' and not row['relevant'] and row['outcome']
    assert row['baseline'] and row['delta_pass']==0 and row['attribution']=='unconfirmed'
    assert not check(version='old') and not check(case='h03') and not check(case='h05')
    assert not check(ratings=replace(batch,revision='g0'))
    assert not check(ratings=replace(batch,scope=replace(scope,project='other')))
    assert not check(clock=iter([10,20,50]).__next__)
    grants.clear()
    assert not check()
    print(json.dumps(result))


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
