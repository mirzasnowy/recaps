// A single worker owns the model for the recording. Wait for the durable
// checkpoint before scheduling another window, including after a silent part.
function savedWindow(checkpoint, totalSamples) {
  return new Promise((resolve) => {
    self.onmessage = ({ data }) => {
      if (data.saved === checkpoint.processedSamples) resolve();
    };
    self.postMessage({ checkpoint, totalSamples });
  });
}

async function detectLanguage(model, features, encoded, LogitsProcessorList, shortlist) {
  // Transformers.js 3.8.1 chooses English when language is omitted. Score the
  // pinned Whisper model's language tokens after only its start token instead.
  const config = model.generation_config;
  const candidates = Object.entries(config.lang_to_id)
    .filter(([label]) => !shortlist || shortlist.has(label));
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
    inputs: features,
    ...encoded,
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

function resampleMono(samples, sourceRate) {
  const ratio = sourceRate / rate;
  const output = new Float32Array(Math.floor(samples.length / ratio));
  // Low-pass during downsampling so frequencies above the new Nyquist limit
  // do not fold back into Whisper's speech band.
  const cutoff = Math.min(1, 1 / ratio);
  const radius = 12;
  const kernels = Array.from({ length: 32 }, (_, phase) => {
    const weights = Array.from({ length: 2 * radius }, (_, i) => {
      const distance = i - radius + 1 - phase / 32;
      const angle = Math.PI * distance * cutoff;
      const sinc = angle ? Math.sin(angle) / angle : 1;
      return sinc * (0.5 + 0.5 * Math.cos(Math.PI * distance / radius));
    });
    const sum = weights.reduce((total, weight) => total + weight, 0);
    return weights.map((weight) => weight / sum);
  });
  for (let i = 0; i < output.length; i++) {
    const position = i * ratio;
    const source = Math.floor(position);
    const weights = kernels[Math.floor((position - source) * kernels.length)];
    let sample = 0;
    for (let j = 0; j < weights.length; j++) {
      sample += (samples[source + j - radius + 1] ?? 0) * weights[j];
    }
    output[i] = sample;
  }
  return output;
}

async function decodeMp3(cache, runtime, bytes) {
  const response = await cache.match(runtime + 'mpg123-decoder.min.js');
  if (!response) throw new Error('missing mp3 decoder');
  const url = URL.createObjectURL(new Blob([await response.blob()], { type: 'text/javascript' }));
  let decoder;
  try {
    await import(url);
    decoder = new self['mpg123-decoder'].MPEGDecoder();
    await decoder.ready;
    const input = new Uint8Array(bytes);
    const parts = [];
    let length = 0;
    let sampleRate = 0;
    for (let pos = 0; pos < input.length; pos += 65536) {
      const result = decoder.decode(input.subarray(pos, pos + 65536));
      if (!result.samplesDecoded) continue;
      if (sampleRate && sampleRate !== result.sampleRate) throw new Error('sample rate changed');
      sampleRate = result.sampleRate;
      length += result.samplesDecoded;
      if (length > 30 * 60 * sampleRate) throw new Error('mp3 too long');
      const [first, second] = result.channelData;
      if (second) for (let i = 0; i < first.length; i++) first[i] = (first[i] + second[i]) / 2;
      parts.push(first);
    }
    if (!length || !sampleRate) throw new Error('empty mp3');
    const mono = new Float32Array(length);
    let written = 0;
    for (const part of parts) {
      mono.set(part, written);
      written += part.length;
    }
    if (sampleRate === rate) return mono;
    return resampleMono(mono, sampleRate);
  } finally {
    decoder?.free();
    URL.revokeObjectURL(url);
  }
}

async function decodeWindow(recognizer, model, features, encoded, options, duration) {
  // Whisper accepts previous text before its start token. Keep the English
  // meeting context out of the audio transcript and timestamp decoder.
  const { context, ...generation } = options;
  const prefix = context ? [model.generation_config.prev_sot_token_id, ...context] : [];
  if (prefix.length) {
    const config = model.generation_config;
    generation.decoder_input_ids = [
      ...prefix, config.decoder_start_token_id, config.lang_to_id['<|en|>'], config.task_to_id.transcribe,
    ];
    if (!options.return_timestamps) generation.decoder_input_ids.push(config.no_timestamps_token_id);
  }
  const tokens = await model.generate({ inputs: features, ...encoded, ...generation });
  // Follow the pinned Transformers.js Whisper pipeline's timestamp decoding.
  const timePrecision = recognizer.processor.feature_extractor.config.chunk_length / model.config.max_source_positions;
  const [text, extra] = recognizer.tokenizer._decode_asr(
    [{ tokens: tokens.tolist()[0].slice(prefix.length), stride: [duration, 0, 0] }],
    { time_precision: timePrecision, return_timestamps: options.return_timestamps, force_full_sequences: false },
  );
  return { text, ...extra };
}

// Automatic language detection runs independently after each nearby pause.
function automaticWindowEnd(samples, from, accurate) {
  // Base needs longer phrases. Don't leave a short isolated tail for the
  // detector to guess a new language from, or cut a phrase on a brief breath.
  const remaining = samples.length - from;
  const max = accurate && remaining <= 13 * rate ? samples.length : Math.min(from + 10 * rate, samples.length);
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
    if (silenceStart !== null && i - silenceStart >= (accurate ? 0.46 : 0.22) * rate &&
        i >= minimum && samples.length - i >= (accurate ? 2 : 1) * rate) {
      return Math.max(minimum, Math.round((i + silenceStart) / 2));
    }
    silenceStart = null;
  }
  return max;
}

self.onmessage = async ({ data }) => {
  const { cacheName, model, revision, runtime, language, startSample = 0 } = data;
  const mobile = !!data.graphs;
  const mixed = language === 'id-en';
  const fixedLanguage = mixed ? '' : language;
  const shortlist = mixed ? new Set(['<|id|>', '<|en|>']) : undefined;
  let phase = 'runtime';
  try {
    const cache = await caches.open(cacheName);
    phase = 'audio';
    const samples = data.mp3 ? await decodeMp3(cache, runtime, data.mp3) : data.samples;
    if (!samples || !samples.some((sample) => Math.abs(sample) > 0.001)) {
      self.postMessage({ error: 'silence' });
      return;
    }
    if (startSample >= samples.length) {
      self.postMessage({ processedSamples: samples.length });
      return;
    }
    phase = 'runtime';
    self.postMessage({ phase, processed: startSample, totalSamples: samples.length });
    const read = async (file) => {
      const response = await cache.match(runtime + file);
      if (!response) throw new Error('missing runtime');
      return response.blob();
    };
    const moduleUrl = async (file) =>
      URL.createObjectURL(new Blob([await read(file)], { type: 'text/javascript' }));
    const { env, pipeline, LogitsProcessorList } = await import(await moduleUrl('transformers.min.js'));
    env.allowRemoteModels = false;
    env.allowLocalModels = true;
    env.localModelPath = 'https://huggingface.co/';
    env.useBrowserCache = false;
    env.useCustomCache = true;
    env.customCache = mobile ? {
      async match(key) {
        const url = typeof key === 'string' ? key : key.url ?? String(key);
        const graph = data.graphs[url];
        if (!graph) return cache.match(key);
        // Transformers.js 3.8.1 reads cached weights using arrayBuffer() with
        // no progress callback. Hand it the verified buffer once, directly.
        return {
          status: 200,
          async arrayBuffer() {
            delete data.graphs[url];
            return graph;
          },
        };
      },
      put: (...args) => cache.put(...args),
    } : cache;
    env.backends.onnx.wasm.numThreads = 1;
    env.backends.onnx.wasm.proxy = false;
    env.backends.onnx.wasm.wasmPaths = { mjs: await moduleUrl('ort-wasm-simd-threaded.mjs') };
    env.backends.onnx.wasm.wasmPaths.wasm = URL.createObjectURL(
      new Blob([await read('ort-wasm-simd-threaded.wasm')], { type: 'application/wasm' }),
    );
    env.backends.onnx.wasm.initTimeout = 45000;
    // Only use the pinned files already in Cache Storage, including optional resources.
    const localFetch = self.fetch.bind(self);
    self.fetch = async (url) =>
      String(url).startsWith('blob:')
        ? localFetch(url)
        : ((await cache.match(url)) ?? new Response(null, { status: 404 }));
    phase = 'model';
    self.postMessage({ phase });
    const recognizer = await pipeline('automatic-speech-recognition', model, {
      revision,
      dtype: 'q8',
      device: 'wasm',
      session_options: { enableCpuMemArena: false, enableMemPattern: false },
      local_files_only: true,
    });
    phase = 'inference';
    let retriesLeft = 3;
    if (mobile) {
      // 15 s of padded mel input, still using the original 20 ms timestamp grid.
      recognizer.processor.feature_extractor.config.n_samples = 15 * rate;
    }
    const whisper = recognizer.model;
    const accurate = model === 'onnx-community/whisper-base';
    const meetingContext = accurate
      ? recognizer.tokenizer.encode(' Meeting notes.', { add_special_tokens: false }) : undefined;
    const cursor = Number.isInteger(startSample) ? Math.max(0, Math.min(samples.length, startSample)) : 0;
    for (let from = cursor; from < samples.length;) {
      const until = fixedLanguage && !mobile ? Math.min(from + rate * 30, samples.length)
        : automaticWindowEnd(samples, from, accurate);
      const part = samples.subarray(from, until);
      const started = performance.now();
      self.postMessage({ phase: 'listening', processed: from, totalSamples: samples.length });
      const segments = [];
      if (part.some((sample) => Math.abs(sample) > 0.001)) {
        const duration = part.length / rate;
        const { input_features: features } = await recognizer.processor(part);
        // Whisper's encoder dominates the temporary memory. Share one encoder
        // result between language detection, timestamps and the no-timestamps retry.
        const { encoder_outputs } = await whisper._prepare_encoder_decoder_kwargs_for_generation({
          model_inputs: { input_features: features }, generation_config: whisper.generation_config,
        });
        const encoded = { encoder_outputs };
        const selected = fixedLanguage ||
          await detectLanguage(whisper, features, encoded, LogitsProcessorList, shortlist);
        const tag = ['en', 'english'].includes(selected) ? 'en'
          : ['id', 'indonesian'].includes(selected) ? 'id' : null;
        self.postMessage({ phase: 'writing', processed: from, totalSamples: samples.length });
        const options = {
          language: selected,
          context: tag === 'en' ? meetingContext : undefined,
          task: 'transcribe',
          no_repeat_ngram_size: 3,
          max_new_tokens: Math.ceil(duration * 8) + 10,
          return_timestamps: true,
        };
        const result = await decodeWindow(recognizer, whisper, features, encoded, options, duration);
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
          if (!text && retriesLeft > 0) {
            retriesLeft--;
            const retry = await decodeWindow(recognizer, whisper, features, encoded,
              { ...options, return_timestamps: false }, duration);
            text = retry.text?.trim();
          }
          if (text) entries.push({ text, start: 0, end: duration });
        }
        for (const { text, start, end } of entries) {
          const startMs = Math.round(from / 16 + start * 1000);
          const endMs = Math.round(from / 16 + end * 1000);
          if (/^\[BLANK_AUDIO\]$/i.test(text)) continue;
          if (endMs > startMs) segments.push({ text, start_ms: startMs, end_ms: endMs, language: tag });
        }
      }
      await savedWindow({ segments, processedSamples: until }, samples.length);
      if (mobile && until < samples.length) {
        // Leave breathing room for the UI and limit continuous CPU use on phones.
        const pause = Math.min(1500, Math.max(350, (performance.now() - started) / 4));
        await new Promise((resolve) => setTimeout(resolve, pause));
      }
      from = until;
    }
    self.postMessage({ processedSamples: samples.length });
  } catch (error) {
    // Never send raw runtime errors, paths, transcript or model data to the UI.
    const memory = /out of memory|memory allocation|allocat.*fail|cannot enlarge memory|memory access out of bounds/i;
    if (memory.test(String(error))) phase = 'memory';
    else if (phase === 'model' && error instanceof SyntaxError) phase = 'config';
    self.postMessage({ error: phase });
  }
};
