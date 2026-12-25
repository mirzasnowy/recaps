"""Exercise both CLI scorers with synthetic data, without network or credentials."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.services.prompts import REFUSAL

EVAL = Path(__file__).resolve().parents[3] / "eval"


def test_wer_uses_word_weighting_and_measured_time(tmp_path):
    manifest = tmp_path / "clips.csv"
    manifest.write_text(
        "name,category,duration_sec,ref,hyp,process_sec\n"
        "a,id,3,src,src,1.5\nb,mix,1,hyp,err,\n"
    )
    for name, text in (("src", "Batas lima hari."), ("hyp", "yes"), ("err", "no")):
        (tmp_path / name).write_text(text)
    out = tmp_path / "metrics.json"
    subprocess.run([sys.executable, str(EVAL / "asr/wer.py"), str(manifest),
                    "--json", str(out)], check=True)
    result = json.loads(out.read_text())
    assert result["summary"]["ALL"]["wer"] == 0.25
    assert result["per_clip"][0]["rtf"] == 0.5
    assert result["per_clip"][1]["rtf"] is None


@pytest.mark.parametrize("case", ["valid", "duplicate", "missing", "bad_score"])
def test_rag_requires_complete_results(case, tmp_path):
    ref = {"start_ms": 0, "end_ms": 3}
    questions = [
        {"id": "a", "answerable": True, "gold_refs": [[0, 3]]},
        {"id": "b", "answerable": False, "gold_refs": []},
    ]
    results = [
        {"id": "a", "answer": "Incorrect.", "retrieved": [ref], "score": 0,
         "citations": [{**ref, "supported": False}]},
        {"id": "b", "answer": REFUSAL, "score": 1},
    ]
    if case == "duplicate":
        results.append(results[0])
    if case == "missing":
        results.pop()
    if case == "bad_score":
        results[0]["score"] = 5
    for name, rows in (("gold", questions), ("results", results)):
        (tmp_path / name).write_text("\n".join(json.dumps(r) for r in rows))
    proc = subprocess.run([sys.executable, str(EVAL / "rag/evaluate.py"),
                           "gold", "results", "--json", "metrics"], cwd=tmp_path)
    if case != "valid":
        assert proc.returncode != 0
        return
    assert proc.returncode == 0
    metrics = json.loads((tmp_path / "metrics").read_text())
    assert metrics["hit@3"] == metrics["citation_validity"] == metrics["refusal_accuracy"] == 1
    assert metrics["citation_support"] == 0
    assert metrics["mean_manual_score"] == 0.5
