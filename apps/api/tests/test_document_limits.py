import io
import subprocess

import pytest
from pypdf import PdfWriter

from app.jobs import document_parser, index_document
from app.jobs.document_parser import MAX_PAGES, MAX_TEXT
from app.services import storage


def test_parser_extracts_text():
    assert index_document.extract_paragraphs("brief.txt", b"One\n\nTwo") == [
        ("One", None), ("Two", None),
    ]


def test_parser_rejects_documents_exceeding_limit():
    with pytest.raises(index_document.DocumentLimitExceeded):
        index_document.extract_paragraphs("brief.txt", b"a" * (MAX_TEXT + 1))
    pdf = PdfWriter()
    for _ in range(MAX_PAGES + 1):
        pdf.add_blank_page(72, 72)
    data = io.BytesIO()
    pdf.write(data)
    with pytest.raises(index_document.DocumentLimitExceeded):
        index_document.extract_paragraphs("brief.pdf", data.getvalue())


def test_parser_times_out_and_removes_temporary_files(monkeypatch):
    from pathlib import Path

    def timeout(args, **options):
        assert options["timeout"] == 18
        source = Path(args[-3])
        paths.append(source)
        assert source.exists()
        raise subprocess.TimeoutExpired(args, 18)

    paths = []
    monkeypatch.setattr(index_document.subprocess, "run", timeout)
    with pytest.raises(index_document.DocumentLimitExceeded):
        index_document.extract_paragraphs("brief.txt", b"hello")
    assert len(paths) == 1 and not paths[0].parent.exists()


def test_document_storage_read_is_bounded():
    storage.put_bytes("test/file.txt", b"abcdef")
    assert storage.read_bytes("test/file.txt", limit=6) == b"abcdef"
    with pytest.raises(ValueError, match="read limit"):
        storage.read_bytes("test/file.txt", limit=5)


def test_docx_checks_total_uncompressed_size_before_parsing(monkeypatch):
    from zipfile import ZipFile

    monkeypatch.setattr(document_parser, "MAX_DOCX_EXPANSION", 3)
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("word/document.xml", "<document/>")
    with pytest.raises(document_parser.LimitsExceeded):
        document_parser.extract("brief.docx", data.getvalue())
