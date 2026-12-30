"""Measure word drift against AMI word annotations without saving transcript text."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile


def tokens(text):
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", text.casefold().replace("’", "'"))


def reference_words(archive, meeting, offset_seconds, duration_seconds):
    start_ms, stop_ms = (
        offset_seconds * 1000,
        (offset_seconds + duration_seconds) * 1000,
    )
    result = []
    with ZipFile(archive) as release:
        for item in release.namelist():
            name = Path(item).name
            if not name.startswith(meeting + ".") or not name.endswith(".words.xml"):
                continue
            for tag in ET.fromstring(release.read(item)).iter():
                if tag.tag.rsplit("}", 1)[-1] != "w":
                    continue
                try:
                    begin = int(float(tag.attrib["starttime"]) * 1000)
                    end = int(float(tag.attrib["endtime"]) * 1000)
                except (ValueError, KeyError, OverflowError):
                    continue
                center = (begin + end) // 2
                if start_ms <= center < stop_ms:
                    result.extend(
                        (center - start_ms, word) for word in tokens(tag.text or "")
                    )
    return sorted(result, key=lambda row: row[0])


def edit_distance(ref, hyp):
    prior = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        row = [i]
        for j, h in enumerate(hyp, 1):
            row.append(min(prior[j] + 1, row[j - 1] + 1, prior[j - 1] + (r != h)))
        prior = row
    return prior[-1]


def diagnostic_word_errors(reference, hypothesis, windows, duration_seconds):
    n = duration_seconds // 30
    ref_buckets = [[] for _ in range(n)]
    hyp_buckets = [[] for _ in range(n)]
    for items, buckets in ((reference, ref_buckets), (hypothesis, hyp_buckets)):
        for ms, text in sorted(items, key=lambda pair: pair[0]):
            if 0 <= ms < duration_seconds * 1000:
                buckets[ms // 30000].append(text)
    near_boundary = []
    for _, boundary in windows[:-1]:
        ref = [word for ms, word in reference if abs(ms - boundary) <= 5000]
        hyp = [word for ms, word in hypothesis if abs(ms - boundary) <= 5000]
        near_boundary.append(
            {
                "boundary_ms": boundary,
                "errors": edit_distance(ref, hyp),
                "ref_words": len(ref),
                "hyp_words": len(hyp),
            }
        )
    return {
        "method": "30-second fixed-bin normalized token edit distance",
        "corpus_reference_words": sum(map(len, ref_buckets)),
        "corpus_hypothesis_words": sum(map(len, hyp_buckets)),
        "errors": sum(
            edit_distance(a, b) for a, b in zip(ref_buckets, hyp_buckets, strict=True)
        ),
        "seam_diagnostics": near_boundary,
    }
