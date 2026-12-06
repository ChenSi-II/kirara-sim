#!/usr/bin/env node
// Read-only index; never loads historical run.cjs files or contacts the server.
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../../../reports/gcsim-history');
function visit(directory) {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true }).sort((a,b)=>a.name.localeCompare(b.name))) {
    const filename = path.join(directory, entry.name);
    if (entry.isDirectory()) visit(filename);
    else if (entry.name === 'summary.json') {
      const item = JSON.parse(fs.readFileSync(filename, 'utf8'));
      if (typeof item.meanDps !== 'number') continue;
      console.log(JSON.stringify({ experiment: path.relative(root, directory), team: (item.characters || []).map(c=>c.character), medianDps: item.statistics?.q2 ?? null, meanDps: item.meanDps, iterations: item.iterations, durationSeconds: item.durationSeconds, simulatorVersion: item.simulatorVersion }));
    }
  }
}
visit(root);
