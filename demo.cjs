// Offline, synthetic example. Real PDFs must go through verify.cjs.
const path = require('node:path');
const fs = require('node:fs');
const { audit } = require('./.agents/skills/datasheet-check/scripts/audit.js');
const chip = require('./.agents/skills/datasheet-check/scripts/profiles.json').find(p => p.model === 'BME280');
const read = name => fs.readFileSync(path.join(__dirname, '示例工程', name), 'utf8');
console.log('BME280 / STM32F1 HAL · 合成示例，未连接硬件，未载入原厂 PDF');
for (const [file, expected] of [['错址.c', '发现冲突'], ['正确.c', '所查静态项相符']]) {
  const report = audit(chip, 'U3', read('接线.net'), read(file), '');
  console.log('\n' + file + '  ' + report.status);
  for (const row of report.rows)
    console.log('  ' + row.name + '  ' + row.why + '  p.' + row.page);
  if (report.status !== expected) process.exitCode = 1;
}
