"""Compile the authoring file into a small lookup index and lazy reading units."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()


def pack(book, dest):
    def require(test, key):
        if not test:
            raise ValueError(key)

    require(book['id'] == 'cookbook' and book['title'] and book['summary'], 'book')
    require(re.fullmatch(r'\d+\.\d+\.\d+', book['version']), 'edition')
    ids = [u['id'] for u in book['units']]
    require(ids and len(ids) == len(set(ids)), 'duplicate ID')
    index = {k: book[k] for k in ('id', 'version', 'title', 'summary')}
    index.update(titles={}, terms={}, incoming={key: [] for key in ids})
    files = {}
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
        for term in u['terms']:
            label = re.sub(r'[\W_]+', ' ', term.lower()).strip()
            require(label, key + '.term')
            index['terms'].setdefault(label, []).append(key)
        card = {k: u[k] for k in ('id', 'title', 'when', 'avoid', 'method', 'verify', 'related')}
        card.update(book=book['id'], version=book['version'], evidence=u['evidence'])
        require(len(encode(card)) < 3600, key + '.budget')
        files[key + '.card'] = encode(card)
        files[key + '.page'] = encode(u)
    files['catalog.json'] = encode(index)
    dest.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (dest / name).write_bytes(data)


if __name__ == '__main__':
    pack(json.loads(Path('books/cookbook.json').read_text()), Path('build/assets'))
