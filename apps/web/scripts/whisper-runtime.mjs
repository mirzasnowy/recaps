import { copyFileSync, mkdirSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';

// Keep the inference runtime out of the initial page bundle and off third-party CDNs.
const pkg = 'node_modules/@huggingface/transformers';
const { version } = JSON.parse(readFileSync(join(pkg, 'package.json'), 'utf8'));
const out = join('public/whisper-core', version);
mkdirSync(out, { recursive: true });
for (const path of ['transformers.min.js', 'ort-wasm-simd-threaded.jsep.mjs']) {
  copyFileSync(join(pkg, 'dist', path), join(out, path));
}
const require = createRequire(import.meta.url);
const wasm = 'ort-wasm-simd-threaded.jsep.wasm';
const binary = require.resolve(`onnxruntime-web/${wasm}`, { paths: [resolve(pkg)] });
copyFileSync(binary, join(out, wasm));
copyFileSync(join(pkg, 'LICENSE'), join(out, 'LICENSE.txt'));
