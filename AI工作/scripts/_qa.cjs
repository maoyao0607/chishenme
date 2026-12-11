const fs = require('fs');
const P = 'E:/project/chishenmene/AI工作/';
const APP = 'E:/project/chishenmene/code/miniprogram/src/app.wxss';
let css = fs.readFileSync(APP, 'utf8');
// rpx -> px for a 390px design width
css = css.replace(/(-?\d*\.?\d+)rpx/g, (m, n) => (Math.round(parseFloat(n) * 390 / 750 * 100) / 100) + 'px');
// page -> body so it applies to the html document
css = css.replace(/\bpage\{/g, 'body{');
const HTML_HEAD = `<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=390, initial-scale=1"><style>
html,body{margin:0;padding:0;background:#e9e2df;}
body{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;}
.phone{width:390px;margin:0 auto;background:#FFF8F6;overflow:hidden;}
${css}
</style></head><body><div class="phone">`;
const HTML_TAIL = `</div></body></html>`;
fs.mkdirSync(P + 'qa', { recursive: true });
const files = fs.readdirSync(P + 'proto-wxml').filter(f => /^screen\d+\.wxml$/.test(f)).sort((a, b) => parseInt(a.match(/\d+/)[0]) - parseInt(b.match(/\d+/)[0]));
for (const f of files) {
  let w = fs.readFileSync(P + 'proto-wxml/' + f, 'utf8');
  w = w.replace(/<image\b/g, '<img').replace(/<\/image>/g, '');
  const out = HTML_HEAD + w + HTML_TAIL;
  fs.writeFileSync(P + 'qa/' + f.replace('.wxml', '.html'), out);
  console.log('qa/' + f.replace('.wxml', '.html'), out.length);
}
