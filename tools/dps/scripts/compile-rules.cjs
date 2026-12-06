#!/usr/bin/env node
// Optional development step. Running the DPS CLIs uses the committed compiled rules.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const babel = require('@babel/core');
const root = path.resolve(__dirname, '..');
const hashes = {};
fs.mkdirSync(path.join(root, 'compiled'), { recursive: true });
for (const file of fs.readdirSync(path.join(root, 'src/utils')).filter(file => file.endsWith('.js')).sort()) {
  const filename = path.join(root, 'src/utils', file);
  const source = fs.readFileSync(filename, 'utf8');
  const { code } = babel.transformSync(source, {
    filename, babelrc: false, configFile: false, targets: { node: '16' },
    plugins: [require('@babel/plugin-transform-modules-commonjs'), require('@babel/plugin-transform-block-scoping')]
  });
  const output = '// Generated from src/utils/' + file + '; see scripts/compile-rules.cjs.\n' + code + '\n';
  fs.writeFileSync(path.join(root, 'compiled', file.replace(/\.js$/, '.cjs')), output);
  hashes[file] = { source: crypto.createHash('sha256').update(source).digest('hex'), compiled: crypto.createHash('sha256').update(output).digest('hex') };
}
fs.writeFileSync(path.join(root, 'compiled/manifest.json'), JSON.stringify(hashes, null, 2) + '\n');
console.log(`Compiled ${Object.keys(hashes).length} rule modules.`);
