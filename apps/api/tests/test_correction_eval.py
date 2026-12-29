"""Synthetic, oracle-reviewed glossary fixture. No external services."""
from types import SimpleNamespace

import jiwer

from app.routers.corrections import propose
from app.services.llm.extractive import extract_action_items, summarize_text


def test_correction_precision_and_harm():
    # Final column simulates a careful reviewer, never a production acceptance metric.
    rows = [
        ("technical", "pos gres", "PostgreSQL", "Pakai pos gres", "Pakai PostgreSQL", True),
        ("technical", "git hub", "GitHub", "Buka git hub", "Buka GitHub", True),
        ("name", "Rena", "Rina", "Pemilik Rena", "Pemilik Rina", True),
        ("name", "Rena", "Rina", "Nama Rena", "Nama Rena", False),
        ("number", "15", "50", "Ada 15 kursi", "Ada 50 kursi", True),
        ("date", "12 Mei", "21 Mei", "Kirim 12 Mei", "Kirim 12 Mei", False),
        ("technical", "pos gres", "PostgreSQL", "Data hilang", "Data hilang", False),
    ]
    before, proposed, reviewed, gold = [], [], [], []
    wrong = total = 0
    for kind, heard, preferred, text, target, approve in rows:
        term = SimpleNamespace(kind=kind, heard=heard.lower(), preferred=preferred)
        result = propose(text, term)
        if result:
            total += 1
            wrong += result[0] != target
            if result[1] >= 90:
                assert kind == "technical" and result[0] == target
        before.append(text)
        proposed.append(result[0] if result else text)
        reviewed.append(result[0] if approve else text)
        gold.append(target)
    scores = [round(jiwer.wer(gold, stage), 4) for stage in (before, proposed, reviewed)]
    print("LOCAL_CORRECTION", scores, wrong, total)
    assert wrong == 2 and total == 6
    assert scores[2] == 0 < scores[1] < scores[0]


def test_extractive_summary_and_task_baseline():
    cases = [
        ("Lina akan mengirim faktur hari Jumat.", True),
        ("Anna will send the invoice on Friday.", True),
        ("Lina akan mengirim invoice hari Jumat.", True),
        ("Tim belum sepakat tentang tanggal peluncuran.", False),
        ("The group did not reach a decision.", False),
        ("Tim menolak perubahan deadline.", False),
    ]
    tp = fp = fn = 0
    for text, task in cases:
        assert summarize_text(text) == "- " + text
        items = extract_action_items(text)
        assert all(t["task"] in text and all(not t[k] or t[k] in text for k in ("due", "owner"))
                   for t in items)
        tp += bool(items) and task
        fp += bool(items) and not task
        fn += not items and task
    print("LOCAL_TASKS", tp, fp, fn)
    assert (tp, fp, fn) == (3, 0, 0)
