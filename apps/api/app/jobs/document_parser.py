"""Bounded subprocess for document extraction."""

import io
import json
import sys
from pathlib import Path
from zipfile import BadZipFile, ZipFile

MAX_PAGES = 200
MAX_TEXT = 500_000
MAX_PARTS = 5000
MAX_DOCX_EXPANSION = 64 * 1024 * 1024


class LimitsExceeded(Exception):
    pass


def paragraphs(filename: str, data: bytes):
    name = filename.lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        if len(reader.pages) > MAX_PAGES:
            raise LimitsExceeded()
        for number, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ""
            if len(text) > MAX_TEXT:
                raise LimitsExceeded()
            yield from ((part, number) for part in text.split("\n\n"))
    elif name.endswith(".docx"):
        import docx

        with ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 1024 or sum(e.file_size for e in entries) > MAX_DOCX_EXPANSION:
                raise LimitsExceeded()
        document = docx.Document(io.BytesIO(data))
        yield from ((p.text, None) for p in document.paragraphs)
        for table in document.tables:
            for row in table.rows:
                yield " | ".join(c.text for c in row.cells), None
    elif name.endswith((".txt", ".md", ".markdown")):
        yield from ((p, None) for p in data.decode("utf-8", errors="replace").split("\n\n"))
    else:
        raise ValueError("unsupported format")


def extract(filename: str, data: bytes) -> list[tuple[str, int | None]]:
    total = 0
    result = []
    for value, page in paragraphs(filename, data):
        value = value.strip()
        if not value:
            continue
        total += len(value)
        if total > MAX_TEXT or len(result) >= MAX_PARTS:
            raise LimitsExceeded()
        result.append((value, page))
    return result


def main() -> int:
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
        resource.setrlimit(resource.RLIMIT_CPU, (12, 13))
        resource.setrlimit(resource.RLIMIT_FSIZE, (4 << 20, 4 << 20))
    source, dest, filename = sys.argv[1:]
    try:
        result = extract(filename, Path(source).read_bytes())
        Path(dest).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    except (LimitsExceeded, MemoryError):
        return 2
    except (BadZipFile, ValueError, OSError, KeyError):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
