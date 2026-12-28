import { copyFileSync, mkdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

// Keep the inference runtime out of the initial page bundle and off third-party CDNs.
const pkg = 'node_modules/@huggingface/transformers';
const { version } = JSON.parse(readFileSync(join(pkg, 'package.json'), 'utf8'));
const out = join('public/whisper-core', version);
mkdirSync(out, { recursive: true });
for (const path of [
  'transformers.min.js',
  'ort-wasm-simd-threaded.jsep.mjs',
  'ort-wasm-simd-threaded.jsep.wasm',
]) {
  copyFileSync(join(pkg, 'dist', path), join(out, path));
}
copyFileSync(join(pkg, 'LICENSE'), join(out, 'LICENSE.txt'));
copyFileSync('node_modules/mpg123-decoder/dist/mpg123-decoder.min.js', join(out, 'mpg123-decoder.min.js'));
