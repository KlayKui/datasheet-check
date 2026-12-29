"""Read-only LCEDA Pro SQLite + Keil STM32F1 SPL cross-check, with source evidence."""
import argparse,base64,csv,gzip,hashlib,io,json,re,sqlite3,sys
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import defaultdict
from contextlib import closing

def decode(blob):
    if isinstance(blob,bytes):blob=blob.decode('utf-8-sig')
    if blob.startswith("base64"):
        with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(blob[6:]))) as f:
            blob=f.read(64000001)
            if len(blob)>64000000:raise ValueError('单文档超过 64 MB')
            blob=blob.decode('utf-8-sig')
    return [json.loads(t) for t in blob.splitlines() if t.strip()]

def unique(rows,tag):
    if len(rows)!=1:raise ValueError(tag+' 数量应为 1，实际 '+str(len(rows)))
    return rows[0]

def board(path,ref,title=None):
    path=path.resolve()
    if not path.is_file():raise FileNotFoundError(path)
    if any(Path(str(path)+s).exists() for s in ['-wal','-journal']):
        raise ValueError('发现数据库事务文件，请使用已关闭并保存完整的副本')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA query_only=ON')
        docs=db.execute('SELECT title,dataStr FROM documents WHERE docType=3').fetchall()
        name,blob=unique([r for r in docs if title is None or r[0]==title],'匹配 PCB 文档')
        rows=decode(blob)
        if not rows or rows[0][:2]!=['DOCTYPE','PCB']:raise ValueError('不支持此 PCB 格式')
        attrs=defaultdict(dict)
        for r in rows:
            if r[0]=='ATTR' and r[7] in ('Device','Designator'):
                if r[7] in attrs[r[3]] and attrs[r[3]][r[7]]!=r[8]:raise ValueError('重复属性')
                attrs[r[3]][r[7]]=r[8]
        refs={k:v['Designator'] for k,v in attrs.items() if v.get('Designator')}
        if len(set(refs.values()))!=len(refs):raise ValueError('位号重复')
        ident=unique([k for k,v in refs.items() if v==ref],'主控位号 '+ref)
        device=attrs[ident]['Device']
        symbol=unique(db.execute("SELECT value FROM attributes WHERE device_uuid=? AND key='Symbol'",(device,)).fetchall(),'主控符号映射')[0]
        model,body=unique(db.execute('SELECT title,dataStr FROM components WHERE uuid=? AND docType=2',(symbol,)).fetchall(),'主控符号')
        fields=defaultdict(dict)
        for r in decode(body):
            if r[0]=='ATTR' and r[3] in ('NAME','NUMBER'):fields[r[2]][r[3]]=str(r[4])
        pins={}
        for item in fields.values():
            if 'NUMBER' in item and 'NAME' in item:
                if item['NUMBER'] in pins:raise ValueError('多单元或重复管脚编号，不能自动定位')
                pins[item['NUMBER']]=item['NAME']
        pads={};nets=defaultdict(list)
        for pos,r in enumerate(rows,1):
            if r[0]!='PAD_NET':continue
            pad=(refs[r[1]],str(r[2]))
            if pad in pads and pads[pad][0]!=r[3]:raise ValueError('焊盘对应多个网络 '+str(pad))
            pads[pad]=(r[3],pos)
        for (label,pin),(net,pos) in pads.items():
            if net:nets[net].append(label+'.'+pin)
        mapping={}
        for (label,pin),(net,pos) in pads.items():
            if label!=ref or not net:continue
            gpio=pins.get(pin,'')
            if not re.fullmatch(r'P[A-K]\d{1,2}',gpio):continue
            if net in mapping:raise ValueError(net+' 连接多路 MCU 引脚，需复核')
            mapping[net]=dict(gpio=gpio,contact=label+'.'+pin,record=pos,peers=[s for s in nets[net] if s!=label+'.'+pin])
        if not mapping:raise ValueError('未解析到主控 GPIO，请复核符号引脚名和编号')
        return dict(file=path.name,title=name,format=rows[0][-1],model=model,controller=ref,
                    pads=len(pads),components=len(refs),mapping=mapping,
                    allpins=[[k,p,t[0] or ''] for (k,p),t in pads.items()])

def source(p):
    raw=p.read_bytes()
    try:s=raw.decode('utf-8-sig')
    except UnicodeDecodeError:s=raw.decode('gb18030')
    return s.replace('\r\n','\n')

def strip(s):
    return re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
                  lambda m:re.sub(r'[^\n]',' ',m[0]),s,flags=re.S)

def keil(path,target=None):
    tree=ET.parse(path)
    t=unique([x for x in tree.findall('./Targets/Target') if target is None or x.findtext('TargetName')==target],'Keil target')
    files={}
    if t.findtext('./TargetOption/CommonProperty/IncludeInBuild')=='0':
        raise ValueError('Keil target 已禁用')
    for group in t.findall('./Groups/Group'):
        if group.findtext('./GroupOption/CommonProperty/IncludeInBuild')=='0':continue
        for f in group.findall('./Files/File'):
            if f.findtext('./FileOption/CommonProperty/IncludeInBuild')=='0':continue
            p=(path.parent/f.findtext('FilePath').replace('\\','/')).resolve()
            if not p.is_relative_to(path.parent.resolve()) or p.suffix.lower() not in ('.c','.h'):continue
            files[p.relative_to(path.parent.resolve()).as_posix()]=p
    return t.findtext('TargetName'),t.findtext('.//Device'),files

def gpio_calls(s,headers=''):
    # Small straight-line SPL subset only. Unknown expressions are never matches.
    if re.search(r'^\s*#\s*(?:if|ifdef|ifndef|elif|else|undef)\b',s,re.M):return []
    defs=defaultdict(list)
    for k,n in re.findall(r'^[ \t]*#\s*define\s+(\w+)[ \t]+GPIO_Pin_(\d+)[ \t]*$',headers+'\n'+s,re.M):
        defs[k].append(n)
    fields=defaultdict(dict);out=[]
    events=re.compile(r'(?P<reset>[{}])|(?P<key>\w+)\s*\.\s*GPIO_(?P<kind>Mode|Pin)\s*=\s*(?P<value>[^;{}]+);|GPIO_Init\s*\(\s*GPIO(?P<port>[A-G])\s*,\s*&\s*(?P<var>\w+)\s*\)\s*;')
    for m in events.finditer(s):
        ln=s.count('\n',0,m.start())+1
        if m['reset']:fields.clear();continue
        if m['key']:
            fields[m['key']][m['kind']]=(m['value'].strip(),ln)
            continue
        curr=fields[m['var']]
        expr,pinline=curr.get('Pin',('',None))
        mode,ml=curr.get('Mode',('?',None))
        nums=[]
        for e in expr.split('|'):
            e=e.strip()
            n=re.fullmatch(r'GPIO_Pin_(\d+)',e)
            resolved=n[1] if n else (defs[e][0] if len(defs[e])==1 else None)
            if resolved is None or int(resolved)>15:
                nums=[];break
            nums.append(resolved)
        out.append(dict(line=ln,mode=mode,mode_line=ml,pin_line=pinline,pins=['P'+m['port']+n for n in nums]))
    return out

def signal_check(rule,sources,b):
    # Compare the pin used by a single signal definition, including its port.
    name,macro,net=rule
    text=sources.get(name,'')
    expected=b['mapping'].get(net,{}).get('gpio')
    actual=None;line=None
    matches=list(re.finditer(r'^[ \t]*#\s*define[ \t]+'+re.escape(macro)+r'(?:\(\w*\))?[ \t]+([^\n]+)',text,re.M))
    directives=re.findall(r'^[ \t]*#\s*(if\w*|else|elif|endif|undef)\b',text,re.M)
    if len(matches)==1 and directives in ([],['ifndef','endif']):
        m=matches[0];line=text.count('\n',0,m.start())+1
        expr=m[1].strip()
        port=re.fullmatch(r'P([A-G])(?:in|out)\((\d+)\)',expr)
        write=re.match(r'GPIO_(?:WriteBit|ReadInputDataBit)\(\s*GPIO([A-G])\s*,\s*GPIO_Pin_(\d+)\s*[,)]',expr)
        mask=re.fullmatch(r'GPIO_Pin_(\d+)',expr)
        if port or write:
            match=port or write
            actual='P'+match[1]+match[2]
        elif mask:
            ports=set(re.findall(r'GPIO_(?:ReadInputDataBit|SetBits|ResetBits|WriteBit)\s*\(\s*GPIO([A-G])\s*,\s*'+re.escape(macro)+r'\s*[,)]',text))
            if len(ports)==1:actual='P'+ports.pop()+mask[1]
    status=('一致' if actual==expected else '不同') if actual and expected else '待核'
    return dict(file=name,macro=macro,net=net,line=line,actual=actual,expected=expected,status=status)

def standalone(s,names):
    for fn in names:
        pattern=r'^[ \t]*'+re.escape(fn)+r'\s*\([^;{}]*\)\s*;'
        for m in re.finditer(pattern,s,re.M):
            yield fn,s.count('\n',0,m.start())+1

def analyze(project,board_data,cfg):
    target,device,files=keil(project,cfg.get('target'))
    selected=set(cfg['groups'])|set(cfg.get('inspect',[]))
    sources={name:strip(source(p)) for name,p in files.items() if name in selected and p.is_file()}
    groups=[];warnings=[];inits={}
    for name,nets in cfg['groups'].items():
        code=sources.get(name,'')
        header=sources.get(str(Path(name).with_suffix('.h')).replace('\\','/'),'')
        calls=gpio_calls(code,header)
        inits[name]=calls
        actual=sorted(set(p for c in calls for p in c['pins']))
        expected=[board_data['mapping'].get(n,{}).get('gpio') for n in nets]
        status='待核'
        if (calls and all(c['pins'] for c in calls) and all(expected)
            and len(set(expected))==len(nets)):
            status='集合吻合' if sorted(expected)==actual else '集合不同'
        groups.append(dict(file=name,nets=nets,expected=expected,actual=actual,init=calls,status=status))
        for c in calls:
            if not c['mode'] in ('GPIO_Mode_IPU','GPIO_Mode_IPD','GPIO_Mode_IN_FLOATING'):continue
            for pin in c['pins']:
                pat=r'\bGPIO_(?:SetBits|ResetBits|WriteBit)\s*\(\s*GPIO'+pin[1]+r'\s*,\s*GPIO_Pin_'+pin[2:]+r'\s*[,)]'
                locs=[code.count('\n',0,m.start())+1 for m in re.finditer(pat,code) if code.count('\n',0,m.start())+1>c['line']]
                if locs:warnings.append(dict(kind='输入模式后出现写操作',file=name,pin=pin,mode=c['mode'],line=c['mode_line'],writes=locs))
    for name,s in sources.items():
        if not name.lower().endswith('.c'):continue
        for fn,line in standalone(s,cfg.get('watch_returns',[])):
            warnings.append(dict(kind='返回值未接收',file=name,line=line,call=fn))
        for h,text in sources.items():
            if not h.endswith('.h') or not re.search(r'#\s*include\s+"(?:[^"]*/)?'+re.escape(Path(h).name)+'"',source(files[name])):continue
            for m in re.finditer(r'^[ \t]*#\s*define\s+(\w+)[ \t]+P([A-G])out\((\d+)\)[ \t]*$',text,re.M):
                macro=m[1];pin='P'+m[2]+m[3]
                for w in re.finditer(r'\b'+re.escape(macro)+r'\s*=\s*([01])\s*;',s):
                    line=s.count('\n',0,w.start())+1
                    prev=[c for c in inits.get(name,[]) if pin in c['pins'] and c['line']<line]
                    if prev and prev[-1]['mode'] in ('GPIO_Mode_IPU','GPIO_Mode_IPD'):
                        warnings.append(dict(kind='输入脚被位带宏写入',file=name,line=line,header=h,macro=macro,
                                             define=text.count('\n',0,m.start())+1,mode=prev[-1]['mode'],pin=pin,value=w[1]))
    signals=[signal_check(rule,sources,board_data) for rule in cfg.get("signals",[])]
    return dict(signals=signals,folder=project.parent.name,device=device,target=target,groups=groups,warnings=warnings,
                inspected=sorted(sources),missing=sorted(selected-set(sources)),
                input_hashes={n:digest(files[n]) for n in sources},project_sha256=digest(project))

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def config(file):
    cfg=json.loads(file.read_text(encoding='utf-8-sig'))
    pcb=(file.parent/cfg['board']).resolve()
    b=board(pcb,cfg['controller'],cfg.get('pcb_title'))
    b['sha256']=digest(pcb)
    projects=[analyze((file.parent/n).resolve(),b,cfg) for n in cfg['projects']]
    if not projects:raise ValueError('缺少项目')
    return {'board':b,'projects':projects,'config_hash':digest(file)}

def render(data):
    b=data['board']
    lines=['# PCB 与固件引脚复核','',f"板文件 {b['file']}  ·  {b['title']}  ·  {b['controller']} {b['model']}",
           '',f"共 {b['components']} 个位号，{b['pads']} 条焊盘记录。对比的是模块使用的 GPIO 集合，集合吻合不能排除通道对调、模式错误和接线差异。",
           '','## 主控引脚追溯','','| 主控 | GPIO | PCB 网络 | 同网端点 | PCB 记录 |','|---|---|---|---|---|']
    for n,r in b['mapping'].items():
        lines.append(f"| {r['contact']} | {r['gpio']} | {n} | {', '.join(r['peers']) or '无'} | {r['record']} |")
    for a in data['projects']:
        lines+=['','## '+a['folder']+' · '+str(a['target'])+' · '+str(a['device']),'','| 工程文件 | 期望引脚集合 | 解析结果 | 配置行 | 结论 |','|---|---|---|---|---|']
        for g in a['groups']:
            lines.append('| '+' | '.join([g['file'],', '.join(n or '?' for n in g['expected']),', '.join(g['actual']) or '未解析',', '.join(str(r['line']) for r in g['init']) or '—',g['status']])+' |')
        if a['signals']:
            lines+=['','### 分信号核对','','| PCB 网络 | 宏定义 | 代码 | 期望 | 结论 |','|---|---|---|---|---|']
            for x in a['signals']:
                lines.append(f"| {x['net']} | {x['file']} L{x['line'] or '?'} {x['macro']} | {x['actual'] or '?'} | {x['expected'] or '?'} | {x['status']} |")
        lines+=['','### 需回看源码的线索','']
        for w in a['warnings']:
            lines.append('- '+w['file']+' L'+str(w['line'])+'　'+w['kind']+'　'+' '.join(str(v) for k,v in w.items() if k not in ['kind','line','file']))
        if a['missing']:lines+=['','工程未列出或未读取的规则文件　'+', '.join(a['missing'])]
    lines+=['','输入来自配置文件列出的工程内文件。只做文本与网名核对，没有执行工程。提示为静态候选，未解析完整调用路径、外部头文件、条件编译结果和运行时重配置。记录号是解压后非空记录的顺序。']
    return '\n'.join(lines)+'\n'

def export(data,out):
    out.mkdir(exist_ok=True,parents=True)
    (out/'pincheck.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    (out/'引脚复核.md').write_text(render(data),encoding='utf8')
    with (out/'board.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['ref','pin','net'])
        w.writerows(data['board']['allpins'])

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    try:
        result=config(args.manifest.resolve())
        export(result,args.out or args.manifest.parent/'证据')
        for p in result['projects']:
            print(p['folder'],{k:sum(g['status']==k for g in p['groups']) for k in ('集合吻合','集合不同','待核')},'提示',len(p['warnings']))
    except (ValueError,OSError,sqlite3.Error,ET.ParseError,KeyError,IndexError,TypeError) as exc:
        sys.exit('未完成核对，请检查清单与文件格式。'+str(exc))
