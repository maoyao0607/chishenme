import { execFileSync } from 'node:child_process';
import { cpSync, existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const environment = process.env.MINIPROGRAM_ENV || 'local';
if (!['local', 'trial', 'production'].includes(environment)) {
  throw new Error('MINIPROGRAM_ENV must be local, trial or production');
}

const apiBaseUrl = process.env.MINIPROGRAM_API_BASE_URL ||
  (environment === 'local' ? 'http://127.0.0.1:8000' : '');
const apiOrigin = new URL(apiBaseUrl);
const protocols = environment === 'local' ? ['http:', 'https:'] : ['https:'];
if (!protocols.includes(apiOrigin.protocol) ||
    apiOrigin.username || apiOrigin.password ||
    apiOrigin.pathname !== '/' || apiOrigin.search || apiOrigin.hash) {
  throw new Error('MINIPROGRAM_API_BASE_URL must be an API origin (HTTPS for trial and production)');
}

const manifest = JSON.parse(readFileSync('src/app.json', 'utf8'));
for (const page of manifest.pages) {
  for (const extension of ['ts', 'json', 'wxml']) {
    const file = join('src', `${page}.${extension}`);
    if (!existsSync(file)) throw new Error(`Missing page file: ${file}`);
  }
  const configPath = join('src', `${page}.json`);
  try {
    JSON.parse(readFileSync(configPath, 'utf8'));
  } catch (error) {
    throw new Error(`Invalid page JSON: ${configPath}`, { cause: error });
  }
}

execFileSync(process.execPath, ['node_modules/typescript/bin/tsc'], { stdio: 'inherit' });

function copyAssets(source, destination) {
  for (const entry of readdirSync(source, { withFileTypes: true })) {
    const from = join(source, entry.name);
    const to = join(destination, entry.name);
    if (entry.isDirectory()) {
      copyAssets(from, to);
    } else if (/\.(json|wxml|wxss)$/.test(entry.name)) {
      cpSync(from, to);
    }
  }
}

copyAssets('src', 'dist');
const publicConfig = {
  environment,
  apiBaseUrl: apiOrigin.origin
};
writeFileSync('dist/config.js', `module.exports = ${JSON.stringify(publicConfig)};\n`);
