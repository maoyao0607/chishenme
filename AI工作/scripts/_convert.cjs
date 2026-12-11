const fs = require('fs');
const P = 'E:/project/chishenmene/AI工作/';
const FACTOR = 750 / 390;
const safeRe = /^[A-Za-z][A-Za-z0-9_-]*$/;
const map = JSON.parse(fs.readFileSync(P + 'assets/_classmap.json', 'utf8'));

function mapClass(c) {
  if (!c) return '';
  if (Object.prototype.hasOwnProperty.call(map, c)) return map[c];
  if (safeRe.test(c)) return c;
  return ''; // drop pseudo/arbitrary not generated
}
function convAttrs(a) {
  a = a.replace(/class\s*=\s*"([^"]*)"/g, (x, c) =>
    'class="' + c.split(/\s+/).filter(Boolean).map(mapClass).filter(Boolean).join(' ') + '"');
  a = a.replace(/style\s*=\s*"([^"]*)"/g, (x, s) =>
    'style="' + s.replace(/(-?\d*\.?\d+)px/g, (mm, n) => (Math.round(parseFloat(n) * FACTOR * 100) / 100) + 'rpx') + '"');
  a = a.replace(/\s(on\w+|data-[\w-]+|href|target|rel|type|name|value|method|action|autocomplete|required|minlength|maxlength|rows|cols|role|aria-[\w-]+|for|tabindex|id)\s*=\s*"[^"]*"/gi, '');
  a = a.replace(/\s(placeholder|disabled|checked|selected|readonly|multiple)\b/gi, '');
  return a;
}
const tagMap = {
  div: 'view', span: 'text', p: 'text', h1: 'text', h2: 'text', h3: 'text', h4: 'text', h5: 'text', h6: 'text',
  header: 'view', footer: 'view', main: 'view', section: 'view', article: 'view', nav: 'view', aside: 'view',
  ul: 'view', ol: 'view', li: 'view', label: 'text', strong: 'text', em: 'text', b: 'text', i: 'text',
  small: 'text', figure: 'view', figcaption: 'text', hr: 'view', br: 'view', form: 'view', a: 'view',
  img: 'image', input: 'input', textarea: 'textarea', button: 'button', select: 'picker', option: 'view',
  table: 'view', thead: 'view', tbody: 'view', tr: 'view', td: 'text', th: 'text', svg: 'view', path: 'view',
  dl: 'view', dt: 'text', dd: 'text', blockquote: 'view', time: 'text', code: 'text'
};
function bodyToWxml(html) {
  const m = html.match(/<body([^>]*)>([\s\S]*?)<\/body>/i);
  let attrs = m ? m[1] : '';
  let inner = m ? m[2] : html;
  inner = inner.replace(/<!--[\s\S]*?-->/g, '');
  inner = inner.replace(/<script[\s\S]*?<\/script>/gi, '');
  inner = inner.replace(/<style[\s\S]*?<\/style>/gi, '');
  let out = '<view' + convAttrs(attrs) + '>' + inner + '</view>';
  out = out.replace(/<([a-zA-Z][a-zA-Z0-9]*)((?:[^>"']|"[^"]*"|'[^']*')*?)(\/?)>/g, (mm, tag, attrs2, self) => {
    const t = (tagMap[tag] || tag).toLowerCase();
    const at = convAttrs(attrs2);
    if (self) return '<' + t + at + '/>';
    return '<' + t + at + '>';
  });
  out = out.replace(/<\/([a-zA-Z][a-zA-Z0-9]*)>/g, (mm, tag) => '</' + (tagMap[tag] || tag).toLowerCase() + '>');
  // entities
  // replace Material Symbols ligature spans with mask-based <view class="ms ms-NAME">
  out = out.replace(/<(text|view)\b([^>]*)>\s*([a-z][a-z0-9_]*)\s*<\/\1>/g, (m, tag, attrs, glyph) => {
    const cm = attrs.match(/class="([^"]*)"/);
    if (!cm || !/\bmaterial-symbols-outlined\b/.test(cm[1])) return m;
    const filled = /FILL'\s*1|FILL"\s*1|FILL 1/.test(attrs);
    const keep = cm[1].split(/\s+/).filter(c => c && c !== 'material-symbols-outlined');
    let rest = attrs.replace(/class="[^"]*"/, '').replace(/style="[^"]*font-variation-settings[^"]*"/g, '').replace(/\s+/g, ' ').trim();
    return '<view class="ms ms-' + glyph + (filled ? '--fill' : '') + (keep.length ? ' ' + keep.join(' ') : '') + '"' + (rest ? ' ' + rest : '') + '></view>';
  });
  out = out.replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'");
  // collapse blank lines
  out = out.replace(/\n\s*\n/g, '\n').replace(/[ \t]+\n/g, '\n');
  return out.trim();
}

const files = fs.readdirSync(P + 'proto').filter(f => /^screen\d+\.html$/.test(f)).sort((a, b) => parseInt(a.match(/\d+/)[0]) - parseInt(b.match(/\d+/)[0]));
fs.mkdirSync(P + 'proto-wxml', { recursive: true });
for (const f of files) {
  const html = fs.readFileSync(P + 'proto/' + f, 'utf8');
  const wxml = bodyToWxml(html);
  const outName = f.replace('.html', '.wxml');
  fs.writeFileSync(P + 'proto-wxml/' + outName, wxml);
  const tagCount = (wxml.match(/<(view|text|image|button|input)\b/g) || []).length;
  console.log(outName, 'len=' + wxml.length, 'tags=' + tagCount);
}
