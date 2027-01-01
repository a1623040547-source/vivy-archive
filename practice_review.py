"""Offline join of opt-in reader labels and frozen trial receipts. Never import notes."""
from dataclasses import dataclass
from typing import Callable
import re


@dataclass(frozen=True)
class Scope:
    account: str
    project: str
    purpose: str
    context: str
    recipient: str = 'archive'


@dataclass(frozen=True)
class Batch:
    scope: Scope
    revision: str
    labels: tuple


@dataclass(frozen=True)
class Grant:
    scope: Scope
    revision: str
    expires: int


def permitted(scope, grant, current, now):
    return (scope.recipient=='archive' and all((scope.account, scope.project, scope.purpose,
            scope.context, grant.revision)) and scope==grant.scope and now<grant.expires and
            current(scope)==grant)


def candidates(scope: Scope, grant: Grant, current: Callable, now: int,
               enabled, batch: Batch, trials):
    """Resolve an external grant at use and before return. Do not retain a profile value."""
    if batch.scope != scope or batch.revision != grant.revision or not permitted(scope, grant, current, now):
        return []
    latest={}
    for rating in batch.labels:
        if set(rating)!={'reference','label','time','source','state'}:
            continue
        ref=rating['reference']
        if (rating['source']!='reader' or rating['state']!='candidate' or
                rating['label'] not in ('helpful','irrelevant') or ref not in enabled or
                type(rating['time']) is not int or not 0<rating['time']<=now):
            continue
        if ref not in latest or latest[ref]['time']<rating['time']:
            latest[ref]=rating
    result=[]
    for trial in trials:
        ref=trial['reference']
        if (trial['scope']!=scope or trial['revision']!=grant.revision or ref not in latest
                or trial['used'] is not True or trial['time']>latest[ref]['time']
                or not re.fullmatch('[a-f0-9]{64}',trial['artifact'])):
            continue
        result.append(dict(reference=ref,source='reader',label=latest[ref]['label'],
                           artifact=trial['artifact'],time=latest[ref]['time'],
                           outcome=trial['accepted'] if type(trial['accepted']) is bool else None,
                           attribution='unconfirmed'))
    return result if permitted(scope,grant,current,now) else []
