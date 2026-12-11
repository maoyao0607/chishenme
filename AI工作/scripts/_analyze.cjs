const fs = require('fs');
const path = 'E:/project/chishenmene/AI工作/';
const screens = fs.readdirSync(path + 'proto').filter(f => f.endsWith('.html'));
const classCount = new Map();
for (const f of screens) {
  const html = fs.readFileSync(path + 'proto/' + f, 'utf8');
  const body = (html.match(/<body[\s\S]*?<\/body>/i) || [html])[0];
  const re = /class\s*=\s*"([^"]*)"/g; let m;
  while ((m = re.exec(body))) {
    m[1].split(/\s+/).filter(Boolean).forEach(c => classCount.set(c, (classCount.get(c) || 0) + 1));
  }
}
const all = [...classCount.keys()];
const unsafe = all.filter(c => !/^[A-Za-z0-9_-]+$/.test(c));
console.log('UNIQUE CLASSES:', all.length, 'UNSAFE:', unsafe.length);
console.log('UNSAFE LIST:', JSON.stringify(unsafe));

const css = fs.readFileSync(path + 'assets/_tw_raw.css', 'utf8');
const secs = css.split('/*=====STYLE=====*/');
const u = secs[1];
console.log('\nUTIL CSS len', u.length, 'has rem:', (u.match(/[\d.]+rem/g) || []).length, 'has px:', (u.match(/[\d.]+px/g) || []).length);
// hash equality of secs1..9
const crypto = require('crypto');
const hashes = secs.slice(1, 10).map(s => crypto.createHash('md5').update(s).digest('hex'));
console.log('sec1-9 identical:', new Set(hashes).size === 1, hashes[0]);
// count rules and pseudo/combinator selectors
const ruleCount = (u.match(/\{/g) || []).length;
console.log('rule braces:', ruleCount);
console.log('sample 1200 chars:\n', u.slice(0, 1200));
