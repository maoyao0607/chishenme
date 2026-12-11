const fs = require('fs');
const P = 'E:/project/chishenmene/AI工作/';
const appwxss = fs.readFileSync('E:/project/chishenmene/code/miniprogram/src/app.wxss', 'utf8');
const defined = new Set();
for (const m of appwxss.matchAll(/\.([A-Za-z][A-Za-z0-9_-]*)\{/g)) defined.add(m[1]);
// also classes referenced as .cls in any selector
for (const m of appwxss.matchAll(/\.([A-Za-z][A-Za-z0-9_-]*)/g)) defined.add(m[1]);
const whitelist = new Set(['group','peer','page-root']);
const files = fs.readdirSync(P + 'proto-wxml').filter(f => f.endsWith('.wxml'));
let totalMissing = 0;
for (const f of files) {
  const wxml = fs.readFileSync(P + 'proto-wxml/' + f, 'utf8');
  const used = new Set();
  for (const m of wxml.matchAll(/class="([^"]*)"/g)) m[1].split(/\s+/).filter(Boolean).forEach(c => used.add(c));
  const missing = [...used].filter(c => !defined.has(c) && !whitelist.has(c));
  if (missing.length) { console.log(f, 'MISSING(' + missing.length + '):', JSON.stringify(missing)); totalMissing += missing.length; }
  else console.log(f, 'ok (' + used.size + ' classes)');
}
console.log('TOTAL MISSING:', totalMissing);
