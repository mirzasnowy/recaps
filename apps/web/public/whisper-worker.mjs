// One job per worker. The caller terminates it after use to release the WASM heap.

async function detectLanguage(recognizer, samples, LogitsProcessorList, shortlist) {
  // Transformers.js 3.8.1 chooses English when language is omitted. Score the
  // pinned Whisper model's language tokens after only its start token instead.
  const model = recognizer.model;
  const config = model.generation_config;
  const candidates = Object.entries(config.lang_to_id)
    .filter(([label]) => !shortlist || shortlist.has(label));
  const { input_features } = await recognizer.processor(samples);
  const processors = new LogitsProcessorList();
  let detected;
  processors.push((_, logits) => {
    let best = -Infinity;
    let selected;
    for (const [label, id] of candidates) {
      if (logits.data[id] > best) {
        best = logits.data[id];
        detected = label.slice(2, -2);
        selected = id;
      }
    }
    if (selected === undefined) throw new Error('Language scores unavailable');
    logits.data.fill(-Infinity);
    logits.data[selected] = 0;
    return logits;
  });
  await model.generate({
    inputs: input_features,
    decoder_input_ids: [config.decoder_start_token_id],
    logits_processor: processors,
    max_new_tokens: 1,
    do_sample: false,
    return_timestamps: false,
  });
  if (!detected) throw new Error('Language detection unavailable');
  return detected;
}


const rate = 16000;

// Automatic language detection runs independently after each nearby pause.
function automaticWindowEnd(samples, from) {
  const max = Math.min(from + 10 * rate, samples.length);
  const block = rate / 50;
  const minimum = from + 3 * rate;
  if (max - from <= 5 * rate) return max;

  // Prefer the middle of a sustained pause and keep a small tail from both voices.
  let silenceStart = null;
  for (let i = from; i + block <= max; i += block) {
    let power = 0;
    for (let j = i; j < i + block; j++) power += samples[j] * samples[j];
    if (power / block < 0.000075) {
      silenceStart ??= i;
      continue;
    }
    if (silenceStart !== null && i - silenceStart >= 0.22 * rate &&
        i >= minimum && samples.length - i >= rate) {
      return Math.max(minimum, Math.round((i + silenceStart) / 2));
    }
    silenceStart = null;
  }
  return max;
}

self.onmessage = async ({ data }) => {
  const { cacheName, model, revision, runtime, samples, language } = data;
  const mixed = language === 'id-en';
  const fixedLanguage = mixed ? '' : language;
  const shortlist = mixed ? new Set(['<|id|>', '<|en|>']) : undefined;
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
    const { env, pipeline, LogitsProcessorList } = await import(await moduleUrl('transformers.min.js'));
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
    let retriesLeft = 3;
    for (let from = 0; from < samples.length;) {
      const until = fixedLanguage ? Math.min(from + rate * 120, samples.length)
        : automaticWindowEnd(samples, from);
      const startSample = from;
      const part = samples.subarray(from, until);
      from = until;
      self.postMessage({ progress: Math.round((startSample / samples.length) * 100) });
      if (!part.some((sample) => Math.abs(sample) > 0.001)) continue;
      const selected = fixedLanguage ||
        await detectLanguage(recognizer, part, LogitsProcessorList, shortlist);
      const options = {
        language: selected,
        task: 'transcribe',
        // Limit repeated hallucinations on short clips and silence.
        no_repeat_ngram_size: 3,
        ...(!fixedLanguage && { max_new_tokens: Math.ceil(part.length / rate * 8) + 10 }),
        chunk_length_s: 25,
        stride_length_s: 4,
        return_timestamps: true,
      };
      const result = await recognizer(part, options);
      const duration = part.length / rate;
      const entries = [];
      for (const chunk of result.chunks ?? []) {
        const text = chunk.text?.trim();
        const start = Math.min(duration, Math.max(0, chunk.timestamp?.[0] ?? 0));
        const end = Math.min(duration, Math.max(start, chunk.timestamp?.[1] ?? duration));
        if (text && Number.isFinite(start) && Number.isFinite(end) && start < end) {
          entries.push({ text, start, end });
        }
      }
      if (!entries.length) {
        let text = result.text?.trim();
        if (!text && retriesLeft > 0 && duration <= 30) {
          retriesLeft--;
          const retry = await recognizer(part, { ...options, return_timestamps: false });
          text = retry.text?.trim();
        }
        // The decoder can produce text with no usable timestamps. Keep the real
        // bounds of the source window in that case.
        if (text) entries.push({ text, start: 0, end: duration });
      }
      const checkpoint = [];
      for (const { text, start, end } of entries) {
        const startMs = Math.round(startSample / 16 + start * 1000);
        const endMs = Math.round(startSample / 16 + end * 1000);
        if (endMs > startMs) checkpoint.push({ text, start_ms: startMs, end_ms: endMs });
      }
      if (checkpoint.length) {
        segments.push(...checkpoint);
        self.postMessage({ checkpoint });
      }
    }
    self.postMessage({ segments });
  } catch {
    self.postMessage({ error: phase });
  }
};
