import { copyFileSync, mkdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

// Keep the inference runtime out of the initial page bundle and off third-party CDNs.
const pkg = 'node_modules/@huggingface/transformers';
const { version } = JSON.parse(readFileSync(join(pkg, 'package.json'), 'utf8'));
const out = join('public/whisper-core', version);
mkdirSync(out, { recursive: true });
copyFileSync(join(pkg, 'dist', 'transformers.min.js'), join(out, 'transformers.min.js'));
// CPU-only Whisper does not need the larger JSEP (GPU) runtime.
for (const ext of ['mjs', 'wasm']) {
  const name = 'ort-wasm-simd-threaded.' + ext;
  copyFileSync(join('node_modules/onnxruntime-web/dist', name), join(out, name));
}
copyFileSync(join(pkg, 'LICENSE'), join(out, 'LICENSE.txt'));
copyFileSync('node_modules/mpg123-decoder/dist/mpg123-decoder.min.js', join(out, 'mpg123-decoder.min.js'));
