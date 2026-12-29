const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const crypto = require('node:crypto');
// Rules are precompiled at migration time; the CLI needs only Node.js.

// Load trusted repository modules, preserving their actual import/export semantics.
// The CLI has no personal mini-program storage or runtime cloud-data overrides.
function createDefaultBuildRuntime() {
  const utilsRoot = path.resolve(__dirname, '../../src/utils');
  const modules = new Map();
  const sources = new Map();
  const ruleManifest = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../../compiled/manifest.json'), 'utf8'));
  const context = vm.createContext({
    console,
    uni: { getStorageSync() { return undefined; } }
  });
  function load(name) {
    if (!/^[a-zA-Z0-9]+\.js$/.test(name)) throw new Error(`Unsupported source module: ${name}`);
    if (modules.has(name)) return modules.get(name).exports;
    const filename = path.join(utilsRoot, name);
    const compiledFile = path.resolve(__dirname, '../../compiled', name.replace(/\.js$/, '.cjs'));
    const digest = text => crypto.createHash('sha256').update(text).digest('hex');
    // Git may check the LF rules out as CRLF. Execute only bytes matching the manifest.
    function verified(file, hash) {
      const raw = fs.readFileSync(file, 'utf8');
      if (digest(raw) === hash) return raw;
      const lf = raw.replace(/\r\n/g, '\n');
      if (digest(lf) === hash) return lf;
      throw new Error(`Rule source/compiled mismatch: ${name}; run npm run compile:rules in tools/dps`);
    }
    verified(filename, ruleManifest[name]?.source);
    const code = verified(compiledFile, ruleManifest[name].compiled);
    sources.set(`src/utils/${name}`, ruleManifest[name].source);
    const module = { exports: {} };
    modules.set(name, module);
    const localRequire = request => {
      if (/^\.\/[a-zA-Z0-9]+\.js$/.test(request)) return load(request.slice(2));
      if (!request.startsWith('@/utils/')) throw new Error(`Unexpected dependency: ${request}`);
      return load(request.slice('@/utils/'.length));
    };
    const evaluate = new vm.Script(`(function(require, module, exports) {\n${code}\n})`, { filename }).runInContext(context);
    evaluate(localRequire, module, module.exports);
    return module.exports;
  }
  const content = load('defaultBuildContent.js');
  return {
    ...load('index.js'),
    ...load('buildPreferences.js'),
    ...load('defaultBuildAvatarMeta.js'),
    rotation: load('gcsimRotation.js'),
    // Lazy: ordinary generation does not need the editor/storage dependency graph.
    critOptimizer: () => load('doubleCritRebalance.js'),
    buildPresetContentByAvatarId: content.buildPresetContentByAvatarId,
    sourceHashes: () => Object.fromEntries([...sources.entries()].sort(([a], [b]) => a.localeCompare(b)))
  };
}

module.exports = { createDefaultBuildRuntime };
