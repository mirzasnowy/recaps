import baseGraphs from './whisper-base-mobile.json';
import mobileGraphs from './whisper-mobile.json';
import type { PrivateSegment } from './private';

export type WhisperSize = 'tiny' | 'base';

const runtime = '/whisper-core/3.8.1/';
function assets(size: WhisperSize) {
  const revision = size === 'base'
    ? '27a07b4b52b3a4c5886134bb4320e93e1a4bbc7c'
    : 'ff4177021cc41f7db950912b73ea4fdf7d01d8e7';
  const model = size === 'base' ? 'onnx-community/whisper-base' : 'onnx-community/whisper-tiny';
  const root = 'https://huggingface.co/' + model + '/resolve/' + revision + '/';
  const cacheName = 'whisper-local-v1-' + revision;
  const files = [
    '/whisper-worker.mjs?v=13',
    runtime + 'mpg123-decoder.min.js',
    ...['transformers.min.js', 'ort-wasm-simd-threaded.mjs', 'ort-wasm-simd-threaded.wasm'].map(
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
  return { revision, model, root, cacheName, files };
}

export function canUseWhisper() {
  return (
    window.isSecureContext &&
    'caches' in window &&
    typeof Worker !== 'undefined' &&
    typeof WebAssembly !== 'undefined'
  );
}

export async function installed(size: WhisperSize = 'tiny') {
  const { cacheName, files } = assets(size);
  if (!canUseWhisper() || !(await caches.has(cacheName))) return false;
  const cache = await caches.open(cacheName);
  const urls = new Set((await cache.keys()).map((key) => key.url));
  const missing = files.filter((file) => !urls.has(new URL(file, location.origin).href));
  if (!missing.length) return true;
  // An app update can change the worker without changing the installed model.
  if (missing.length !== 1 || missing[0] !== files[0] || !navigator.onLine) return false;
  try {
    const response = await fetch(files[0], {
      credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store',
      signal: AbortSignal.timeout(10000),
    });
    if (!response.ok || !response.headers.get('content-type')?.includes('javascript')) return false;
    await cache.put(files[0], response);
    return true;
  } catch {
    return false;
  }
}

export async function hasWhisperWeights(size: WhisperSize = 'tiny') {
  const { root, cacheName, files } = assets(size);
  if (!(await caches.has(cacheName))) return false;
  const cache = await caches.open(cacheName);
  const keys = new Set((await cache.keys()).map((key) => key.url));
  return files.filter((file) => file.startsWith(root)).every((file) => keys.has(file));
}

export async function removeWhisper(size: WhisperSize = 'tiny') {
  await caches.delete(assets(size).cacheName);
}

export async function downloadWhisper(signal: AbortSignal, progress: (percent: number) => void, size: WhisperSize = 'tiny') {
  const { cacheName, files, root } = assets(size);
  const expected = size === 'base' ? 93000000 : 56000000;
  const cache = await caches.open(cacheName);
  let received = 0;
  for (const file of files) {
    signal.throwIfAborted();
    let existing = await cache.match(file);
    // Reuse identical engine files across models. Each cache stays removable on its own.
    if (!existing && !file.startsWith(root)) {
      const sibling = assets(size === 'base' ? 'tiny' : 'base');
      existing = await caches.match(file, { cacheName: sibling.cacheName });
      if (existing) await cache.put(file, existing);
    }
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
      if (received > expected + 19000000) throw new Error('size');
      parts.push(value.slice().buffer);
      progress(Math.min(99, Math.floor(received * 100 / expected)));
    }
    const blob = new Blob(parts);
    if (!blob.size) throw new Error('empty');
    await cache.put(file, new Response(blob, { headers: { 'content-length': String(blob.size) } }));
  }
  if (!(await installed(size))) throw new Error('cache');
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

type AudioInput = { mp3: ArrayBuffer } | { samples: Float32Array<ArrayBuffer> };

async function decodeRecording(blob: Blob): Promise<AudioInput> {
  const bytes = await readRecording(blob);
  if (!bytes.byteLength) throw new Error('Rekaman ini tidak berisi audio.');
  // Safari sometimes rejects an MP3 that another browser can decode. Try the
  // local MP3 decoder first for short clips, with no browser audio dependency.
  if (bytes.byteLength <= 12_000_000 && isMp3(bytes)) return { mp3: bytes };

  if (typeof OfflineAudioContext === 'undefined') {
    throw new Error('Browser ini hanya mendukung MP3 hingga 12 MB.');
  }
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

async function digest(bytes: ArrayBuffer) {
  const hash = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, '0')).join('');
}

// scripts/whisper-mobile.py derives these small edits from the pinned ONNX graphs.
// Verify both ends. The original files in Cache Storage are never overwritten.
async function phoneModels(cache: Cache, signal: AbortSignal, size: WhisperSize) {
  const { root } = assets(size);
  const models: Record<string, ArrayBuffer> = {};
  for (const [name, plan] of Object.entries(size === 'base' ? baseGraphs : mobileGraphs)) {
    signal.throwIfAborted();
    const url = root + 'onnx/' + name;

    const source = await (await cache.match(url))?.arrayBuffer();
    if (!source || await digest(source) !== plan.input) {
      throw new Error('Model lokal rusak. Hapus dan unduh ulang Whisper di Atur AI.');
    }
    signal.throwIfAborted();
    // The phone graphs are smaller. Compact removals first, then expand inserts
    // backwards so no unread ranges get overwritten. No second full model Blob.
    const bytes = new Uint8Array(source);
    const inserts: [number, Uint8Array][] = [];
    let read = 0;
    let write = 0;
    for (const [at, remove, insert] of plan.edits as [number, number, string][]) {
      bytes.copyWithin(write, read, at);
      write += at - read;
      inserts.push([write, Uint8Array.from(atob(insert), (ch) => ch.charCodeAt(0))]);
      read = at + remove;
    }
    bytes.copyWithin(write, read);
    read = write + bytes.length - read;
    const length = read + inserts.reduce((total, [, part]) => total + part.length, 0);
    if (length > bytes.length) throw new Error('Model HP tidak cocok. Perbarui Whisper.');
    write = length;
    for (const [at, part] of inserts.reverse()) {
      write -= read - at;
      bytes.copyWithin(write, at, read);
      write -= part.length;
      bytes.set(part, write);
      read = at;
    }
    const graph = typeof source.transferToFixedLength === 'function'
      ? source.transferToFixedLength(length) : source.slice(0, length);
    if (await digest(graph) !== plan.output) {
      throw new Error('Model HP tidak cocok. Perbarui Whisper.');
    }
    models[url] = graph;
  }
  return models;
}

export async function recognizeHere(
  blob: Blob,
  language: string,
  signal: AbortSignal,
  status: (text: string) => void,
  startSample: number,
  checkpoint: (segments: PrivateSegment[], processedSamples: number) => Promise<void>,
  size: WhisperSize = 'tiny',
): Promise<number> {
  const { cacheName, files, revision, model } = assets(size);
  if (!(await installed(size))) throw new Error('Siapkan Whisper untuk melanjutkan.');
  const cache = await caches.open(cacheName);
  const script = await cache.match(files[0]);
  if (!script) throw new Error('Perbarui Whisper untuk melanjutkan.');
  signal.throwIfAborted();
  const mobile = navigator.maxTouchPoints > 0 || window.matchMedia('(max-width: 760px)').matches;
  status('Menyiapkan model…');
  const graphs = mobile ? await phoneModels(cache, signal, size) : undefined;
  signal.throwIfAborted();
  status('Membaca audio…');
  const audio = await decodeRecording(blob);
  const url = URL.createObjectURL(new Blob([await script.text()], { type: 'text/javascript' }));
  let job: Worker | undefined;
  let timer: number | undefined;
  let onAbort: (() => void) | undefined;
  try {
    signal.throwIfAborted();
    const worker = new Worker(url, { type: 'module', name: 'Whisper' });
    job = worker;
    return await new Promise<number>((resolve, reject) => {
      let saved = startSample;
      let phase = 'membaca audio';
      const fail = (message: string) => reject(new Error(message));
      const watchdog = () => {
        window.clearTimeout(timer);
        timer = window.setTimeout(() => fail('Whisper terlalu lama saat ' + phase + '. Coba lanjutkan.'), 120000);
      };
      watchdog();
      worker.onerror = () => fail('Whisper terhenti saat ' + phase + '. Coba lanjutkan.');
      worker.onmessageerror = () => fail('Hasil Whisper tidak terbaca. Coba lanjutkan.');
      onAbort = () => reject(signal.reason);
      signal.addEventListener('abort', onAbort, { once: true });
      worker.onmessage = async ({ data }) => {
        if (signal.aborted) return;
        watchdog();
        if (data.error) {
          switch (data.error) {
            case 'audio': return fail('MP3 tidak terbaca. Coba salinan WAV.');
            case 'silence': return fail('Tidak ada suara yang terbaca. Periksa rekaman.');
            case 'runtime': return fail('Mesin Whisper gagal dimuat. Perbarui Whisper di Atur AI.');
            case 'memory': return fail(size === 'base' ? 'Memori tidak cukup untuk Base. Pilih Tiny.' : 'Memori tidak cukup. Tutup tab lain.');
            case 'config': return fail('Berkas model rusak. Unduh ulang di Atur AI.');
            case 'model': return fail(size === 'base' ? 'Base gagal dimulai. Coba Tiny untuk rekaman ini.' : 'Tiny gagal dimulai. Perbarui di Atur AI.');
            default: return fail('Whisper gagal mengenali audio. Coba lanjutkan.');
          }
        }
        const progress = () => {
          const percent = Math.min(99, Math.floor(saved / data.totalSamples * 100));
          return percent > 0 ? percent + '%' : Math.floor(saved / 16000) + ' detik';
        };
        if (data.checkpoint) {
          const { segments, processedSamples } = data.checkpoint;
          const valid = (s: PrivateSegment) =>
            typeof s?.text === 'string' && s.text.trim() &&
            Number.isFinite(s.start_ms) && Number.isFinite(s.end_ms) &&
            s.start_ms >= 0 && s.end_ms > s.start_ms;
          if (!Array.isArray(segments) || !segments.every(valid) || !Number.isInteger(processedSamples) ||
              !Number.isInteger(data.totalSamples) || processedSamples <= saved || processedSamples > data.totalSamples) {
            return fail('Posisi transkripsi tidak valid. Coba lanjutkan.');
          }
          try {
            phase = 'menyimpan hasil';
            await checkpoint(segments, processedSamples);
            if (signal.aborted) return;
            saved = processedSamples;
            status(saved === data.totalSamples ? 'Menyelesaikan…' : 'Transkripsi ' + progress());
            worker.postMessage({ saved });
          } catch (err) {
            reject(err);
          }
        } else if (data.phase) {
          if (data.phase === 'runtime') phase = 'memulai Whisper';
          if (data.phase === 'model') phase = 'memuat model';
          if (data.phase === 'listening') phase = 'mengenali suara';
          if (data.phase === 'writing') phase = 'menulis teks';
          const step = phase[0].toUpperCase() + phase.slice(1);
          status(step + (saved > 0 && data.totalSamples ? ' ' + progress() : '…'));
        } else if (data.processedSamples === saved) {
          resolve(saved);
        }
      };
      const buffer = 'mp3' in audio ? audio.mp3 : audio.samples.buffer;
      worker.postMessage({
        ...audio, language, startSample, model, revision, graphs,
        runtime: new URL(runtime, location.origin).href, cacheName,
      }, [buffer, ...Object.values(graphs ?? {})]);
    });
  } finally {
    window.clearTimeout(timer);
    if (onAbort) signal.removeEventListener('abort', onAbort);
    job?.terminate();
    URL.revokeObjectURL(url);
  }
}
