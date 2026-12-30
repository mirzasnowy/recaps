"""Inspect pinned Sortformer ONNX graphs under the intended CPU memory cap."""

import argparse
import json
import resource
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort


def signature(session):
    def values(nodes):
        return [{"name": node.name, "type": node.type, "shape": node.shape} for node in nodes]

    return {"inputs": values(session.get_inputs()), "outputs": values(session.get_outputs())}


def load(path):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.enable_cpu_mem_arena = False
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    return ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models", type=Path)
    args = parser.parse_args()
    started = time.monotonic()
    mel = load(args.models / "mel.onnx")
    mel_sig = signature(mel)
    feeds = {}
    for node in mel.get_inputs():
        if node.type == "tensor(float)" and len(node.shape) == 2:
            feeds[node.name] = np.zeros((1, 16000), dtype=np.float32)
        elif node.type == "tensor(int64)" and len(node.shape) == 1:
            feeds[node.name] = np.array([16000], dtype=np.int64)
    if len(feeds) != len(mel_sig["inputs"]):
        raise ValueError(f"Unexpected frontend signature {mel_sig}")
    frontend = mel.run(None, feeds)
    step = load(args.models / "step.onnx")
    receipt = {
        "model_revision": "a274d1d4033c58f9ba508a4189ecc79995a8d55d",
        "onnxruntime_version": ort.__version__,
        "mel": mel_sig,
        "mel_output_shapes_for_1s_silence": [arr.shape for arr in frontend],
        "step": signature(step),
        "peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "elapsed_s": time.monotonic() - started,
    }
    print(json.dumps(receipt, indent=2), flush=True)


if __name__ == "__main__":
    main()
