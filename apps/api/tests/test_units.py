"""Unit: chunking, parser ringkasan/sitasi, embedder, VAD, WER jiwer."""

import struct

import jiwer
import pytest

from app.services.asr.base import AsrSegment
from app.services.asr.vad import EnergyVad, UtteranceSegmenter
from app.services.chunking import build_chunks, build_doc_chunks
from app.services.embed import HashingEmbedder, cosine
from app.services.llm.extractive import extract_action_items
from app.services.qa import CitationSanitizer, parse_citations
from app.services.summary import parse_summary_json


def test_chunking_overlap_and_progress():
    segments = [
        AsrSegment(i * 1000, (i + 1) * 1000, "kata " * 100) for i in range(10)
    ]
    chunks = build_chunks(segments, target_chars=1200, overlap=2)
    assert len(chunks) > 1
    assert chunks[0].start_ms == 0
    assert chunks[-1].end_ms == 10000
    # Selalu maju, tidak infinite loop walau satu segmen sangat panjang.
    big = [AsrSegment(0, 1000, "x" * 5000)]
    assert len(build_chunks(big)) == 1
    assert build_chunks([]) == []


def test_doc_chunking_pages_and_overlap():
    paragraphs = [("Paragraf satu. " * 60, 1), ("Paragraf dua. " * 60, 2)]
    chunks = build_doc_chunks(paragraphs, target_chars=1000, overlap_chars=100)
    assert len(chunks) >= 2
    assert chunks[0].page == 1


def test_summary_parser_strips_fences_and_validates():
    raw = '```json\n{"summary_md": "Halo", "action_items": [{"task": "Kirim laporan"}]}\n```'
    out = parse_summary_json(raw)
    assert out.summary_md == "Halo"
    assert out.action_items[0].owner is None
    with pytest.raises(ValueError):
        parse_summary_json("bukan json")


def test_citation_parser_and_sanitizer():
    assert parse_citations("Deadline tanggal 5 [T2] dan budget [K1].") == ["T2", "K1"]
    sanitizer = CitationSanitizer({"T1", "K1"})
    out = sanitizer.feed("Jawaban [T1] dan karangan [T9] serta potong [K")
    out += sanitizer.feed("1] selesai.")
    out += sanitizer.flush()
    assert "[T9]" not in out
    assert "[T1]" in out and "[K1]" in out
    assert sanitizer.found == ["T1", "K1"]


def test_hashing_embedder_deterministic_and_semantic():
    embedder = HashingEmbedder()
    a = embedder.embed_query("deadline proyek tanggal lima")
    b = embedder.embed_passages(["deadline proyek adalah tanggal lima Desember"])[0]
    c = embedder.embed_passages(["resep masakan rendang sapi pedas"])[0]
    assert len(a) == 384
    assert cosine(a, b) > cosine(a, c)
    assert embedder.embed_query("sama") == embedder.embed_query("sama")


def test_energy_vad_and_segmenter():
    vad = EnergyVad()
    loud = struct.pack("<512h", *([10000] * 512))
    silent = struct.pack("<512h", *([0] * 512))
    assert vad.is_speech(loud)
    assert not vad.is_speech(silent)
    segmenter = UtteranceSegmenter(vad=vad)
    utterances = []
    for _ in range(31):  # ~1 detik suara
        utterances += segmenter.feed(loud)
    for _ in range(31):  # ~1 detik diam -> final
        utterances += segmenter.feed(silent)
    assert len(utterances) == 1
    start_ms, end_ms, _pcm = utterances[0]
    assert start_ms == 0
    assert end_ms > start_ms


def test_action_item_heuristic():
    items = extract_action_items(
        "Budi akan menyiapkan laporan sebelum hari Jumat. "
        "Rapat berjalan dengan lancar dan semua peserta hadir."
    )
    assert len(items) == 1
    assert items[0]["owner"] == "Budi"
    assert items[0]["due"] == "hari Jumat"


def test_wer_with_jiwer():
    norm = jiwer.Compose(
        [jiwer.ToLowerCase(), jiwer.RemovePunctuation(),
         jiwer.RemoveMultipleSpaces(), jiwer.Strip(),
         jiwer.ReduceToListOfListOfWords()]
    )
    wer = jiwer.wer(
        "deadline proyek tanggal lima",
        "deadline proyek tanggal lima",
        reference_transform=norm,
        hypothesis_transform=norm,
    )
    assert wer == 0.0
