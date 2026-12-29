"""ExtractiveLlmClient: fallback jujur bila tidak ada LLM_API_KEY.

Sistem tetap bekerja penuh tanpa key: ringkasan ekstraktif + action item
heuristik, Q&A ekstraktif bersitasi, penolakan persis bila tidak ada bukti.
Model tercatat sebagai 'extractive-fallback', tidak menyamar jadi LLM.
"""

import json
import re
from collections import Counter
from collections.abc import Iterator

from app.services.llm.base import LlmResult
from app.services.prompts import LIVE_QA_SYSTEM_PROMPT, REFUSAL

MODEL_NAME = "extractive-fallback"

_STOPWORDS = frozenset([
    "yang", "dan", "di", "ke", "dari", "untuk", "dengan", "adalah",
    "ini", "itu", "saya", "kamu", "kita", "mereka", "dia", "apa",
    "kapan", "siapa", "dimana", "mana", "bagaimana", "kenapa", "mengapa", "apakah",
    "ada", "tidak", "the", "a", "an", "and", "or", "of",
    "to", "in", "is", "are", "was", "were", "what", "when",
    "who", "where", "how", "why", "do", "does", "pada", "dalam",
    "akan", "sudah", "juga", "atau", "bisa", "harus", "tentang", "tersebut",
])
_SENTENCE_RE = re.compile(r"[^.!?\n]+[.!?]?")
_WORD_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_BLOCK_HEAD_RE = re.compile(r"^\[([TKL]\d+)\](.*)$")


def _parse_blocks(context: str) -> list[tuple[str, str]]:
    """Pecah konteks bernomor [T1]/[K1]/[L1] per baris (linear, tanpa regex
    atas seluruh teks)."""
    blocks: list[tuple[str, list[str]]] = []
    for line in context.splitlines():
        m = _BLOCK_HEAD_RE.match(line)
        if m:
            rest = m.group(2).strip()
            if rest.startswith("(") and ")" in rest:  # buang penanda waktu/sumber
                rest = rest.split(")", 1)[1].strip()
            blocks.append((m.group(1), [rest]))
        elif blocks:
            blocks[-1][1].append(line)
    return [(ref, " ".join(parts).strip()) for ref, parts in blocks]
_ACTION_HINTS = (
    "akan ", "harus ", "perlu ", "tolong ", "deadline", "tenggat",
    "paling lambat", "sebelum hari", "action item", "tindak lanjut",
    "mengirim", "menyiapkan", "menyelesaikan", "follow up", "will send ", "will prepare ",
)
_DUE_RE = re.compile(
    r"(tanggal\s+\d{1,2}(?:\s+\w+)?|hari\s+(?:senin|selasa|rabu|kamis|jumat|sabtu|minggu)"
    r"|\b(?:senin|selasa|rabu|kamis|jumat|sabtu|minggu|monday|tuesday|wednesday|thursday|"
    r"friday|saturday|sunday)\b"
    r"|\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?)",
    re.IGNORECASE,
)
_OWNER_RE = re.compile(r"^([A-Z][a-z]+),?\s+(?:akan|harus|perlu|will|tolong|please)\b", re.ASCII)
_TASK_VERBS = re.compile(
    r"^(?:([A-Z][a-z]+),? )?(?i:kirim|uji|cek|siapkan|buat|periksa|send|test|prepare)\b"
)
_FIRST_PERSON = re.compile(r"^(?:saya|aku|i)\s+(?:akan|will|perlu|harus)\b", re.I)


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_RE.findall(text) if len(s.strip()) > 15]


# Conservative morphological equivalents for evidence matching in ID/EN.
_FORMS = {
    "pengirim": "kirim", "mengirim": "kirim", "dikirim": "kirim",
    "pengiriman": "kirim", "mengirimkan": "kirim",
    "keputusan": "putus", "memutuskan": "putus", "diputuskan": "putus",
    "menyetujui": "setuju", "disetujui": "setuju", "persetujuan": "setuju",
    "approved": "approve", "approval": "approve", "sent": "send",
}


def evidence_terms(text: str) -> set[str]:
    return {_FORMS.get(word, word) for word in _keywords(text)}


DECISION_ORDINALS = {
    1: ("keputusan pertama", "keputusan ke-1", "first decision", "decision 1"),
    2: ("keputusan kedua", "keputusan ke-2", "second decision", "decision 2"),
    3: ("keputusan ketiga", "keputusan ke-3", "third decision", "decision 3"),
}
_DECISION_POSITIONS = {
    position: re.compile(r"\b(?:" + "|".join(map(re.escape, phrases)) + r")\b", re.I)
    for position, phrases in DECISION_ORDINALS.items()
}
_DECISION_LABEL = "|".join(
    re.escape(phrase) for phrases in DECISION_ORDINALS.values() for phrase in phrases
)
_DECISION_BOUNDARY = re.compile(r"(?<=[.!?\n])\s+(?=(?:" + _DECISION_LABEL + r")\b)", re.I)
_DECISION_SEPARATOR = re.compile(
    r",? (?:dan|serta|and) (?=(?:"
    + _DECISION_LABEL
    + r")\b)", re.I,
)


def decision_positions(text: str) -> set[int]:
    normalized = " ".join(text.split())
    return {position for position, pattern in _DECISION_POSITIONS.items()
            if pattern.search(normalized)}


def split_decision_evidence(text: str) -> list[str]:
    if len(decision_positions(text)) < 2:
        return [text]
    return _DECISION_BOUNDARY.split(text)


def question_parts(question: str) -> list[str]:
    # Collapse whitespace once so separator matching never rescans a long run.
    normalized = " ".join(question.split())
    # Keep coordinated objects ("login serta upload") in the same clause.
    parts = re.split(
        r"\?|,? (?:dan|serta|and) (?=(?:siapa|apa|kapan|bagaimana|mengapa|"
        r"berapa|di mana|who|what|when|where|how|why)\b)",
        normalized, flags=re.I,
    )
    parts = [
        clause
        for part in parts
        for clause in (_DECISION_SEPARATOR.split(part) if len(decision_positions(part)) > 1
                       else [part])
    ]
    return [
        part.strip() for part in parts if part.strip() and not re.fullmatch(
            r"(?:sertakan|tambahkan|include)\s+(?:sitasi|timestamp|citations?)"
            r"(?:\s+(?:timestamp|citations?))?[.!]?", part.strip(), re.I,
        )
    ] or [question]


def _keywords(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS and len(w) > 2}


def summarize_text(text: str, max_sentences: int = 6) -> str:
    sentences = split_sentences(text)
    if not sentences:
        return text.strip()[:500]
    freq = Counter(w for s in sentences for w in _keywords(s))
    scored = []
    for i, sentence in enumerate(sentences):
        words = _keywords(sentence)
        score = sum(freq[w] for w in words) / max(len(words), 1)
        if any(hint in sentence.lower() for hint in ("sepakat", "keputusan", "deadline")):
            score += 2.0
        scored.append((score, i, sentence))
    top = sorted(scored, reverse=True)[:max_sentences]
    chosen = [s for _score, _i, s in sorted(top, key=lambda x: x[1])]
    return "\n".join(f"- {s}" for s in chosen)


def extract_action_items(text: str) -> list[dict]:
    items: list[dict] = []
    seen: set[str] = set()
    for sentence in split_sentences(text):
        low = sentence.lower()
        if re.search(
            r"\b(?:menolak|dibatalkan|tidak jadi|tidak akan|tidak perlu|belum sepakat|"
            r"cancelled|canceled|rejected|will not|do not|won't)\b", low
        ):
            continue
        label, sep, task = sentence.partition(": ")
        speaker = label if sep and re.fullmatch(r"Speaker [0-9]+", label) else None
        task = task.strip() if speaker else sentence.strip()
        if re.match(r"(?:keputusan\b|kita sepakat\b|tim sepakat\b|we decided\b)", task, re.I):
            continue
        imperative = _TASK_VERBS.match(task)
        if not imperative and not any(hint in task.lower() for hint in _ACTION_HINTS):
            continue
        if task in seen:
            continue
        seen.add(task)
        owner_match = _OWNER_RE.match(task) or imperative
        owner = owner_match.group(1) if owner_match else None
        if _FIRST_PERSON.match(task):
            owner = speaker
        elif owner and owner.casefold() in {"tolong", "please", "kita", "tim", "saya", "aku"}:
            owner = None
        due_match = _DUE_RE.search(task)
        items.append(
            {
                "task": task,
                "owner": owner,
                "due": due_match.group(1) if due_match else None,
                "ref_start_ms": None,
            }
        )
        if len(items) >= 20:
            break
    return items


class ExtractiveLlmClient:
    name = "extractive"
    last_usage = (0, 0)

    def complete(self, messages, *, model, max_tokens, temperature=0.2) -> LlmResult:
        system = " ".join(m.get("content", "") for m in messages if m.get("role") == "system")
        user = "\n".join(m.get("content", "") for m in messages if m.get("role") == "user")
        if "summary_md" in system:
            transcript = user
            for marker in ("TRANSKRIP:", "Transkrip:", "RINGKASAN BAGIAN:"):
                if marker in transcript:
                    transcript = transcript.split(marker, 1)[1]
            # Buang penanda waktu [mm:ss] di awal baris.
            transcript = re.sub(r"^\[\d+:\d{2}\]\s*", "", transcript, flags=re.MULTILINE)
            payload = {
                "summary_md": summarize_text(transcript),
                "action_items": extract_action_items(transcript),
            }
            text = json.dumps(payload, ensure_ascii=False)
        elif "KONTEKS" in user:
            text = self._answer(user, live=system == LIVE_QA_SYSTEM_PROMPT)
        else:
            text = summarize_text(user)
        return LlmResult(text=text, input_tokens=0, output_tokens=0, model=MODEL_NAME)

    def _answer(self, user: str, *, live: bool = False) -> str:
        question = user.rsplit("PERTANYAAN:", 1)[-1].strip() if "PERTANYAAN:" in user else ""
        context = user.split("KONTEKS:", 1)[-1].split("PERTANYAAN:", 1)[0]
        blocks = _parse_blocks(context)
        if not blocks:
            return REFUSAL
        parts = [evidence_terms(part) for part in question_parts(question)[:3]]
        q_words = set().union(*parts)
        candidates: list[tuple[int, str, str]] = []
        for ref, block_text in blocks:
            for sentence in split_sentences(block_text) or [block_text]:
                overlap = len(q_words & evidence_terms(sentence))
                candidates.append((overlap, ref, sentence.strip()))
        candidates.sort(key=lambda x: x[0], reverse=True)
        is_suggestion = any(
            phrase in question.lower()
            for phrase in ("jawab apa", "sebaiknya", "saran", "balas apa", "should i say")
        )
        if not candidates or (candidates[0][0] == 0 and not is_suggestion):
            return REFUSAL
        picked: list[tuple[str, str]] = []
        # Reserve a place for each clause before filling the remaining slots.
        if len(parts) > 1:
            for terms in parts:
                _, ref, sentence = max(
                    candidates, key=lambda row: len(terms & evidence_terms(row[2]))
                )
                if terms & evidence_terms(sentence) and (ref, sentence) not in picked:
                    picked.append((ref, sentence))
        for overlap, ref, sentence in candidates:
            if len(picked) >= 3 or (overlap == 0 and picked):
                break
            if sentence in [s for _r, s in picked]:
                continue
            picked.append((ref, sentence))
        body = " ".join(f"{sentence} [{ref}]" for ref, sentence in picked)
        if is_suggestion:
            if live:
                return f"Cuplikan sumber terkait: {body}"
            return f"Saran balasan berdasarkan konteks: {body}"
        return body

    def stream(self, messages, *, model, max_tokens, temperature=0.2) -> Iterator[str]:
        result = self.complete(
            messages, model=model, max_tokens=max_tokens, temperature=temperature
        )
        self.last_usage = (0, 0)
        # Alirkan per beberapa kata agar kontrak SSE token terpenuhi.
        words = result.text.split(" ")
        for i in range(0, len(words), 4):
            chunk = " ".join(words[i : i + 4])
            yield chunk + (" " if i + 4 < len(words) else "")
