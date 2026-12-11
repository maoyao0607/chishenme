const fs = require('fs');
const crypto = require('crypto');
const P = 'E:/project/chishenmene/AI工作/';
const OUT = 'E:/project/chishenmene/code/miniprogram/src/';
const FACTOR = 750 / 390; // px -> rpx

// ---------- alias for unsafe class names ----------
const safeRe = /^[A-Za-z][A-Za-z0-9_-]*$/;
const rawToSafe = new Map(); // raw -> safe
const safeToRaw = new Map(); // safe -> raw
function sanitize(s) {
  let a = s.replace(/[\[\]\/\.:%#]/g, '_').replace(/[^A-Za-z0-9_-]/g, '_').replace(/_+/g, '_').replace(/_$/, '');
  if (/^[0-9-]/.test(a)) a = 'c' + a;
  return a;
}
function safeName(raw) {
  if (rawToSafe.has(raw)) return rawToSafe.get(raw);
  let safe = raw;
  if (!safeRe.test(raw)) {
    let base = sanitize(raw) || 'c';
    safe = base;
    let n = 2;
    while (safeToRaw.has(safe) && safeToRaw.get(safe) !== raw) { safe = base + '_' + n; n++; }
  }
  rawToSafe.set(raw, safe);
  safeToRaw.set(safe, raw);
  return safe;
}

// ---------- CSS rule parser (stack, handles @media containers) ----------
function parseRules(css) {
  const rules = []; let i = 0, prelude = ''; const stack = [];
  while (i < css.length) {
    const c = css[i];
    if (c === '{') {
      const p = prelude.trim(); prelude = '';
      if (/^@(media|supports|layer|container|font-face|keyframes)/.test(p)) {
        stack.push({ container: true, prelude: p });
      } else {
        let j = i + 1, depth = 1, decls = '';
        while (j < css.length) {
          if (css[j] === '{') depth++;
          else if (css[j] === '}') { depth--; if (depth === 0) break; }
          decls += css[j]; j++;
        }
        const media = stack.filter(s => s.container).map(s => s.prelude).join(' ');
        rules.push({ media, selector: p, decls: decls.trim() });
        i = j;
      }
    } else if (c === '}') { if (stack.length) stack.pop(); prelude = ''; }
    else prelude += c;
    i++;
  }
  return rules;
}

function unescapeSel(s) { return s.replace(/\\(.)/g, '$1'); }
function isSimpleClass(sel) {
  // starts with . and no unescaped space/combinator/colon
  let esc = false;
  for (let k = 0; k < sel.length; k++) {
    const c = sel[k];
    if (esc) { esc = false; continue; }
    if (c === '\\') { esc = true; continue; }
    if (' >+~'.includes(c)) return false;
    if (c === ':' || c === ',') return false;
  }
  return /^\./.test(sel);
}

function convVal(v) {
  v = v.replace(/(-?\d*\.?\d+)rem/g, (m, n) => (parseFloat(n) * 16) + 'px');
  v = v.replace(/(-?\d*\.?\d+)px/g, (m, n) => {
    let x = parseFloat(n) * FACTOR;
    return (Math.round(x * 100) / 100) + 'rpx';
  });
  return v;
}

// ---------- collect CSS ----------
const raw = fs.readFileSync(P + 'assets/_tw_raw.css', 'utf8');
const secs = raw.split('/*=====STYLE=====*/');
const utilSecs = secs.slice(1, 10); // 9 tailwind blocks
const customSecs = [secs[0], ...secs.slice(10)]; // custom styles

const classDefs = new Map(); // safeName -> decls
const dropped = new Set();
function addRules(cssText, fromCustom) {
  for (const rule of parseRules(cssText)) {
    for (let sel of rule.selector.split(',')) {
      sel = sel.trim();
      if (!sel) continue;
      if (!isSimpleClass(sel)) { dropped.add(sel.slice(0, 60)); continue; }
      const rawName = unescapeSel(sel.slice(1).trim());
      if (!rawName || /\s/.test(rawName)) { dropped.add(sel.slice(0, 60)); continue; }
      const safe = safeName(rawName);
      const decls = convVal(rule.decls);
      if (!classDefs.has(safe)) classDefs.set(safe, decls);
      else {
        const merged = classDefs.get(safe) + ';' + decls;
        classDefs.set(safe, merged);
      }
    }
  }
}
utilSecs.forEach(s => addRules(s, false));
customSecs.forEach(s => addRules(s, true));

// de-dup decls inside a class
function dedupeDecls(d) {
  const parts = d.split(';').map(x => x.trim()).filter(Boolean);
  const seen = new Map();
  for (const p of parts) { const idx = p.indexOf(':'); if (idx < 0) continue; seen.set(p.slice(0, idx).trim(), p); }
  return [...seen.values()].join(';');
}

// ---------- extract --tw-* defaults from preflight and put on page ----------
let twVars = '';
{
  const m = utilSecs[0].match(/\{([^{}]*--tw-border-spacing-x[^{}]*)\}/);
  if (m) twVars = m[1];
}
// ---------- base reset + fonts ----------
const base = `page{${twVars}background-color:#FFF8F6;}
view,text,image,input,textarea,button,navigator,scroll-view,swiper,swiper-item,picker{box-sizing:border-box;border-width:0;border-style:solid;border-color:#E5E7EB;}
view,text,input,textarea,button,image,navigator{display:block;}
text{display:inline;}
image{display:block;}
button{background-color:transparent;background-image:none;padding:0;margin:0;font:inherit;color:inherit;line-height:inherit;text-align:inherit;border-radius:0;}
input,textarea{font:inherit;color:inherit;background-color:transparent;}
.page-root{min-height:100vh;}
`;

let cssOut = base;
// sort class names for stable output
const keys = [...classDefs.keys()].sort();
for (const k of keys) {
  cssOut += '.' + k + '{' + dedupeDecls(classDefs.get(k)) + '}\n';
}
fs.writeFileSync(OUT + 'app.wxss', cssOut);
fs.writeFileSync(P + 'assets/_classmap.json', JSON.stringify(Object.fromEntries([...rawToSafe.entries()].filter(([r]) => r !== rawToSafe.get(r))), null, 0));

// report
console.log('classDefs:', classDefs.size, 'sortKeys sample:', keys.slice(0, 8));
console.log('unsafe renames:', [...rawToSafe.entries()].filter(([r, s]) => r !== s).length);
console.log('dropped selector count:', dropped.size);
console.log('dropped sample:', [...dropped].slice(0, 40));
console.log('app.wxss bytes:', cssOut.length);
