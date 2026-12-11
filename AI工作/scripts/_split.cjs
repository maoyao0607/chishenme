const fs = require('fs');
const path = 'E:/project/chishenmene/AI工作/';
const html = fs.readFileSync(path + 'previews/原型.html', 'utf8');
// split into screens by DOCTYPE
const parts = html.split(/(?=<!DOCTYPE html>)/i).filter(s => s.trim());
fs.mkdirSync(path + 'proto', { recursive: true });
console.log('SCREENS:', parts.length);
parts.forEach((p, i) => {
  fs.writeFileSync(path + 'proto/screen' + (i + 1) + '.html', p);
  const t = (p.match(/<title>([\s\S]*?)<\/title>/i) || [])[1] || '';
  console.log('screen' + (i + 1), 'len=' + p.length, 'title=' + t.trim());
});
// inspect tw_raw sections
const css = fs.readFileSync(path + 'assets/_tw_raw.css', 'utf8');
const secs = css.split('/*=====STYLE=====*/');
console.log('\nCSS SECTIONS:', secs.length);
secs.forEach((s, i) => {
  console.log('--- sec' + i, 'len=' + s.length, JSON.stringify(s.slice(0, 90).replace(/\s+/g, ' ')));
});
