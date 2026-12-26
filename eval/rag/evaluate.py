#!/usr/bin/env python3
"""Score retrieved context, grounded answers and operations. See protocol.md."""

import argparse
import json
import math
import random
import re
import statistics
from collections import defaultdict
from pathlib import Path

REFUSAL = "tidak ditemukan di rapat atau dokumenmu"
HARD = (
    "conflict",
    "multi_hop",
    "relative_time",
    "wrong_speaker",
    "asr_error",
    "distractor",
    "partial",
)
KINDS = ("decision", "owner", "date", "number", "name", "other")


def load_jsonl(path):
    rows = {}
    for line in Path(path).read_text(encoding="utf8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if not row.get("id") or row["id"] in rows:
            raise ValueError("Missing or duplicate ID")
        rows[row["id"]] = row
    return rows


def norm(s):
    return " ".join(s.casefold().split()).strip(" .!?")


def matches(chunk, ref):
    """Match only the body that reached the model, never the unretrieved parent."""
    if isinstance(ref, list):
        ref = dict(zip(("start_ms", "end_ms"), ref, strict=True))
    for key in ("source_id", "speaker", "meeting", "document_id"):
        if key in ref and ref[key] != chunk.get(key):
            return False
    if "start_ms" in ref:
        if "start_ms" not in chunk or "end_ms" not in chunk:
            return False
        a, b = chunk["start_ms"], chunk["end_ms"]
        x, y = ref["start_ms"], ref["end_ms"]
        overlap = min(b, y) - max(a, x)
        if not (0 <= a < b and 0 <= x < y and overlap >= (y - x) * 0.5):
            return False
        if not ref.get("text") and overlap / (max(b, y) - min(a, x)) < 0.5:
            return False
    elif not ref.get("text") or not (ref.get("document_id") or ref.get("source_id")):
        raise ValueError("Document evidence needs a source and excerpt")
    if ref.get("text"):
        excerpt = norm(ref["text"])
        text = chunk.get("text") or chunk.get("quote") or ""
        sentences = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
        return bool(
            excerpt
            and (
                norm(text) == excerpt
                or any(norm(part) == excerpt for part in sentences)
            )
        )
    return True


def relevance(items, refs):
    return [{i for i, ref in enumerate(refs) if matches(c, ref)} for c in items]


def mean(values):
    values = list(values)
    return statistics.fmean(values) if values else None


def ranking(items, refs, k):
    seen, gains, precision = set(), [], []
    for i, hits in enumerate(items[:k], 1):
        fresh = bool(hits - seen)
        gains.append(int(fresh))
        seen |= hits
        if fresh:
            precision.append(sum(gains) / i)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(refs))))
    dcg = sum(v / math.log2(i + 2) for i, v in enumerate(gains))
    return {
        f"hit@{k}": int(bool(seen)),
        f"recall@{k}": len(seen) / len(refs),
        f"precision@{k}": sum(gains) / k,
        f"ndcg@{k}": dcg / ideal,
        f"context_precision@{k}": mean(precision) or 0,
    }


def score(q, r):
    if type(q.get("answerable")) is not bool:
        raise ValueError("answerable must be boolean")
    refs = q["gold_refs"]
    if q["answerable"] and not refs:
        raise ValueError("Answerable question without evidence")
    if r.get("score") is not None and (
        type(r["score"]) not in (float, int) or r["score"] not in (0, 0.5, 1)
    ):
        raise ValueError("Bad manual score")
    outcome = r.get("outcome")
    if outcome is None:
        answer = norm(r.get("answer") or "")
        outcome = "refusal" if answer == REFUSAL else "answered" if answer else "error"
    if outcome not in ("answered", "refusal", "error", "partial"):
        raise ValueError("Unknown outcome")
    if outcome in ("answered", "partial") and not norm(r.get("answer") or ""):
        raise ValueError("Empty answer")
    m = {"failure_rate": int(outcome == "error"), "mean_manual_score": r.get("score")}
    if q["answerable"]:
        rel = relevance(r.get("retrieved", []), refs)
        for k in (3, 6):
            m.update(ranking(rel, refs, k))
        m["mrr"] = next((1 / i for i, h in enumerate(rel, 1) if h), 0)
        m["false_refusal_rate"] = int(outcome == "refusal")
        m["answered_rate"] = int(outcome == "answered")
    else:
        m["refusal_accuracy"] = int(outcome == "refusal")
    if "expected_outcome" in q:
        m["outcome_accuracy"] = int(outcome == q["expected_outcome"])
    cites = r.get("citations", [])
    rel = relevance(cites, refs)
    m["citations_total"] = len(cites)
    m["citations_valid"] = sum(bool(v) for v in rel)
    labels = [c["supported"] for c in cites if type(c.get("supported")) is bool]
    m["citations_reviewed"] = len(labels)
    m["citations_supported"] = sum(labels)
    if outcome in ("answered", "partial"):
        m["answer_cited"] = int(any(rel))
    gold = q.get("claims", [])
    predicted = r.get("claims", [])
    if outcome in ("answered", "partial"):
        m["claim_annotation_rate"] = int(bool(predicted))
    if "claims" in q and "claims" in r:
        m["citations_with_claims"] = len(cites)
        m["citations_grounded"] = 0
    if gold or predicted:
        correct, covered, grounded = set(), set(), set()
        for pos, claim in enumerate(predicted):
            if claim["kind"] not in KINDS or not norm(claim["value"]):
                raise ValueError("Invalid claim")
            indexes = claim["citation_indexes"]
            if any(type(i) is not int or not 0 <= i < len(cites) for i in indexes):
                raise ValueError("Invalid claim citation")
            for j, target in enumerate(gold):
                if (
                    j in covered
                    or target["kind"] != claim["kind"]
                    or norm(target["value"]) != norm(claim["value"])
                ):
                    continue
                required = set(target["evidence"])
                if not required or not required <= set(range(len(refs))):
                    raise ValueError("Invalid gold evidence")
                linked = set().union(
                    *(rel[i] for i in indexes if cites[i].get("supported") is not False)
                )
                literal = r"(?<!\w)" + re.escape(norm(claim["value"])) + r"(?!\w)"
                quoted = [
                    cites[i].get("text") or cites[i].get("quote") or ""
                    for i in indexes
                    if required & rel[i] and cites[i].get("supported") is not False
                ]
                if (
                    required <= linked
                    and re.search(literal, norm(r.get("answer") or ""))
                    and any(re.search(literal, norm(s)) for s in quoted)
                ):
                    # Strict extractive support. A paraphrase or isolated shared
                    # value cannot prove the entire quoted assertion was returned.
                    rendered = norm(r.get("answer") or "")
                    for i in indexes:
                        quote = norm(cites[i].get("text") or cites[i].get("quote") or "")
                        if (quote and required & rel[i] and cites[i].get("supported") is not False
                                and re.search(literal, quote)
                                and any(norm(part) == quote for part in re.findall(
                                    r"“([^”]+)”", rendered))):
                            grounded.add(i)
                    correct.add(pos)
                    covered.add(j)
                    break
        if "citations_with_claims" in m:
            m["citations_grounded"] = len(grounded)
        m["claims_supported"] = len(correct)
        m["claims_total"] = len(predicted)
        m["claim_recall"] = len(covered) / len(gold) if gold else None
        if predicted:
            m["unsupported_claim_rate"] = 1 - len(correct) / len(predicted)
        for kind in KINDS:
            m["claim_recall_" + kind] = mean(
                j in covered for j, c in enumerate(gold) if c["kind"] == kind
            )
            m["claim_precision_" + kind] = mean(
                j in correct for j, c in enumerate(predicted) if c["kind"] == kind
            )
    for key in ("latency_ms", "input_tokens", "output_tokens", "cost_usd"):
        val = r.get(key)
        if val is not None:
            if type(val) not in (float, int) or not math.isfinite(val) or val < 0:
                raise ValueError("Invalid operational measurement")
            m[key] = val
    return m


def aggregate(rows, intervals=False):
    cols = defaultdict(list)
    for row in rows:
        for k, v in row.items():
            if v is not None:
                cols[k].append(v)
    out = {"n": len(rows), "scored": len(cols["mean_manual_score"])}
    ci = {}
    for key, values in sorted(cols.items()):
        if key.startswith(("citations_", "claims_")):
            out[key] = sum(values)
            continue
        out[key] = mean(values)
        if intervals and len(values) >= 2:
            rng = random.Random(73)
            n = len(values)
            if set(values) <= {0, 1}:
                p, z = out[key], 1.96
                mid = (p + z * z / (2 * n)) / (1 + z * z / n)
                err = (
                    z
                    * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
                    / (1 + z * z / n)
                )
                ci[key] = [max(0, mid - err), min(1, mid + err)]
            else:
                samples = sorted(
                    statistics.fmean(rng.choices(values, k=n)) for _ in range(1000)
                )
                ci[key] = [samples[24], samples[974]]
    for name, num, den in (
        ("citation_validity", "citations_valid", "citations_total"),
        ("citation_support", "citations_supported", "citations_reviewed"),
        ("citation_claim_support", "citations_grounded", "citations_with_claims"),
    ):
        out[name] = out[num] / out[den] if out.get(den) else None
    out["claim_support_micro"] = (
        out["claims_supported"] / out["claims_total"]
        if out.get("claims_total")
        else None
    )
    if cols["latency_ms"]:
        for k in (50, 95):
            values = sorted(cols["latency_ms"])
            out[f"latency_p{k}_ms"] = values[math.ceil(k * len(values) / 100) - 1]
    out["observations"] = {key: len(vals) for key, vals in cols.items()}
    if intervals:
        out["ci95"] = ci
    return out


def evaluate(questions, results):
    if not questions or questions.keys() != results.keys():
        raise ValueError("Results must cover exactly the gold IDs")
    rows, groups = [], {}
    for key, q in questions.items():
        row = score(q, results[key])
        rows.append(row)
        for dim in ("language", "question_type", "meeting", "source", "challenge"):
            label = q.get(dim, "unknown")
            groups.setdefault(dim, {}).setdefault(label, []).append(row)
    report = aggregate(rows, True)
    report["groups"] = {
        dim: {label: aggregate(part) for label, part in group.items()}
        for dim, group in groups.items()
    }
    report["missing_challenges"] = sorted(set(HARD) - groups["challenge"].keys())
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("questions")
    parser.add_argument("results")
    parser.add_argument("--json", dest="output")
    args = parser.parse_args()
    try:
        report = evaluate(load_jsonl(args.questions), load_jsonl(args.results))
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        parser.error(f"Invalid evaluation input ({type(exc).__name__})")
    print(
        json.dumps(
            {k: v for k, v in report.items() if not isinstance(v, dict)}, indent=2
        )
    )
    if args.output:
        Path(args.output).write_text(
            json.dumps(report, indent=2, allow_nan=False), encoding="utf8"
        )


if __name__ == "__main__":
    main()
