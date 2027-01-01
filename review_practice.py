"""Offline evaluation of one explicitly paired synthetic exposure. No user data collection."""
import gzip
import json
from pathlib import Path

from practice_review import candidates, permitted
from review_index import check


def evaluate(held, folder, case, index, batch, grant, current, clock, exposure):
    scope=batch.scope
    if scope.context!=case or batch.revision!=grant.revision or not permitted(scope,grant,current,clock()):
        return []
    if type(exposure)!=int or exposure<=0:
        raise ValueError("Missing exposure time")
    # Grade output bytes independently before considering reader labels.
    check(held,folder)
    manifest=json.loads((folder/'frozen.json').read_bytes())
    if manifest['index']!=index:
        return []
    catalog=json.loads(gzip.decompress(Path('books/cookbook.v1.gz').read_bytes()))['catalog.json']
    rows=json.loads((folder/'rows.json').read_bytes())
    matching=[r for r in rows if r['id']==case]
    if len(matching)!=1:
        return []
    row=matching[0]
    plain,arm=row['arms']['plain'],row['arms']['candidate']
    trials=[]
    for unit in arm['ids']:
        if unit not in catalog['titles']:
            continue
        ref='@book/{}/{}/{}'.format(catalog['id'],catalog['version'],unit)
        trials.append(dict(scope=scope,revision=grant.revision,reference=ref,time=exposure,
                           used=True,artifact=arm['result'],accepted=arm['ok']))
    labels=candidates(scope,grant,current,clock(),{t['reference'] for t in trials},batch,trials)
    for label in labels:
        unit=label['reference'].split('/')[-1]
        label.update(case=case,index=index,rank=arm['ids'].index(unit)+1,
                     relevant=unit in row['gold'],baseline=plain['ok'],
                     delta_tokens=arm['tokens']-plain['tokens'],delta_ms=arm['ms']-plain['ms'],
                     delta_pass=int(arm['ok'])-int(plain['ok']))
    return labels if permitted(scope,grant,current,clock()) else []
