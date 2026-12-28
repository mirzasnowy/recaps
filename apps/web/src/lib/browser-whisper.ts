import type { PrivateSegment } from './private';

const revision = 'ff4177021cc41f7db950912b73ea4fdf7d01d8e7';
const model = 'onnx-community/whisper-tiny';
const runtime = '/whisper-core/3.8.1/';
const root = 'https://huggingface.co/' + model + '/resolve/' + revision + '/';
const cacheName = 'whisper-local-v1-' + revision;
const files = [
  '/whisper-worker.mjs?v=9',
  runtime + 'mpg123-decoder.min.js',
  ...['transformers.min.js', 'ort-wasm-simd-threaded.jsep.mjs', 'ort-wasm-simd-threaded.jsep.wasm'].map(
    (name) => runtime + name,
  ),
  ...[
    'config.json',
    'generation_config.json',
    'preprocessor_config.json',
    'tokenizer.json',
    'tokenizer_config.json',
    'onnx/encoder_model_quantized.onnx',
    'onnx/decoder_model_merged_quantized.onnx',
  ].map((name) => root + name),
];

export function canUseWhisper() {
  return (
    window.isSecureContext &&
    'caches' in window &&
    typeof Worker !== 'undefined' &&
    typeof WebAssembly !== 'undefined' &&
    typeof OfflineAudioContext !== 'undefined'
  );
}

export async function installed() {
  if (!canUseWhisper()) return false;
  const cache = await caches.open(cacheName);
  const urls = new Set((await cache.keys()).map((key) => key.url));
  return files.every((file) => urls.has(new URL(file, location.origin).href));
}

export async function removeWhisper() {
  await caches.delete(cacheName);
}

export async function downloadWhisper(signal: AbortSignal, progress: (percent: number) => void) {
  const cache = await caches.open(cacheName);
  let received = 0;
  for (const file of files) {
    signal.throwIfAborted();
    const existing = await cache.match(file);
    if (existing) {
      received += Number(existing.headers.get('content-length') || 0);
      continue;
    }
    const response = await fetch(file, {
      signal,
      credentials: 'omit',
      referrerPolicy: 'no-referrer',
      cache: 'no-store',
    });
    if (!response.ok || !response.body) throw new Error('download');
    const reader = response.body.getReader();
    const parts: ArrayBuffer[] = [];
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      received += value.byteLength;
      if (received > 75000000) throw new Error('size');
      parts.push(value.slice().buffer);
      progress(Math.min(99, Math.floor(received / 660000)));
    }
    const blob = new Blob(parts);
    if (!blob.size) throw new Error('empty');
    await cache.put(file, new Response(blob, { headers: { 'content-length': String(blob.size) } }));
  }
  if (!(await installed())) throw new Error('cache');
  progress(100);
}

async function readRecording(blob: Blob): Promise<ArrayBuffer> {
  try {
    return await blob.arrayBuffer();
  } catch {
    // WebKit can fail to read a restored File through Blob.arrayBuffer().
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result as ArrayBuffer);
      reader.onerror = () => reject(new Error('Rekaman tidak bisa dibaca dari penyimpanan perangkat. Pilih kembali file aslinya.'));
      reader.readAsArrayBuffer(blob);
    });
  }
}

function isMp3(buffer: ArrayBuffer) {
  const [a, b, c] = new Uint8Array(buffer, 0, Math.min(buffer.byteLength, 3));
  return (a === 0x49 && b === 0x44 && c === 0x33) || (a === 0xff && (b & 0xe0) === 0xe0);
}

async function decodeRecording(
  blob: Blob,
): Promise<{ mp3: ArrayBuffer } | { samples: Float32Array<ArrayBuffer> }> {
  const bytes = await readRecording(blob);
  if (!bytes.byteLength) throw new Error('Rekaman ini tidak berisi audio.');
  // Safari sometimes rejects an MP3 that another browser can decode. Try the
  // local MP3 decoder first for short clips, with no browser audio dependency.
  if (bytes.byteLength <= 12_000_000 && isMp3(bytes)) return { mp3: bytes };

  let decoded: AudioBuffer;
  try {
    decoded = await new OfflineAudioContext(1, 1, 16000).decodeAudioData(bytes);
  } catch {
    throw new Error('Browser tidak bisa membaca audio ini. Coba file WAV atau MP3 yang lebih pendek.');
  }
  if (!decoded.length) throw new Error('Rekaman ini tidak berisi audio.');
  if (decoded.duration > 30 * 60) {
    throw new Error('Transkripsi di perangkat mendukung hingga 30 menit per file. Bagi rekaman menjadi beberapa bagian.');
  }
  const samples = decoded.getChannelData(0).slice();
  for (let ch = 1; ch < decoded.numberOfChannels; ch++) {
    const values = decoded.getChannelData(ch);
    for (let i = 0; i < samples.length; i++) samples[i] += values[i];
  }
  if (decoded.numberOfChannels > 1)
    for (let i = 0; i < samples.length; i++) samples[i] /= decoded.numberOfChannels;
  return { samples };
}

export async function recognizeHere(
  blob: Blob,
  language: string,
  signal: AbortSignal,
  status: (text: string) => void,
  startSample: number,
  checkpoint: (segments: PrivateSegment[], processedSamples: number) => Promise<void>,
): Promise<number> {
  if (!(await installed())) throw new Error('Unduh Whisper di Atur AI dulu. Rekaman tetap di perangkat ini.');
  const cache = await caches.open(cacheName);
  const script = await cache.match(files[0]);
  if (!script) throw new Error('Buka Atur AI dan unduh ulang Whisper.');
  signal.throwIfAborted();
  status('Menyiapkan audio…');
  const audio = await decodeRecording(blob);
  const url = URL.createObjectURL(new Blob([await script.arrayBuffer()], { type: 'text/javascript' }));
  let worker: Worker | undefined;
  let timer: number | undefined;
  status('Memuat Whisper dari perangkat…');
  try {
    signal.throwIfAborted();
    worker = new Worker(url, { type: 'module', name: 'Whisper' });
    const job = worker;
    return await new Promise<number>((resolve, reject) => {
      let saved = Promise.resolve();
      const valid = (input: unknown): PrivateSegment[] => Array.isArray(input)
        ? input.filter((segment: PrivateSegment) =>
          typeof segment?.text === 'string' && !!segment.text.trim() &&
          Number.isFinite(segment.start_ms) && Number.isFinite(segment.end_ms) &&
          segment.start_ms >= 0 && segment.end_ms > segment.start_ms)
        : [];
      const failed = () =>
        reject(
          new Error(
            'Whisper belum bisa berjalan. Tutup tab lain atau coba di laptop. Rekaman tetap tersimpan.',
          ),
        );
      const watchdog = () => {
        window.clearTimeout(timer);
        timer = window.setTimeout(failed, 5 * 60 * 1000);
      };
      watchdog();
      job.onerror = failed;
      job.onmessageerror = failed;
      signal.addEventListener('abort', () => reject(signal.reason), { once: true });
      job.onmessage = ({ data }) => {
        watchdog();
        if (data.checkpoint) {
          const { segments, processedSamples } = data.checkpoint;
          saved = saved.then(() => checkpoint(valid(segments), processedSamples));
          void saved.catch(reject);
          return;
        }
        if (data.error === 'audio') {
          return reject(new Error(
            'MP3 tidak bisa dibaca di perangkat ini. Pastikan rekaman bisa diputar, atau coba salinan WAV. Rekaman tetap tersimpan.',
          ));
        }
        if (data.error === 'silence') {
          return reject(new Error(
            'Tidak ada suara yang terbaca. Periksa volume rekaman atau gunakan file lain. Rekaman masih tersimpan.',
          ));
        }
        if (data.error === 'inference') {
          return reject(new Error(
            'Whisper gagal mengenali audio. Pilih bahasa yang sesuai, coba klip yang lebih pendek, atau tambahkan teks manual. Rekaman masih tersimpan.',
          ));
        }
        if (data.error) return failed();
        if (data.progress != null)
          return status('Membuat transkrip di perangkat…' + (data.progress ? ' ' + data.progress + '%' : ''));
        if (Number.isInteger(data.processedSamples)) {
          void saved.then(() => resolve(data.processedSamples), reject);
        }
      };
      const buffer = 'mp3' in audio ? audio.mp3 : audio.samples.buffer;
      job.postMessage(
        { ...audio, language, startSample, model, revision, runtime: new URL(runtime, location.origin).href, cacheName },
        [buffer],
      );
    });
  } finally {
    window.clearTimeout(timer);
    worker?.terminate();
    URL.revokeObjectURL(url);
  }
}
