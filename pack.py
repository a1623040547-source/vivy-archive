"""Compile the authoring file into a small lookup index and lazy reading units."""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()


def validate_review(book):
    """Check the author-reviewed bindings and the independently replayed reference run."""
    review = json.loads(Path(__file__).with_name('books').joinpath('cookbook.review.json').read_text())
    sources = review['sources']
    chapters = {u['id']: u for u in book['units']}
    for key in {key for item in sources.values() for key in item['units']}:
        expected = sorted((url, item['title']) for url, item in sources.items() if key in item['units'])
        actual = sorted((e['url'], e['title']) for e in chapters.get(key, {}).get('evidence', []))
        if actual != expected:
            raise ValueError(key + '.source review required')

    unit = chapters['experiment']
    replay = unit.get('reproduction', {})
    ref = review['experiment']
    # Bind the exact inputs and measurement procedure to the reviewed outputs.
    canonical = json.dumps(replay, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    if hashlib.sha256(canonical.encode()).hexdigest() != ref['replaySha256']:
        raise ValueError('experiment.reproduction requires a new reference run')
    rows, work = ref['rows'], ref['work']
    count, cost = ref['control'], ref['controlWork']
    version = ref['sqlite']
    tie = 'from {} to {}'.format(*ref['unstableLast'])
    cases = [(case.get('expected'), case.get('callbacks')) for case in replay.get('cases', [])]
    if (cases != [(rows, work), ([count], [cost, cost])]
            or 'SQLite ' + version + '.' not in replay.get('environment', '')
            or tie + ' ' not in replay.get('negative', '')):
        raise ValueError('experiment.reproduction differs from reviewed run')
    display = ', '.join(map(str, rows[:-1])) + ' and ' + str(rows[-1])
    claims = [f'On SQLite {version}, A returned {display} both times.',
              f'Progress callbacks fell from {work[0]:,} to {work[1]:,}.',
              f'returned {count} and registered {cost:,} callbacks in each run.',
              f'With this fixture on SQLite {version}, the fifth result changed {tie} after indexing.']
    if any(unit['body'].count(claim) != 1 for claim in claims):
        raise ValueError('experiment.body differs from reviewed run')


def pack(book, dest):
    def require(test, key):
        if not test:
            raise ValueError(key)

    require(book['id'] == 'cookbook' and book['title'] and book['summary'], 'book')
    require(re.fullmatch(r'\d+\.\d+\.\d+', book['version']), 'edition')
    ids = [u['id'] for u in book['units']]
    require(ids and len(ids) == len(set(ids)), 'duplicate ID')
    index = {k: book[k] for k in ('id', 'version', 'title', 'summary')}
    def label(value):
        require(isinstance(value, str), 'term')
        normalized = re.sub(r'[\W_]+', ' ', value.lower()).strip()
        require(normalized, 'term')
        return normalized

    index.update(titles={}, terms={}, incoming={key: [] for key in ids}, concepts={}, matches=[])
    # Keep lexical boundaries out of the runtime's language-independent matcher.
    index['compounds'] = sorted({label(s) for s in book.get('compounds', [])}, key=lambda s: (-len(s), s))
    for name, aliases in book.get('concepts', {}).items():
        require(name and isinstance(aliases, list) and aliases, 'concept')
        index['concepts'][name] = sorted(set(map(label, aliases)))
    files = {}
    index['fields'] = {}
    index['replays'] = {}
    for u in book['units']:
        key = u['id']
        require(re.fullmatch('[a-z][a-z0-9_-]{0,47}', key), key)
        for name in ('title', 'body', 'when', 'avoid', 'method', 'verify'):
            require(isinstance(u[name], str) and u[name].strip(), key + '.' + name)
        for name in ('terms', 'diagram', 'related'):
            require(isinstance(u[name], list) and all(isinstance(s, str) and s.strip()
                                                     for s in u[name]), key + '.' + name)
        require(2 <= len(u['diagram']) <= 4 and u['terms'], key)
        require(u['evidence'] and isinstance(u['evidence'], list), key)
        for source in u['evidence']:
            url = urlsplit(source['url'])
            require(source['title'] and url.scheme == 'https' and url.hostname, key + '.source')
        for target in u['related']:
            require(target in ids and target != key, key + '.related')
            index['incoming'][target].append(key)
        index['titles'][key] = u['title']
        # Compact word sets for finding a quoted field, never a body or a private note.
        index['fields'][key] = [
            ' '.join(sorted(set(label(u[name]).split())))
            for name in ('title', 'when', 'method', 'avoid', 'verify')
        ]
        for term in u['terms']:
            postings = index['terms'].setdefault(label(term), [])
            if key not in postings:
                postings.append(key)
        for group in u.get('matches', []):
            require(isinstance(group, list) and len(group) >= 2
                    and all(isinstance(c, str) and c in index['concepts'] for c in group)
                    and len(set(group)) == len(group), key + '.matches')
            index['matches'].append([key, *group])
        card = {k: u[k] for k in ('id', 'title', 'when', 'avoid', 'method', 'verify', 'related')}
        card.update(book=book['id'], version=book['version'], evidence=u['evidence'])
        if 'reproduction' in u:
            data = u['reproduction']
            require(isinstance(data, dict) and isinstance(data.get('cases'), list)
                    and data['cases'] and all(isinstance(case, dict) and case for case in data['cases'])
                    and all(isinstance(data.get(k), str) and data[k].strip()
                            for k in ('environment', 'measure', 'negative')), key + '.reproduction')
            replay = dict(book=book['id'], version=book['version'], id=key, reproduction=data)
            require(len(encode(replay)) < 3600, key + '.replay')
            files[key + '.replay'] = encode(replay)
            card['replay'] = key + '/replay'
            index['replays'][key] = card['replay']
        require(len(encode(card)) < 3600, key + '.budget')
        files[key + '.card'] = encode(card)
        files[key + '.page'] = encode(u)
    validate_review(book)
    files['catalog.json'] = encode(index)
    dest.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (dest / name).write_bytes(data)


if __name__ == '__main__':
    pack(json.loads(Path('books/cookbook.json').read_text()), Path('build/assets'))
