"""Regenerate phone metadata with Python 3.12, onnx 1.17.0, protobuf 5.29.6.
Pass the local ONNX directory and optionally --base. Revisions are pinned in
browser-whisper.ts. No model weights are distributed.
"""
import base64
import hashlib
import json
import sys
from pathlib import Path

import onnx
from onnx import helper as h


base = sys.argv[2:] == ['--base']
width = 512 if base else 384


def encoder(graph):
    # Keep 15 s of positions. Phone audio windows end by 13 s, leaving silence for EOS.
    positions = next(w for w in graph.initializer if w.name == 'embed_positions.weight')
    assert list(positions.dims) == [1500, width] and positions.data_type == onnx.TensorProto.FLOAT
    positions.dims[0] = 750
    positions.raw_data = positions.raw_data[:750 * width * 4]
    for value in [*graph.value_info, *graph.output]:
        for dim in value.type.tensor_type.shape.dim:
            if dim.dim_value == 1500:
                dim.dim_value = 750


def decoder(graph):
    # Share the vocabulary transpose. Project with uint8 weights instead of
    # expanding the entire vocabulary matrix to float32 in both decoder branches.
    w = 'model.decoder.embed_tokens.weight_merged_0'
    wt = 'model.decoder.embed_tokens.weight_transposed_quantized'
    graph.node.insert(0, h.make_node('Transpose', [w + '_quantized'], [wt], perm=[1, 0]))
    for attr in graph.node[-1].attribute:
        if not attr.HasField('g'):
            continue
        branch = attr.g
        nodes = []
        for node in branch.node:
            if node.output[0] in (wt, 'model.decoder.embed_tokens.weight_transposed'):
                continue
            if node.name != '/proj_out/MatMul':
                nodes.append(node)
                continue
            nodes.extend([
                h.make_node('DynamicQuantizeLinear', [node.input[0]], ['q_last', 'q_scale', 'q_zp']),
                h.make_node('MatMulInteger', ['q_last', wt, 'q_zp', w + '_zero_point'], ['q_product']),
                h.make_node('Cast', ['q_product'], ['q_f'], to=onnx.TensorProto.FLOAT),
                h.make_node('Mul', ['q_scale', w + '_scale'], ['q_factor']),
                h.make_node('Mul', ['q_f', 'q_factor'], ['logits']),
            ])
        del branch.node[:]
        branch.node.extend(nodes)


def edits(old, new):
    # Encode only graph edits. Resynchronize on the next 32 identical bytes.
    i = j = 0
    while i < len(old) and j < len(new):
        size = min(16384, len(old) - i)
        if old[i:i + size] == new[j:j + size]:
            i += size
            j += size
        elif old[i] == new[j]:
            i += 1
            j += 1
        else:
            for b in range(j, j + 512):
                # The sole large deletion is the unused half of the position table.
                end = len(old) if len(old) - len(new) > 1_000_000 else i + 1024
                a = old.find(new[b:b + 32], i, end)
                if a >= i:
                    break
            else:
                raise ValueError('Unexpected model format')
            yield [i, a - i, base64.b64encode(new[j:b]).decode()]
            i, j = a, b
    assert i == len(old) and j == len(new)


def compile_graph(name, expected, transform):
    source = (Path(sys.argv[1]) / name).read_bytes()
    assert hashlib.sha256(source).hexdigest() == expected
    model = onnx.load_from_string(source)
    transform(model.graph)
    onnx.checker.check_model(model)
    target = model.SerializeToString()
    changes = list(edits(source, target))
    assert sum(len(insert) for _, _, insert in changes) < 2048
    return dict(input=expected, output=hashlib.sha256(target).hexdigest(), edits=changes)


graphs = {
    'encoder_model_quantized.onnx': compile_graph(
        'encoder_model_quantized.onnx',
        '5862993336bf33acd23736071aae2b32261d3b1b2f37780194460d4ef974dd46' if base else
        '2af4a414ca47aa30f61246017e5fe82b0a8d229281d1255ba666a2a7f6b84d19', encoder),
    'decoder_model_merged_quantized.onnx': compile_graph(
        'decoder_model_merged_quantized.onnx',
        'fa3ef9902734ce5ae6f9ef2bdb2ba9a6c4b5785b09f4f420ce036573dc9d090b' if base else
        '25e807a962b6349356d0ea5d0dfe530b7e5bf0e2a484aeca0359d03143faddd3', decoder),
}
filename = 'whisper-base-mobile.json' if base else 'whisper-mobile.json'
output = Path(__file__).resolve().parents[1] / 'src/lib' / filename
output.write_text(json.dumps(graphs, separators=(',', ':')) + '\n', encoding='utf8', newline='\n')
