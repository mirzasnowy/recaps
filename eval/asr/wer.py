#!/usr/bin/env python3
"""Hitung WER per klip + agregat per kategori (brief teknis 9.3, Spike S1).

Pakai:
    python3 eval/asr/wer.py eval/asr/clips.csv [--json hasil.json]

clips.csv: name,category,duration_sec,ref,hyp[,process_sec]
Path ref/hyp relatif terhadap file CSV. Normalizer persis brief:
huruf kecil, buang tanda baca, rapikan spasi (jiwer).
"""
import argparse
import csv
import json
import sys
from pathlib import Path


def load_jiwer():
    try:
        import jiwer
    except ImportError:
        sys.exit("jiwer belum terpasang: pip install jiwer")
    return jiwer


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="CSV: name,category,duration_sec,ref,hyp[,process_sec]")
    parser.add_argument("--json", dest="json_out", help="tulis hasil agregat ke file JSON")
    args = parser.parse_args()

    jiwer = load_jiwer()
    norm = jiwer.Compose(
        [
            jiwer.ToLowerCase(),
            jiwer.RemovePunctuation(),
            jiwer.RemoveMultipleSpaces(),
            jiwer.Strip(),
            jiwer.ReduceToListOfListOfWords(),
        ]
    )

    manifest = Path(args.manifest)
    base = manifest.parent
    rows = list(csv.DictReader(manifest.open(encoding="utf-8")))
    if not rows:
        sys.exit(f"manifest kosong: {manifest}")

    # Agregat WER yang benar = total (S+D+I) / total kata acuan, bukan
    # rata-rata WER per klip. jiwer.process_words memberi hitungannya.
    totals: dict[str, dict[str, float]] = {}
    per_clip = []
    for row in rows:
        ref = (base / row["ref"]).read_text(encoding="utf-8")
        hyp = (base / row["hyp"]).read_text(encoding="utf-8")
        out = jiwer.process_words(
            ref, hyp, reference_transform=norm, hypothesis_transform=norm
        )
        errors = out.substitutions + out.deletions + out.insertions
        words = out.substitutions + out.deletions + out.hits
        duration = float(row.get("duration_sec") or 0)
        process = float(row.get("process_sec") or 0)
        rtf = process / duration if duration and process else None
        per_clip.append(
            {"name": row["name"], "category": row["category"],
             "wer": out.wer, "words": words, "errors": errors, "rtf": rtf}
        )
        for key in (row["category"], "ALL"):
            agg = totals.setdefault(key, {"errors": 0, "words": 0, "clips": 0})
            agg["errors"] += errors
            agg["words"] += words
            agg["clips"] += 1

    print(f"{'klip':<24} {'kategori':<8} {'WER':>7} {'kata':>6} {'RTF':>6}")
    for clip in per_clip:
        rtf = f"{clip['rtf']:.3f}" if clip["rtf"] is not None else "-"
        print(f"{clip['name']:<24} {clip['category']:<8} {clip['wer']:>7.3f} "
              f"{clip['words']:>6} {rtf:>6}")
    print()
    summary = {}
    for key in sorted(totals):
        agg = totals[key]
        wer = agg["errors"] / agg["words"] if agg["words"] else float("nan")
        summary[key] = {"wer": wer, "clips": int(agg["clips"]),
                        "words": int(agg["words"]), "errors": int(agg["errors"])}
        print(f"{key:<8} WER={wer:.3f}  ({int(agg['clips'])} klip, {int(agg['words'])} kata)")

    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps({"per_clip": per_clip, "summary": summary}, indent=2),
            encoding="utf-8",
        )
        print(f"\nhasil ditulis ke {args.json_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
