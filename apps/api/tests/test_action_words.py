"""Excerpts from Whisper Small on Google FLEURS id_id dev (CC BY 4.0).

https://huggingface.co/datasets/google/fleurs — shortened ASR output.
"""

import pytest

from app.services.llm.extractive import extract_action_items, split_sentences, summarize_text


@pytest.mark.parametrize("text", [
    "Telepon satelit biasanya bukan merupakan mengganti telepon celuler.",
    "Struktur bulu menunjukan bahwa bulu tersebut tidak digunakan untuk terbang,",
    "Namun, 80% barang kami dikenakan pacar melalui tarik di negara-negara Amerika Tengah.",
])
def test_akan_suffix_is_not_a_task(text):
    assert extract_action_items(text) == []


def test_standalone_modal_still_identifies_a_task():
    text = "Karena Anda harus berada di luar ruangan dengan jarak pandang yang jelas ke satelit untuk menelepon."
    assert [item["task"] for item in extract_action_items(text)] == [text]


def test_confirmed_number_is_preserved_in_summary():
    text = "Dari 1.400 orang yang disurvei sebelum pemilihan federal tahun 2010"
    assert split_sentences(text) == [text]
    assert summarize_text(text) == "- " + text
