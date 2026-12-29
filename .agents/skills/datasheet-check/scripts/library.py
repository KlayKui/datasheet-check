"""Local PDF library generator. No document text leaves this computer."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import webbrowser
from urllib.parse import quote
import pymupdf
from lookup import normalize

HERE=Path(__file__).resolve().parent

def write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",dir=path.parent,delete=False) as f:
        f.write(body)
    os.replace(f.name,path)

def index_file(path, cache, seen):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda:stream.read(1024*1024),b''):
            h.update(data)
    key=h.hexdigest()
    if key in seen:
        return None
    f=cache/(key+'.json')
    try:
        pages=json.loads(f.read_text(encoding='utf-8'))
        if not (isinstance(pages,list) and pages and all(isinstance(x,str) for x in pages)):
            raise ValueError('invalid cache')
    except (OSError,ValueError):
        with pymupdf.open(path) as doc:
            if doc.needs_pass:raise ValueError('加密文件，需提供可读取副本')
            if not doc.is_pdf or not len(doc):raise ValueError('文件不是有效 PDF')
            pages=[' '.join(p.get_text().split()) for p in doc]
        write(f,json.dumps(pages,ensure_ascii=False))
    seen.add(key)
    return {'pages':pages,'sha':key,'name':path.name}

def build(root, extra=()):
    root=Path(root).resolve()
    cache=root/'输出'/'.cache'
    base=root/'原厂手册'
    base.mkdir(exist_ok=True,parents=True)
    external=root/'输出'/'外部手册.json'
    prior=json.loads(external.read_text(encoding='utf-8-sig')) if external.exists() else []
    if not isinstance(prior,list) or any(not isinstance(p,str) for p in prior):
        raise ValueError("外部手册清单应为路径数组")
    outside=list(dict.fromkeys(prior+[str(Path(p).resolve()) for p in extra]))
    docs=[];seen=set();alerts=[]
    local=sorted(p for p in base.rglob('*') if p.is_file() and p.suffix.lower()=='.pdf' and p.resolve().is_relative_to(base))
    for path in local+[Path(x) for x in outside]:
        try:
            if path.suffix.lower()!='.pdf':raise ValueError('仅支持 PDF 文件')
            item=index_file(path,cache,seen)
            if item is None:continue
            item['url']=quote(path.relative_to(root).as_posix()) if path.is_relative_to(root) else path.resolve().as_uri()
            if not any(item['pages']):alerts.append(path.name+' 没有文字层，请查看原图或使用 OCR')
            docs.append(item)
        except (OSError,RuntimeError,ValueError) as e:
            alerts.append(path.name+'  '+str(e))
    if extra:
        write(external,json.dumps([p for p in outside if Path(p).suffix.lower()=='.pdf'],ensure_ascii=False,indent=2))
    cards=json.loads((HERE/'profiles.json').read_text(encoding='utf-8-sig'))
    if (root/'自定义芯片.json').exists():
        cards+=json.loads((root/'自定义芯片.json').read_text(encoding='utf-8-sig'))
    known=set()
    for p in cards:
        if not (p['model'].isascii() and p['model'].isalnum() and p['sha'] not in known and
                len(p['addr'])==2 and all(type(a) is int and 0<=a<128 for a in p['addr']) and
                all(type(x) is int and 0<=x<256 for x in (p['reg'],p['id'])) and
                p['cs'] in p['pins'] and p['select'] in p['pins']):
            raise ValueError('请检查型号、哈希、地址和引脚定义')
        known.add(p['sha'])
        d=next((d for d in docs if d['sha']==p['sha']),None)
        if d:
            for field in ('power','pin','addr','mode','id','extra'):
                if not 1<=p['pg'][field]<=len(d['pages']):raise ValueError('来源页码超出范围')
            d['profile']=p
    by_key={d["sha"]:d for d in docs}
    for note_path in sorted((root/'核对笔记').glob('*.json')):
        try:
            rec=json.loads(note_path.read_text(encoding='utf-8-sig'))
            doc=by_key.get(rec['sha'])
            if not doc:
                raise ValueError('没有匹配版本，笔记已隔离，请核对来源')
            pg=rec['page']
            if (type(pg) is not int or not 1<=pg<=len(doc['pages']) or
                any(not isinstance(rec[k],str) or not rec[k].strip() for k in ('title','value','anchor')) or
                normalize(rec['anchor']) not in normalize(doc['pages'][pg-1])):
                raise ValueError('页码或定位词失效')
            doc.setdefault('notes',[]).append(rec)
        except (ValueError,KeyError,TypeError,OSError) as e:
            alerts.append(note_path.name+' '+str(e))
    data=json.dumps({'docs':docs,'alerts':alerts},ensure_ascii=False).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    out=root/'芯片手册助手.html'
    body=(HERE/'workbench.html').read_text(encoding='utf-8').replace('/*__CORE__*/',(HERE/'audit.js').read_text(encoding='utf-8')).replace('/*__DATA__*/',data)
    reports=sorted((root/'工程复核').glob('*/复核报告.html'))
    if reports:
        import html
        links='　'.join('<a style="color:#91f4d2" href="'+quote(p.relative_to(root).as_posix())+'">'+html.escape(p.parent.name)+' 复核报告</a>' for p in reports if p.resolve().is_relative_to(root))
        body=body.replace('</nav>',links+'</nav>',1)
    write(out,body)
    # Remove only our own stale text caches from this index.
    for f in cache.glob('*.json'):
        if len(f.stem)==64 and all(c in '0123456789abcdef' for c in f.stem) and f.stem not in seen:
            f.unlink()
    print(f"{len(docs)} 份 PDF / {sum(len(d['pages']) for d in docs)} 页 / {sum('profile' in d for d in docs)} 张参数卡")
    for s in alerts:print('注意',s)
    return out

if __name__=='__main__':
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(errors='replace')
    parser=argparse.ArgumentParser()
    parser.add_argument('pdf',nargs='*')
    parser.add_argument('--root',type=Path,default=Path.cwd())
    parser.add_argument('--open',action='store_true')
    args=parser.parse_args()
    out=build(args.root,args.pdf)
    if args.open:webbrowser.open(out.as_uri())
