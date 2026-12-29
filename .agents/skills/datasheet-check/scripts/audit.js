'use strict';
// Tiny read-only checker. Never execute input C, macro definitions or net names.
const Core=(()=>{
const hex=v=>'0x'+v.toString(16).toUpperCase().padStart(2,'0');
function pins(text,ref,profile){
 const map={},names=Object.entries(profile.pins);
 function add(r,p,n){
   if(r.trim().toUpperCase()!==ref.trim().toUpperCase())return;
   let k=names.find(([name,num])=>p.trim().toUpperCase()===name || p.trim()===String(num));
   if(!k)return;
   const name=k[0],net=n.trim().toUpperCase();
   if(!net)return;
   if(map[name] && map[name]!==net)throw Error(name+' 对应多个网络，请检查位号和网表');
   map[name]=net;
 }
 const lines=text.replace(/^\uFEFF/,'').split(/\r?\n/).map(t=>t.trim()).filter(Boolean);
 if(!ref.trim())throw Error('请指定元件位号');
 if(/^ref\s*,\s*pin\s*,\s*net$/i.test(lines[0])){
   for(const l of lines.slice(1)){
     const fields=l.split(',');
     if(fields.length!==3||l.includes('"'))throw Error('请用三列简单 CSV，不含引号');
     add(...fields);
   }
 }else{
   let net=null;
   for(let i=0;i<lines.length;i++){
     const t=lines[i];
     if(t==='('){net=lines[++i];continue}
     if(t===')'){net=null;continue}
     if(net && t.includes('-'))add(t.slice(0,t.lastIndexOf('-')),t.slice(t.lastIndexOf('-')+1),net);
   }
 }
 if(!Object.keys(map).length)throw Error('未找到 '+ref+' 对应引脚。请检查位号和格式，使用 Protel2 括号网表或 ref,pin,net 三列 CSV');
 return map;
}
// Accept a deliberately small grammar of unsigned constants and shifts.
function number(expr,defs,depth=0){
 if(depth>10||expr.length>160)return null;
 let e=expr.trim();
 while(e[0]==='('&&e.endsWith(')')){
   let level=0,whole=true;
   for(let i=0;i<e.length-1;i++){
     if(e[i]==='(')level++;if(e[i]===')')level--;
     if(level<=0){whole=false;break}
   }
   if(!whole||level!==1)break;
   e=e.slice(1,-1).trim();
 }
 const m=/^(0x[0-9a-f]+|0|[1-9]\d*)u?$/i.exec(e);
 if(m)return +m[1]<=65535?+m[1]:null;
 if(/^[A-Za-z_]\w*$/.test(e)&&defs.has(e)&&defs.get(e)!=null)
   return number(defs.get(e),defs,depth+1);
 const pair=e.split('<<');
 if(pair.length===2&&/^1u?$/i.test(pair[1].trim())){
   let n=number(pair[0],defs,depth+1);return n===null||n>32767?null:n*2;
 }
 return null;
}
function hal(text){
 const defs=new Map();
 const code=text.replace(/\\\r?\n/g,' ').replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\/\/[^\n]*|\/\*[\s\S]*?\*\//g,s=>s.replace(/[^\n]/g,' '));
 if(/^\s*#\s*(if|ifdef|ifndef|else|elif|undef|include_next)\b/m.test(code))return [];
 for(const m of code.matchAll(/^[ \t]*#[ \t]*define[ \t]+(\w+)[ \t]+([^\n]+)/gm))
   defs.set(m[1],defs.has(m[1])?null:m[2]);
 const rows=[];
 for(const m of code.matchAll(/\bHAL_I2C_Mem_Read\s*\(/g)){
   let level=1,start=m.index+m[0].length,fields=[];
   for(let i=start;i<code.length;i++){
     if(code[i]==='(')level++;
     if(code[i]===')')level--;
     if((level===1&&code[i]===',')||level===0){
       fields.push(code.slice(start,i).trim());start=i+1;
       if(!level)break;
     }
   }
   if(fields.length===7)rows.push({line:code.slice(0,m.index).split('\n').length,addr:number(fields[1],defs),reg:number(fields[2],defs),width:fields[3],size:number(fields[5],defs)});
 }
 return rows;
}
function audit(profile,ref,net,source,observed=''){
 const rows=[],add=(state,name,why,pg)=>rows.push({state,name,why,page:profile.pg[pg]});
 const map=pins(net,ref,profile),io=map.VDDIO;
 const ground=n=>['GND','GND0','0','DGND','VSS'].includes(n);
 const high=n=>n&&io&&n===io&&!ground(io);
 const cs=map[profile.cs],sa=map[profile.select];
 const show=n=>n||'未找到';
 add(high(cs)?'ok':ground(cs)?'err':'ask','接口模式',profile.cs+' → '+show(cs)+'，VDDIO → '+show(io)+'。I²C 要求片选接高电平。','mode');
 const idx=ground(sa)?0:high(sa)?1:null;
 const a=idx===null?null:profile.addr[idx];
 add(a===null?'ask':'ok','器件地址',profile.select+' → '+show(sa)+(a===null?'。请确认上拉、下拉及实际电平。':'，7 位地址 '+hex(a)+'，STM32F1 HAL 形参 '+hex(a*2)+'。'),'addr');
 let s=map.SDA,c=map.SCL;
 const bad=s&&c&&s===c||ground(s)||ground(c)||high(s)||high(c);
 add(bad?'err':s&&c&&s.includes('SDA')&&c.includes('SCL')?'ok':'ask','信号网络','SDA → '+show(s)+'，SCL → '+show(c)+'。仅核对网名和短接，需实测上拉与时序。','pin');
 const calls=hal(source),matches=calls.filter(r=>r.reg===profile.reg);
 const call=matches.length===1?matches[0]:calls.length===1?calls[0]:null;
 if(!call)add('ask','HAL 读 ID','找不到唯一候选。请提供无条件编译分支、带常量定义的单个读 ID 函数。','id');
 else{
   const line='第 '+call.line+' 行，';
   const align=call.width==='I2C_MEMADD_SIZE_8BIT'&&call.size===1;
   add(call.reg===null?'ask':call.reg!==profile.reg||call.width==='I2C_MEMADD_SIZE_16BIT'||call.size===0?'err':align?'ok':'ask','寄存器',line+'寄存器 '+(call.reg===null?'无法化简':hex(call.reg))+'，应读取 '+hex(profile.reg)+'，8 位寄存器地址、1 字节数据。','id');
   let value=call.addr,explain=value===null?'无法化简实参':('实参 '+hex(value));
   if(a!==null&&value!==null){
     explain+='，按接线应传 '+hex(a*2);
     if(value===a)explain+='。疑似漏左移一位';
     else if(value===a*4)explain+='。疑似重复左移';
     else if(value===profile.addr[1-idx]*2)explain+='。疑似选错地址脚电平';
   }
   add(a===null||value===null?'ask':value===a*2?'ok':'err','驱动地址',line+explain+'。','addr');
 }
 const obs=observed.trim().toUpperCase();
 if(obs){
   const n=/^(?:0X)?[0-9A-F]{1,2}$/.test(obs)?parseInt(obs,16):null;
   if(n===null&&obs!=='NACK')throw Error('读回值请输入一个十六进制字节或 NACK');
   add(n===profile.id?'ok':'err','读回值',n===null?'地址无应答，尚未读到 ID。先查电源、共地、接线、上拉和地址。':'输入 '+hex(n)+'，目标 '+hex(profile.id)+(n!==profile.id?'。先核对物料和访问对象，暂停写配置。':'。只说明 ID 相符。'),'id');
 }
 const status=rows.some(r=>r.state==='err')?'发现冲突':rows.some(r=>r.state==='ask')?'需人工核对':'所查静态项相符';
 return {status,rows,address:a};
}
function driver(p,i){
 const a=p.addr[i];
 return [
 '/* '+p.model+' | STM32F1 HAL | '+p.select+' = '+(i?'VDDIO':'GND')+' | ID p.'+p.pg.id+' | address p.'+p.pg.addr+' */',
 '#include "stm32f1xx_hal.h"',
 '#define '+p.model+'_ADDR7 '+hex(a)+'u',
 '#define '+p.model+'_REG_ID '+hex(p.reg)+'u',
 '/* 0 match, 1 unexpected ID, 2 bus error, 3 invalid argument. */',
 'int '+p.model+'_probe(I2C_HandleTypeDef *bus, uint8_t *id) {',
 '    if (!bus || !id) return 3;',
 '    HAL_StatusTypeDef rc = HAL_I2C_Mem_Read(bus, ('+p.model+'_ADDR7 << 1),',
 '        '+p.model+'_REG_ID, I2C_MEMADD_SIZE_8BIT, id, 1, 50);',
 '    if (rc != HAL_OK) return 2;',
 '    return *id == '+hex(p.id)+'u ? 0 : 1;',
 '}',''].join('\n');
}
return {hex,pins,hal,audit,driver};
})();
if(typeof module!=='undefined')module.exports=Core;
