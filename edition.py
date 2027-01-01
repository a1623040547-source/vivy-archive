"""Package reviewed book data independently of the Android reader."""
import base64, gzip, json, tempfile
from pathlib import Path
from preflight import compile_profiles, APPROVED

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    compile_profiles(root,APPROVED)
    data={f.name:json.loads(f.read_text()) for f in sorted(root.iterdir())}
    content=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
    bundle=gzip.compress(content,mtime=0)
    Path('books/cookbook.v1.gz').write_bytes(bundle)
    encoded=base64.b64encode(bundle).decode()
    Path('application/skills/archive/native/ArchiveSeed.java').write_text(
        'package app.vivy.android;\n\nfinal class ArchiveSeed {\n    static final String DATA = "'+encoded+'";\n}\n')
