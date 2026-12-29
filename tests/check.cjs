const fs=require('fs'),assert=require('node:assert/strict'),path=require('path');
const c=require('../.agents/skills/datasheet-check/scripts/audit.js'),ps=require('../.agents/skills/datasheet-check/scripts/profiles.json');
const p=ps[0],net=fs.readFileSync('示例工程/接线.net','utf8'),d=c.driver(p,0);
let n=0;
for(const part of ps)for(let level of [0,1]){
 const csv='ref,pin,net\n'+Object.entries(part.pins).map(([k,v])=>'U3,'+v+','+(k===part.select&&!level?'GND':k==='SDA'||k==='SCL'?k:'POWER')).join('\n');
 let r=c.audit(part,'U3',csv,c.driver(part,level),c.hex(part.id));
 assert.equal(r.status,'所查静态项相符');assert.equal(r.address,part.addr[level]);n++;
}
const err='发现冲突',ask='需人工核对';
for(const [src,nl,val,result] of [
 [d,net,'','所查静态项相符'],
 [d.replace('0x76','0x77'),net,'',err],
 [d.replace(' << 1',''),net,'',err],
 [d.replace('0x76','0xEC'),net,'',err],
 [d.replace('0xD0','0xD1'),net,'',err],
 [d,net.replace('U3-2','').replace('GND','GND\nU3-2'),'',err],
 [d,net.replace('U3-5',''),'',ask],
 [d,net,'58',err],
 [d,net,'NACK',err],
 ['/*'+d.slice(d.indexOf('#include'))+'*/',net,'',ask],
 ['#if 0\n'+d+'\n#endif',net,'',ask],
 [d.replace('0x76u','unknown'),net,'',ask],
 [d,net.replace('I2C1_SCL','I2C1_SDA'),'',err],
 [d,net.replace('U3-6',''),'',ask],
 [d.replace('I2C_MEMADD_SIZE_8BIT','I2C_MEMADD_SIZE_16BIT'),net,'',err],
 [d.replace('0x76u','(0x76u)'),net,'','所查静态项相符']
]){assert.equal(c.audit(p,'U3',nl,src,val).status,result,'case '+(n+1));n++}
assert.throws(()=>c.audit(p,'U2',net,d));assert.throws(()=>c.audit(p,'U3',net+'\n(\nABC\nU3-5\n)\n',d));assert.throws(()=>c.audit(p,'U3',net,d,'123'));
console.log(n+3,'checks OK');
if(process.argv[2]){
 for (const part of ps)for(let i of [0,1]){
 const name=part.model+i;
 fs.writeFileSync(path.join(process.argv[2],name+'.c'),c.driver(part,i)+
 '#include <assert.h>\nint main(void){I2C_HandleTypeDef bus=1;uint8_t id=0;int (*probe)(I2C_HandleTypeDef*,uint8_t*)='+part.model+'_probe;\n'+
 'expected_addr='+part.addr[i]*2+';expected_reg='+part.reg+';data='+part.id+';assert(probe(&bus,&id)==0);data=0;assert(probe(&bus,&id)==1);status=1;assert(probe(&bus,&id)==2);assert(probe(0,&id)==3);return 0;}\n')
 }}
