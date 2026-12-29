// node verify.cjs PDF U3 board.net probe.c [60|NACK] [custom_profiles.json]
const fs=require('fs'),path=require('path'),crypto=require('crypto'),core=require('./audit.js');
const [pdf,ref,net,code,obs,extra]=process.argv.slice(2);
try{
 if(!code)throw Error('node verify.cjs <PDF> <位号> <Protel2 或 CSV> <C 文件> [读回值] [自定义参数卡 JSON]');
 const list=require('./profiles.json').concat(extra?JSON.parse(fs.readFileSync(extra,'utf8').replace(/^\uFEFF/,'')):[]);
 const sha=crypto.createHash('sha256').update(fs.readFileSync(pdf)).digest('hex');
 const found=list.filter(p=>p.sha===sha);
 if(found.length!==1)throw Error('没有匹配当前文件版本的唯一参数卡，请先核对原件。');
 const p=found[0],r=core.audit(p,ref,fs.readFileSync(net,'utf8'),fs.readFileSync(code,'utf8'),obs);
 console.log([p.model,p.rev,ref,path.basename(pdf),r.status].join('  '));
 for(let row of r.rows)console.log(({ok:'相符',ask:'待核',err:'冲突'})[row.state],row.name,row.why,'p.'+row.page);
 process.exitCode=r.rows.some(x=>x.state==='err')?2:r.rows.some(x=>x.state==='ask')?3:0;
}catch(e){console.error(e.message);process.exitCode=1}
