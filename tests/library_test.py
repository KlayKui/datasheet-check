from pathlib import Path
import sys,tempfile,json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'.agents/skills/datasheet-check/scripts'))
from notes import save_note
from library import build
import pymupdf
def mock(pdf,text):
    with pymupdf.open() as d:
        d.new_page().insert_text((50,50),text)
        pdf.write_bytes(d.tobytes())
def parse(path):
    text=path.read_text(encoding='utf-8')
    return json.JSONDecoder().raw_decode(text.split('const {docs,alerts}=')[1])[0]
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    pdf=root/'outside with spaces.pdf'
    mock(pdf,'First VDDIO')
    note=save_note(root,pdf,1,'IO','<test></script>','VDDIO')
    assert note==save_note(root,pdf,1,'IO','<test></script>','VDDIO')
    try:save_note(root,pdf,1,'IO','X','missing')
    except ValueError:pass
    else:raise AssertionError('anchor not checked')
    h=build(root,[pdf,pdf])
    assert '<test></script>' not in h.read_text(encoding='utf-8')
    d=parse(h)
    assert len(d['docs'])==1 and len(d['docs'][0]['notes'])==1
    mock(pdf,'Second VDDIO')
    d=parse(build(root))
    assert d['alerts'] and not d['docs'][0].get('notes')
    print('version guard OK')
    (root/'原厂手册'/'bad.pdf').write_bytes(b'xxx')
    d=parse(build(root))
    assert len(d['alerts'])==2 and len(d['docs'])==1
    print('fault isolation OK')
