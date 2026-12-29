"""Measure real local retrieval and returned quotes against synthetic annotated facts."""

import json
import time
import uuid
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from app.db import SessionLocal
from app.jobs.common import replace_segments_and_chunks
from app.models import DocChunk, Document, Meeting, TranscriptChunk, User
from app.services.asr.base import AsrSegment
from app.services.embed import get_embedder
from app.services.qa import ask_stream, build_context

spec = spec_from_file_location("rag_metrics", Path(__file__).parents[3] / "eval/rag/evaluate.py")
metrics = module_from_spec(spec)
spec.loader.exec_module(metrics)

# Exact evidence sentences with typed facts. All examples are fictional.
CASES = {
    "id": [
        ("Rina akan mengirim faktur pada hari Jumat.", "Siapa pengirim faktur?", "owner", "Rina"),
        (
            "Batas diskon tahunan adalah lima belas persen.",
            "Berapa batas diskon tahunan?",
            "number",
            "lima belas persen",
        ),
        (
            "Tim memutuskan menunda peluncuran aplikasi.",
            "Apa keputusan peluncuran aplikasi?",
            "decision",
            "menunda",
        ),
        ("Ketua pengadaan bernama Mira.", "Siapa ketua pengadaan?", "name", "Mira"),
        ("Tenggat laporan audit adalah Senin.", "Kapan tenggat laporan audit?", "date", "Senin"),
    ],
    "en": [
        ("Anna will send the invoice on Friday.", "Who will send the invoice?", "owner", "Anna"),
        (
            "The annual discount limit is fifteen percent.",
            "What is the annual discount limit?",
            "number",
            "fifteen percent",
        ),
        (
            "We decided to postpone the product launch.",
            "What was decided about the launch?",
            "decision",
            "postpone",
        ),
        ("The purchasing lead is Mira.", "Who is the purchasing lead?", "name", "Mira"),
        ("The audit deadline is Monday.", "When is the audit deadline?", "date", "Monday"),
    ],
    "mix": [
        ("Rina akan kirim invoice Jumat.", "Siapa pengirim invoice?", "owner", "Rina"),
        (
            "Batas annual discount adalah fifteen percent.",
            "Berapa batas annual discount?",
            "number",
            "fifteen percent",
        ),
        (
            "Tim memutuskan postpone product launch.",
            "Apa keputusan product launch?",
            "decision",
            "postpone",
        ),
        ("Nama purchasing lead adalah Mira.", "Siapa purchasing lead?", "name", "Mira"),
        (
            "Deadline laporan audit adalah Monday.",
            "Kapan deadline laporan audit?",
            "date",
            "Monday",
        ),
    ],
}


def test_ranking_and_adversarial_evidence():
    ref = {"start_ms": 100, "end_ms": 120, "text": "Setuju", "speaker": "A"}
    false = [
        dict(ref, end_ms=101),
        dict(ref, speaker="B"),
        dict(ref, text="Tidak setuju lagi") | {"start_ms": 119},
        dict(ref, text="Satu lampiran berbeda"),
    ]
    assert not any(metrics.relevance(false + [dict(ref, text="Tidak setuju.")], [ref]))
    doc = {"document_id": "approved", "text": "Limit ten."}
    assert not metrics.matches(dict(doc, document_id="obsolete"), doc)
    assert not metrics.matches({"start_ms": 0, "end_ms": 12000}, [100, 120])
    result = metrics.ranking([set(), {0}, {0}], [ref, dict(ref, speaker="B")], 3)
    assert result["precision@3"] == 1 / 3
    assert result["recall@3"] == result["context_precision@3"] == 0.5
    assert 0 < result["ndcg@3"] < 1
    q = {
        "answerable": True,
        "gold_refs": [ref, dict(ref, speaker="B")],
        "claims": [{"kind": "decision", "value": "Yes", "evidence": [0, 1]}],
    }
    r = {
        "answer": "Yes",
        "outcome": "answered",
        "citations": [ref],
        "claims": [{"kind": "decision", "value": "Yes", "citation_indexes": [0]}],
    }
    assert metrics.score(q, r)["unsupported_claim_rate"] == 1
    assert metrics.score(q, {"outcome": "error"})["failure_rate"] == 1
    assert (
        metrics.score(
            {"answerable": False, "gold_refs": []},
            {"outcome": "refusal", "answer": "Insufficient facts."},
        )["refusal_accuracy"]
        == 1
    )


def test_measured_local_rag(user_a):
    _, account = user_a
    gold, results = {}, {}
    with SessionLocal() as db:
        user = db.get(User, uuid.UUID(account["id"]))
        for lang, cases in CASES.items():
            meeting = Meeting(user_id=user.id, source="upload", status="done")
            db.add(meeting)
            db.flush()
            segments = [
                AsrSegment(i * 80000, i * 80000 + 4000, t) for i, (t, *_) in enumerate(cases)
            ]
            replace_segments_and_chunks(db, meeting, segments)
            en = lang == "en"
            noise = [
                "Bob: Shipping needs approval." if en else "Bobi: Pengiriman perlu persetujuan.",
                "The database is post grass." if en else "Basis data adalah pos gres.",
                "Last year's invoice had no limit." if en else "Faktur tahun lalu tanpa batas.",
                "The audit draft has no signature." if en else "Draf audit belum ditandatangani.",
                "Blue labels are in storage." if en else "Label biru ada di gudang.",
                "The launch rehearsal was a success."
                if en
                else "Gladi peluncuran berjalan lancar.",
                "The vendor invoice was archived." if en else "Faktur vendor sudah diarsipkan.",
            ]
            embed = get_embedder()
            for i, (text, vec) in enumerate(
                zip(noise, embed.embed_passages(noise), strict=True), 5
            ):
                db.add(
                    TranscriptChunk(
                        user_id=user.id,
                        meeting_id=meeting.id,
                        start_ms=i * 80000,
                        end_ms=i * 80000 + 4000,
                        text=text,
                        embedding=list(map(float, vec)),
                    )
                )
            docs = (
                ["Orchid quota is ten seats.", "Orchid quota is twelve seats."]
                if en
                else [
                    "Kuota Anggrek adalah sepuluh kursi.",
                    "Kuota Anggrek adalah dua belas kursi.",
                ]
            )
            docs.append("Lily cap is seven seats." if en else "Batas Melati adalah tujuh kursi.")
            for j, (text, vec) in enumerate(zip(docs, embed.embed_passages(docs), strict=True)):
                doc = Document(user_id=user.id, filename=f"policy-{lang}-{j}.txt", status="indexed")
                db.add(doc)
                db.flush()
                db.add(
                    DocChunk(
                        user_id=user.id,
                        document_id=doc.id,
                        chunk_index=0,
                        text=text,
                        embedding=list(map(float, vec)),
                    )
                )
            db.commit()
            for n, (prompt, indexes, kind) in enumerate(
                [(row[1], [i], row[2]) for i, row in enumerate(cases)]
                + [
                    (cases[0][1] + " " + cases[4][1], [0, 4], "multi_hop"),
                    (
                        "Who owns the submarine?" if en else "Siapa pemilik kapal selam?",
                        [],
                        "absent",
                    ),
                    (
                        "Has the discount doubled?" if en else "Diskon naik dua kali?",
                        [],
                        "distractor",
                    ),
                    ("Was the audit yesterday?" if en else "Audit kemarin?", [], "relative_time"),
                    (
                        "Did Mira approve shipping?" if en else "Mira menyetujui pengiriman?",
                        [],
                        "wrong_speaker",
                    ),
                    (
                        "Which PostgreSQL version?" if en else "Versi PostgreSQL berapa?",
                        [],
                        "asr_error",
                    ),
                    ("Final Orchid quota?" if en else "Kuota akhir Anggrek?", [], "conflict"),
                    (cases[0][1] + (" And address?" if en else " Dan alamatnya?"), [0], "partial"),
                    ("Lily cap?" if en else "Batas Melati?", [], "document"),
                ]
            ):
                key = f"{lang}-{n}"
                refs = [
                    dict(start_ms=segments[i].start_ms, end_ms=segments[i].end_ms, text=cases[i][0])
                    for i in indexes
                ]
                kb = kind in ("conflict", "document")
                if kind == "document":
                    refs = [dict(document_id=str(doc.id), text=docs[-1])]
                gold[key] = dict(
                    language=lang,
                    meeting=lang + "-synthetic",
                    source="document" if kb else "transcript",
                    question_type=kind,
                    answerable=bool(refs),
                    gold_refs=refs,
                    expected_outcome="partial"
                    if kind == "partial"
                    else ("answered" if refs else "refusal"),
                    challenge=kind if kind in metrics.HARD else "standard",
                    claims=[
                        dict(kind=cases[i][2], value=cases[i][3], evidence=[j])
                        for j, i in enumerate(indexes)
                    ],
                )
                if kind == "document":
                    gold[key]["claims"] = [
                        dict(kind="number", value="seven" if en else "tujuh", evidence=[0])
                    ]
                blocks, _ = build_context(db, user, meeting, prompt, kb, "post")
                start = time.perf_counter()
                events = list(ask_stream(db, user, meeting, prompt, kb, "post"))
                latency = (time.perf_counter() - start) * 1000
                answer = "".join(data["t"] for event, data in events if event == "token")
                cites, predicted = [], []
                for pos, citation in enumerate(dict(events)["citations"]["items"]):
                    # A multi-part question can return two distinct quotes with one block ref.
                    paragraph = answer.split("\n\n")[pos]
                    assert paragraph.endswith("[" + citation["ref"] + "]")
                    quote = paragraph.split("” [")[0].lstrip("“")
                    cites.append(dict(citation, text=quote))
                    if quote == docs[-1]:
                        predicted.append(
                            dict(
                                kind="number",
                                value="seven" if en else "tujuh",
                                citation_indexes=[len(cites) - 1],
                            )
                        )
                    for sentence, _, ckind, value in cases:
                        if quote == sentence:
                            predicted.append(
                                dict(kind=ckind, value=value, citation_indexes=[len(cites) - 1])
                            )
                results[key] = dict(
                    answer=answer,
                    outcome=dict(events)["done"]["outcome"],
                    citations=cites,
                    claims=predicted,
                    latency_ms=latency,
                    cost_usd=0,
                    input_tokens=0,
                    output_tokens=0,
                    retrieved=[dict(b.citation, text=b.source) for b in blocks],
                )
    for key, query in gold.items():
        values = metrics.score(query, results[key])
        if (not values["outcome_accuracy"] or values.get("claim_recall", 1) != 1
                or values["citations_total"] != values["citations_valid"]):
            print("LOCAL_GAP", key, query["question_type"],
                  results[key]["outcome"], values["citations_valid"], values["citations_total"],
                  [c.get("kind") for c in results[key]["claims"]])
    report = metrics.evaluate(gold, results)
    print("LOCAL_METRICS", json.dumps({k: v for k, v in report.items() if not isinstance(v, dict)}))
    print(
        "LOCAL_CORE",
        {
            k: round(report[k], 4)
            for k in (
                "mrr",
                "ndcg@3",
                "hit@6",
                "refusal_accuracy",
                "claim_recall",
                "citation_validity",
                "unsupported_claim_rate",
                "latency_p50_ms",
                "latency_p95_ms",
            )
        },
    )
    print(
        "LOCAL_GROUPS",
        {k: (v["n"], v["outcome_accuracy"]) for k, v in report["groups"]["language"].items()},
    )
    print("LOCAL_CI", report["ci95"]["hit@3"])
    assert not report["missing_challenges"] and report["n"] == 42 and report["failure_rate"] == 0
    assert report["recall@6"] >= 0.85
    assert report["refusal_accuracy"] >= 0.9
    assert report["false_refusal_rate"] <= 0.1
    assert report["citation_validity"] >= 0.9
    assert report["claim_recall"] >= 0.85
    assert report["citation_support"] is None
    assert report["citation_claim_support"] >= 0.9


def test_quote_must_carry_claim_and_match_actual_answer():
    ref = dict(document_id="terms", text="The cap is twenty dollars.")
    gold = dict(answerable=True, gold_refs=[ref],
                claims=[dict(kind="number", value="twenty", evidence=[0])])
    response = dict(outcome="answered", answer="“The cap is twenty dollars.” [K1]",
                    citations=[ref], claims=[
                        dict(kind="number", value="twenty", citation_indexes=[0])])
    assert metrics.score(gold, response)["citations_grounded"] == 1
    for wrong in (
        dict(response, answer="The cap is not twenty dollars."),
        dict(response, citations=[dict(ref, document_id="similar")]),
        dict(response, citations=[dict(ref, supported=False)]),
        dict(response, citations=[dict(ref, text="The cap was twenty dollars.")]),
    ):
        assert metrics.score(gold, wrong)["citations_grounded"] == 0
