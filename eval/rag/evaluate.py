#!/usr/bin/env python3
"""Metrik evaluasi RAG dari file hasil (brief teknis 16.3).

Pakai:
    python3 eval/rag/evaluate.py questions.jsonl results.jsonl [--json hasil.json]

questions.jsonl: {"id", "meeting", "question", "gold_answer",
                  "gold_refs": [[start_ms, end_ms], ...], "answerable"}
results.jsonl:   {"id", "answer", "citations": [{"start_ms","end_ms"}...],
                  "retrieved": [{"start_ms","end_ms"}...], "score": 0|0.5|1}

Metrik: hit@3, hit@6 (retrieval beririsan gold_refs), validitas sitasi,
akurasi penolakan, penolakan keliru, rata-rata skor manual.
"""
import argparse
import json
import sys
from pathlib import Path

REFUSAL = "tidak ditemukan di rapat atau dokumenmu"


def load_jsonl(path: str) -> list[dict]:
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start < b_end and b_start < a_end


def hit_at_k(retrieved: list[dict], gold_refs: list[list[int]], k: int) -> bool:
    for chunk in retrieved[:k]:
        for gold_start, gold_end in gold_refs:
            if overlaps(chunk["start_ms"], chunk["end_ms"], gold_start, gold_end):
                return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("questions")
    parser.add_argument("results")
    parser.add_argument("--json", dest="json_out")
    args = parser.parse_args()

    dataset = load_jsonl(args.questions)
    questions = {q["id"]: q for q in dataset}
    results = load_jsonl(args.results)
    if not questions or len(questions) != len(dataset):
        sys.exit("pertanyaan kosong atau ID pertanyaan ganda")
    if len({r["id"] for r in results}) != len(results):
        sys.exit("ID hasil ganda")
    for row in results:
        if "score" in row and row["score"] is not None and (
            type(row["score"]) not in (int, float) or row["score"] not in (0, 0.5, 1)
        ):
            sys.exit("skor manual harus 0, 0.5 atau 1")
    missing = [r["id"] for r in results if r["id"] not in questions]
    if missing:
        sys.exit(f"hasil tanpa pertanyaan acuan: {missing}")
    unanswered = [qid for qid in questions if qid not in {r['id'] for r in results}]
    if unanswered:
        sys.exit(f"{len(unanswered)} pertanyaan tanpa hasil")

    answerable = [r for r in results if questions[r["id"]]["answerable"]]
    unanswerable = [r for r in results if not questions[r["id"]]["answerable"]]

    def is_refusal(result: dict) -> bool:
        return (result.get("answer") or "").lower().strip().rstrip(".") == REFUSAL

    metrics: dict[str, float | int | None] = {"n": len(results)}
    for k in (3, 6):
        hits = sum(
            1 for r in answerable
            if hit_at_k(r.get("retrieved", []), questions[r["id"]]["gold_refs"], k)
        )
        metrics[f"hit@{k}"] = hits / len(answerable) if answerable else None

    total_citations = valid_citations = 0
    supported = reviewed = 0
    for r in results:
        for citation in r.get("citations", []):
            total_citations += 1
            if isinstance(citation.get("supported"), bool):
                reviewed += 1
                supported += int(citation["supported"])
            if any(
                overlaps(citation["start_ms"], citation["end_ms"], gs, ge)
                for gs, ge in questions[r["id"]]["gold_refs"]
            ):
                valid_citations += 1
    metrics["citation_validity"] = (
        valid_citations / total_citations if total_citations else None
    )
    metrics["citations_total"] = total_citations
    metrics["citations_reviewed"] = reviewed
    metrics["citation_support"] = supported / reviewed if reviewed else None

    metrics["refusal_accuracy"] = (
        sum(1 for r in unanswerable if is_refusal(r)) / len(unanswerable)
        if unanswerable else None
    )
    metrics["false_refusal_rate"] = (
        sum(1 for r in answerable if is_refusal(r)) / len(answerable)
        if answerable else None
    )
    scores = [r["score"] for r in results if isinstance(r.get("score"), (int, float))]
    metrics["mean_manual_score"] = sum(scores) / len(scores) if scores else None
    metrics["scored"] = len(scores)

    for name, value in metrics.items():
        shown = f"{value:.3f}" if isinstance(value, float) else str(value)
        print(f"{name:<20} {shown}")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        print(f"\nhasil ditulis ke {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
