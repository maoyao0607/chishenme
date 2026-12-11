const fs = require('fs');
const P = 'E:/project/chishenmene/AI工作/';
const APP = 'E:/project/chishenmene/code/miniprogram/src/app.wxss';
let css = fs.readFileSync(APP, 'utf8');
css = css.replace(/\/\*ICONS\*\/[\s\S]*?\/\*\/ICONS\*\//g, '').replace(/\/\*FONTSTACK\*\/[\s\S]*?\/\*\/FONTSTACK\*\//g, '');
const icons = JSON.parse(fs.readFileSync(P + 'assets/icons.json', 'utf8'));
let icon = '\n/*ICONS*/\n';
icon += '.ms{display:inline-block;width:1em;height:1em;background-color:currentColor;-webkit-mask-repeat:no-repeat;mask-repeat:no-repeat;-webkit-mask-position:center;mask-position:center;-webkit-mask-size:contain;mask-size:contain;flex-shrink:0;vertical-align:-0.125em;}\n';
for (const [k, v] of Object.entries(icons)) {
  if (!v.svg) continue;
  const b64 = Buffer.from(v.svg, 'utf8').toString('base64');
  icon += '.ms-' + k + '{-webkit-mask-image:url("data:image/svg+xml;base64,' + b64 + '");mask-image:url("data:image/svg+xml;base64,' + b64 + '");}\n';
}
icon += '/*/ICONS*/';
const font = '\n/*FONTSTACK*/\n.font-display,.font-headline{font-family:"Playfair Display","Noto Serif SC","Songti SC",SimSun,serif}\n.font-body,.font-title,.font-label{font-family:"Plus Jakarta Sans","PingFang SC","Microsoft YaHei",-apple-system,"Helvetica Neue",sans-serif}\n.font-mono{font-family:"Sometype Mono",ui-monospace,Menlo,Consolas,monospace}\n/*/FONTSTACK*/';
fs.writeFileSync(APP, css + font + icon);
console.log('appended fontstack +', Object.keys(icons).length, 'icons; total bytes', (css + font + icon).length);
