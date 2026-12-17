// Copies code/*.js into the workflow's Code nodes. Run after editing them: node build.mjs
import fs from 'node:fs';

const file = new URL('./workflow.json', import.meta.url);
const workflow = JSON.parse(fs.readFileSync(file, 'utf8'));
for (const [node, source] of [['Prepare', 'prepare.js'], ['Decide and save', 'decide.js']]) {
  const code = fs.readFileSync(new URL(`./code/${source}`, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
  workflow.nodes.find((n) => n.name === node).parameters.jsCode = code;
}
fs.writeFileSync(file, JSON.stringify(workflow, null, 2) + '\n');
