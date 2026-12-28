// One job per worker. The caller terminates it after use to release the WASM heap.

const rate = 16000;

// Automatic language detection runs independently after each nearby pause.
function automaticWindowEnd(samples, from) {
  if (samples.length - from <= 9 * rate) return samples.length;
  const block = rate / 20;
  let quietest = Infinity;
  let end = from + 8 * rate;
  for (let cut = from + 5 * rate; cut <= from + 9 * rate; cut += block) {
    let energy = 0;
    for (let i = cut - block; i < cut + block; i++) energy += samples[i] * samples[i];
    if (energy < quietest) {
      quietest = energy;
      end = cut;
    }
  }
  return end;
}

self.onmessage = async ({ data }) => {
  const { cacheName, model, revision, runtime, samples, language } = data;
  let phase = 'runtime';
  try {
    const cache = await caches.open(cacheName);
    const read = async (file) => {
      const response = await cache.match(runtime + file);
      if (!response) throw new Error('missing runtime');
      return response.arrayBuffer();
    };
    const moduleUrl = async (file) =>
      URL.createObjectURL(new Blob([await read(file)], { type: 'text/javascript' }));
    const { env, pipeline } = await import(await moduleUrl('transformers.min.js'));
    env.allowRemoteModels = false;
    env.allowLocalModels = true;
    env.localModelPath = 'https://huggingface.co/';
    env.useBrowserCache = false;
    env.useCustomCache = true;
    env.customCache = cache;
    env.backends.onnx.wasm.numThreads = 1;
    env.backends.onnx.wasm.proxy = false;
    env.backends.onnx.wasm.wasmPaths = { mjs: await moduleUrl('ort-wasm-simd-threaded.jsep.mjs') };
    env.backends.onnx.wasm.wasmPaths.wasm = URL.createObjectURL(
      new Blob([await read('ort-wasm-simd-threaded.jsep.wasm')], { type: 'application/wasm' }),
    );
    env.backends.onnx.wasm.initTimeout = 45000;
    // Only use the pinned files already in Cache Storage, including optional resources.
    const localFetch = self.fetch.bind(self);
    self.fetch = async (url) =>
      String(url).startsWith('blob:')
        ? localFetch(url)
        : ((await cache.match(url)) ?? new Response(null, { status: 404 }));
    phase = 'model';
    const recognizer = await pipeline('automatic-speech-recognition', model, {
      revision,
      dtype: 'q8',
      device: 'wasm',
      local_files_only: true,
    });
    phase = 'inference';
    const segments = [];
    for (let from = 0; from < samples.length;) {
      const until = language ? Math.min(from + rate * 120, samples.length)
        : automaticWindowEnd(samples, from);
      const part = samples.subarray(from, until);
      self.postMessage({ progress: Math.round((from / samples.length) * 100) });
      const result = await recognizer(part, {
        ...(language ? { language } : {}),
        task: 'transcribe',
        chunk_length_s: 25,
        stride_length_s: 4,
        return_timestamps: true,
      });
      const chunks = (result.chunks ?? []).filter((chunk) => chunk.text?.trim());
      if (!chunks.length && result.text?.trim()) chunks.push({ text: result.text, timestamp: [0, null] });
      for (const chunk of chunks) {
        const text = chunk.text.trim();
        if (!text) continue;
        const duration = part.length / rate;
        const start = Math.min(duration, Math.max(0, chunk.timestamp?.[0] ?? 0));
        const end = Math.min(duration, Math.max(start, chunk.timestamp?.[1] ?? duration));
        if (start >= end) continue;
        segments.push({
          text,
          start_ms: Math.round(from / 16 + start * 1000),
          end_ms: Math.round(from / 16 + end * 1000),
        });
      }
      from = until;
    }
    self.postMessage({ segments });
  } catch {
    self.postMessage({ error: phase });
  }
};
