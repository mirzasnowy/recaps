"""Exercise the ONNX feed without downloading model weights in CI."""

from unittest.mock import Mock

import pytest

from app.services.embed import OnnxEmbedder


@pytest.mark.parametrize("segments", [False, True])
@pytest.mark.parametrize("batch", [["query: kapan"], ["passage: rapat besok", "passage: sore"]])
def test_encoder_requests_only_inputs_declared_by_graph(segments, batch):
    model = OnnxEmbedder.__new__(OnnxEmbedder)
    model.input_names = {"input_ids", "attention_mask"}
    if segments:
        model.input_names.add("token_type_ids")
    inputs = {key: object() for key in model.input_names}
    hidden = object()

    def tokenize(texts, **options):
        assert texts == batch
        assert options["return_token_type_ids"] is segments
        return {**inputs, "unused": object()}

    model.tok = tokenize
    model.sess = Mock()
    model.sess.run.return_value = [hidden]
    assert model._encode_batch(batch) == (hidden, inputs["attention_mask"])
    model.sess.run.assert_called_once_with(None, inputs)
