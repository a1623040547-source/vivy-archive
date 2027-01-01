"""Offline sparse retrieval experiment. No host access or automatic activation."""
from collections import Counter
import math
import re

from preflight import digest, encode


def words(text):
    # English evaluation only. Preserve short measurement units next to numbers.
    text = re.sub(r'(\d)([A-Za-z])', r'\1 \2', text)
    return {w.rstrip('s') if len(w)>4 else w for w in re.findall('[a-z]+', text.lower())
            if w not in 'a an the it we to as on at is by before after no and or do with how our this then from in can of are be for which when who any two one all each if what has should same'.split()}


class Index:
    def __init__(self, units, enabled, examples):
        self.docs = {}
        self.methods = {}
        for key, u in units.items():
            if key not in enabled:
                continue
            self.methods[key] = u['method']
            text = [u['title'], u.get('when',''), u['method'], *u['terms'], *examples.get(key,[])]
            self.docs[key] = words(' '.join(text))
        count = Counter(w for doc in self.docs.values() for w in doc)
        self.idf = {w: math.log((1+len(self.docs))/n) for w,n in count.items()}
        self.version = digest(encode([1, self.methods, {k: sorted(v) for k,v in self.docs.items()}]))

    def select(self, text):
        if text in self.docs:
            return [text]
        q = words(text)
        scores = []
        for key, doc in self.docs.items():
            common = doc & q
            if len(common)<2:
                continue
            score = sum(self.idf[w] for w in sorted(common))/math.sqrt(len(doc))
            if score >= .47:
                scores.append((score,key))
        scores.sort(key=lambda t: (-t[0],t[1]))
        return [k for score,k in scores[:2] if score >= .8*scores[0][0]]

    def context(self, keys):
        return '\n'.join(self.methods[k] for k in keys)


class SyntheticReview:
    """Bounded local queue for consented synthetic trials. Keep no prompt or personal data."""
    def __init__(self, index, cases):
        self.index = index
        self.allowed = frozenset(cases)
        self.events = {}
        self.enabled = False

    def revoke(self):
        self.enabled = False
        self.events.clear()

    def record(self, case, ranked, used, result, cost):
        if not self.enabled:
            return
        if (case not in self.allowed or any(k not in self.index.docs for k in ranked)
                or not set(used).issubset(ranked) or not re.fullmatch('[0-9a-f]{64}',result)
                or type(cost) is not int or cost<0):
            raise ValueError('Invalid trial')
        event = dict(case=case, version=self.index.version, ranked=list(ranked),
                     used=list(used), result=result, tokens=cost)
        if self.events.setdefault(case,event)!=event:
            raise ValueError('Conflicting observation')

    def propose(self, reviewed):
        # Human relevance labels are independent of artifact pass/fail.
        if not self.enabled:
            return {}
        result = {}
        for case, key, relevant, example in reviewed:
            if case not in self.events or key not in self.index.docs:
                raise ValueError('Unknown review')
            if relevant is True and example:
                result.setdefault(key,[]).append(example)
        return result
