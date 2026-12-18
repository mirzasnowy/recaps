"""Chunking transkrip (9.5 persis) dan dokumen knowledge base."""

from dataclasses import dataclass


@dataclass
class Chunk:
    start_ms: int
    end_ms: int
    text: str


@dataclass
class DocChunkData:
    text: str
    page: int | None


def build_chunks(segments, target_chars: int = 1200, overlap: int = 2) -> list[Chunk]:
    chunks: list[Chunk] = []
    start = 0
    while start < len(segments):
        end, size = start, 0
        while end < len(segments) and size < target_chars:
            size += len(segments[end].text)
            end += 1
        group = segments[start:end]
        if group:
            chunks.append(
                Chunk(
                    start_ms=group[0].start_ms,
                    end_ms=group[-1].end_ms,
                    text=" ".join(s.text for s in group),
                )
            )
        if end >= len(segments):
            break
        start = max(end - overlap, start + 1)  # overlap 2 segmen, selalu maju
    return chunks


def build_doc_chunks(
    paragraphs: list[tuple[str, int | None]],
    target_chars: int = 1800,
    overlap_chars: int = 200,
) -> list[DocChunkData]:
    """Gabung paragraf sampai ~1500-2000 karakter, overlap ~200 karakter."""
    chunks: list[DocChunkData] = []
    current: list[tuple[str, int | None]] = []
    size = 0

    def flush():
        if not current:
            return
        text = "\n\n".join(p for p, _ in current).strip()
        if text:
            chunks.append(DocChunkData(text=text, page=current[0][1]))

    for para, page in paragraphs:
        para = para.strip()
        if not para:
            continue
        # Paragraf raksasa dipecah per jendela karakter dengan overlap.
        while len(para) > target_chars:
            head, para = para[:target_chars], para[target_chars - overlap_chars :]
            if current:
                flush()
                current, size = [], 0
            chunks.append(DocChunkData(text=head.strip(), page=page))
        if size + len(para) > target_chars and current:
            flush()
            # Overlap: bawa ekor chunk sebelumnya.
            tail = chunks[-1].text[-overlap_chars:] if chunks else ""
            current = [(tail, page)] if tail else []
            size = len(tail)
        current.append((para, page))
        size += len(para) + 2
    flush()
    return chunks
