// Public Community-1 comparison. Run only inside the bounded benchmark container.
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { DiarizationPipeline } from "/runtime/node_modules/diarization-js/dist/index.js";

const require = createRequire("/runtime/package.json");
const ort = require("onnxruntime-node");
const [root, output] = process.argv.slice(2);
const modelDirectory = join(root, "community-models");
const expected = {
  "segmentation-3.0.onnx": "eb94e5e2e6b336e8411318145cd4303bf285ea8b79637dfef3400553ac3647f4",
  "embedding-resnet34.onnx": "44b3f7484f7aa8fb169123626de388100ae3fa95c0cd09421fa3ae40d434e2fd",
};
const artifacts = {};
for (const name of [...Object.keys(expected), "plda-params-vbx.json"]) {
  const bytes = readFileSync(join(modelDirectory, name));
  const digest = createHash("sha256").update(bytes).digest("hex");
  if (expected[name] && digest !== expected[name]) throw new Error(`Model checksum differs: ${name}`);
  artifacts[name] = digest;
}
const runtime = {
  Tensor: ort.Tensor,
  InferenceSession: {
    create: (model, options) => ort.InferenceSession.create(model, {
      ...options,
      executionProviders: ["cpu"],
      intraOpNumThreads: 1,
      interOpNumThreads: 1,
      executionMode: "sequential",
      enableCpuMemArena: false,
    }),
  },
};
const configuration = {
  ort: runtime,
  segmentationModel: readFileSync(join(modelDirectory, "segmentation-3.0.onnx")),
  embeddingModel: readFileSync(join(modelDirectory, "embedding-resnet34.onnx")),
  pldaParamsJson: JSON.parse(readFileSync(join(modelDirectory, "plda-params-vbx.json"), "utf8")),
  executionProviders: ["cpu"],
  segmentationStep: 0.1,
  embeddingExcludeOverlap: true,
  minFbankFrames: 50,
  embeddingBatchSize: 1,
  segmentationBatchSize: 1,
};
const pipeline = await DiarizationPipeline.create({ ...configuration, vbxFa: 0.07 });
const variants = [];
for (const scale of [0.10, 0.14]) {
  variants.push({ name: `fa_${scale}`, pipeline: await DiarizationPipeline.create({ ...configuration, vbxFa: scale }) });
}
const examples = [];
for (const name of readdirSync(join(root, "samples")).filter(name => name.endsWith(".wav")).sort()) {
  const started = performance.now();
  const bytes = execFileSync("ffmpeg", [
    "-nostdin", "-v", "error", "-threads", "1", "-i", join(root, "samples", name),
    "-ar", "16000", "-ac", "1", "-f", "f32le", "pipe:1",
  ], { maxBuffer: 8 * 1024 * 1024 });
  const samples = new Float32Array(bytes.buffer, bytes.byteOffset, bytes.byteLength / 4);
  if (samples.length > 16000 * 90) throw new Error("Unexpected fixture duration");
  const pcm = Buffer.alloc(samples.length * 2);
  for (let i = 0; i < samples.length; i++) pcm.writeInt16LE(Math.round(samples[i] * 32768), i * 2);
  const decodeSeconds = (performance.now() - started) / 1000;
  const { result, metrics } = await pipeline.run(new Float32Array(samples), 16000);
  const primarySeconds = (performance.now() - started) / 1000;
  const alternatives = {};
  for (const variant of variants) {
    const before = performance.now();
    const other = await variant.pipeline.run(new Float32Array(samples), 16000);
    if (other.metrics.numAhcClusters !== metrics.numAhcClusters) throw new Error("Initial clustering changed across VBx-only variants");
    alternatives[variant.name] = {
      segments: other.result.segments,
      time_s: (performance.now() - before) / 1000 + decodeSeconds,
      metrics: other.metrics,
      reported_speakers: other.result.numSpeakers,
    };
  }
  examples.push({
    id: name.slice(0, -4),
    signal_sha256: createHash("sha256").update(pcm).digest("hex"),
    time_s: primarySeconds,
    segments: result.segments,
    reported_speakers: result.numSpeakers,
    metrics,
    alternatives,
  });
}
writeFileSync(output, JSON.stringify({
  runtime: "diarization-js==0.1.0 onnxruntime-node==1.31.1",
  model_revision: "7f02c43a14eff6d4dea0a4f8099f1ca48eb163b8",
  model_artifacts: artifacts,
  process_peak_kib: process.resourceUsage().maxRSS,
  examples,
}, null, 2));
