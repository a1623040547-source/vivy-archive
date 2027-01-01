"""Package reviewed book data independently of the Android reader."""
import base64, gzip, json, tempfile
from pathlib import Path
from pack import pack

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    pack(json.loads(Path('books/cookbook.json').read_text()),root)
    data={f.name:json.loads(f.read_text()) for f in sorted(root.iterdir())}
    content=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
    encoded=base64.b64encode(gzip.compress(content,mtime=0)).decode()
    Path('application/skills/archive/native/ArchiveSeed.java').write_text(
        'package app.vivy.android;\n\nfinal class ArchiveSeed {\n    static final String DATA = "'+encoded+'";\n}\n')
