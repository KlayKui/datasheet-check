"""Add page-linked notes for any text PDF, without changing its contents."""
import argparse
import hashlib
import json
from pathlib import Path
import uuid
from lookup import get_pages,normalize

def save_note(root,file,page,title,value,anchor):
    file=Path(file)
    if not all(x.strip() for x in (title,value,anchor)):
        raise ValueError('标题、结论与定位词不可为空')
    pages=get_pages(file)
    if not 1<=page<=len(pages) or normalize(anchor) not in pages[page-1]:
        raise ValueError('本页缺少定位词或页码有误，请先核对原件')
    digest=hashlib.sha256(file.read_bytes()).hexdigest()
    record=dict(sha=digest,document=file.name,page=page,title=title,value=value,anchor=anchor)
    folder=Path(root)/'核对笔记'
    folder.mkdir(exist_ok=True,parents=True)
    for other in folder.glob('*.json'):
        try:
            if json.loads(other.read_text(encoding='utf-8-sig'))==record:return other
        except (OSError,ValueError):
            continue
    dest=folder/(digest[:10]+'-p'+str(page)+'-'+uuid.uuid4().hex[:8]+'.json')
    with dest.open('x',encoding='utf-8') as f:
        json.dump(record,f,ensure_ascii=False,indent=2)
    return dest

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('pdf',type=Path)
    p.add_argument('page',type=int)
    p.add_argument('title')
    p.add_argument('value')
    p.add_argument('anchor')
    p.add_argument('--root',default='.',type=Path)
    a=p.parse_args()
    try:print(save_note(a.root,a.pdf,a.page,a.title,a.value,a.anchor))
    except (OSError,ValueError,RuntimeError) as e:p.error(str(e))
