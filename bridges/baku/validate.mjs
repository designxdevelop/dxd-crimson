// Offline proposal preflight. Never start Baku, open an asset or evaluate input.
import { readFileSync } from 'node:fs';
import { checkBatch } from './scene_spec.js';

try {
  if (process.argv.length !== 3) throw new Error('Usage: node validate.mjs shots.json');
  checkBatch(JSON.parse(readFileSync(process.argv[2], 'utf8')));
} catch (error) {
  console.error('Baku ' + (error instanceof SyntaxError ? 'expected valid JSON.' : error.message));
  process.exitCode = 1;
}
