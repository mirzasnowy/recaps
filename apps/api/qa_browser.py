"""Disposable loopback browser lab. No routes added to deployed services."""

import json
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import select

import local_preview


def main():
    lab = Path(os.environ["RECAPS_BROWSER_LAB"]).resolve(strict=True)
    if not (lab / "isolated").is_file():
        raise RuntimeError("Expected an isolated working directory")
    local_preview.DATA = lab / "data"
    local_preview.configure()
    os.environ.update(ASR_ENGINE="fake", SMTP_HOST="inbox.invalid",
                      SMTP_FROM="Recaps <no-reply@recaps.id>",
                      BYOK_ENCRYPTION_KEY=Fernet.generate_key().decode())
    from app.config import get_settings
    from app.db import SessionLocal
    from app.models import GroqCredential, PlanMeter, User
    from app.services import email, registration
    from app.services.llm.account import PROVIDERS

    _, base, model = PROVIDERS["groq"]

    if len(sys.argv) > 1:
        if sys.argv[1] == "oversize":
            import struct
            import wave

            # Valid mono PCM WAV. Keep the existing speech at the start and use a
            # sparse silence tail to exercise the limit without moving 500 MB.
            target = get_settings().max_upload_bytes + 2
            frames = target - 44
            assert frames % 2 == 0
            with wave.open(str(lab / "short.wav"), "rb") as sample:
                assert (sample.getnchannels(), sample.getsampwidth(), sample.getframerate()) == (
                    1, 2, 16000,
                )
                speech = sample.readframes(sample.getnframes())
            header = struct.pack(
                "<4sI4s4sIHHIIHH4sI", b"RIFF", target - 8, b"WAVE", b"fmt ", 16,
                1, 1, 16000, 32000, 2, 16, b"data", frames,
            )
            path = lab / "oversize.wav"
            with path.open("wb") as fixture:
                fixture.write(header)
                fixture.write(speech)
                fixture.truncate(target)
            with wave.open(str(path), "rb") as check:
                assert check.getnframes() * 2 == frames
                assert check.readframes(16000) == speech[:32000]
            return
        with SessionLocal() as db, db.begin():
            user = db.scalar(select(User).where(User.email == "browser@example.invalid"))
            if sys.argv[1] == "expire":
                assert user.email_verified_at is None
                user.created_at = datetime.now(UTC) - timedelta(minutes=61)
                db.flush()
                assert registration.remove_expired(db) == 1
            elif sys.argv[1] == "second":
                sample = db.scalar(select(User).where(User.email.like("%@recaps.invalid")))
                sample.email_verified_at = datetime.now(UTC)
                sample.is_internal = True
            elif sys.argv[1] == "provider-failure":
                (lab / "provider-failure").touch()
            elif sys.argv[1] == "remove-connection":
                connection = db.get(GroqCredential, user.id)
                if connection:
                    db.delete(connection)
            elif sys.argv[1] == "quota":
                meter = db.get(PlanMeter, user.id)
                meter.requests = meter.daily = 50
                meter.day = datetime.now(UTC).date().isoformat()
            elif sys.argv[1] == "deleted":
                assert user is None
        return

    def deliver(to, subject, body):
        assert to == "browser@example.invalid"
        target = lab / ("verify" if subject.startswith("Verifikasi") else "reset")
        target.write_text(body.splitlines()[1])
        return True

    def transport(self, request):
        if str(request.url) == base + "/models":
            assert request.headers["Authorization"].startswith("Bearer gsk_")
            return httpx.Response(200, json={"data": [
                {"id": model}, {"id": "openai/gpt-oss-120b"},
                {"id": "qwen/qwen3.8-27b"}, {"id": "allam-2-7b"},
                {"id": "whisper-large-v3"}, {"id": "canopylabs/orpheus-v1-english"},
                {"id": "meta-llama/llama-guard-4-12b"},
            ]})
        assert str(request.url) == base + "/chat/completions"
        failure = lab / "provider-failure"
        if failure.exists():
            failure.unlink()
            return httpx.Response(503)
        data = json.loads(request.content)
        prompt = data["messages"][-1]["content"]
        assert data["model"] == model or (
            data["model"] == "qwen/qwen3.8-27b" and prompt == "Reply with OK."
        )
        if prompt == "Reply with OK.":
            result = "OK"
        elif len(data["messages"]) == 3:
            result = "Ringkasan dari model bahasa. Budi memegang tindak lanjut."
        elif "TRANSKRIP:" in prompt:
            assert "Budi" in prompt
            result = json.dumps(dict(summary_md="Tim memulai proyek bertahap.",
                                     action_items=[dict(task="Siapkan spesifikasi", owner="Budi",
                                                        due="Jumat")]))
        else:
            context, question = prompt.split("PERTANYAAN:")
            answers = []
            if "Mars" not in question:
                for index, (quote, answer) in enumerate([
                    ("50 juta rupiah", "Anggaran lima puluh juta."),
                    ("Budi akan menyiapkan dokumen", "Penanggung jawabnya Budi."),
                    ("Kode arsip Melati", "Kode arsipnya Melati."),
                ], 1):
                    line = next((s for s in context.splitlines() if quote in s), "")
                    if line:
                        ref = re.search(r"\[([TLK]\d+)\]", line)[1]
                        answers.append(dict(index=1 if index == 3 else index, ref=ref,
                                            answer=answer, quote=quote))
            result = json.dumps(dict(answers=answers))
        return httpx.Response(200, json={
            "model": data["model"], "choices": [{"message": {"content": result}}],
            "usage": {"prompt_tokens": 42, "completion_tokens": 15},
        })

    email.send_email = deliver
    httpx.HTTPTransport.handle_request = transport
    local_preview.configure = lambda: None
    local_preview.run()


if __name__ == "__main__":
    main()
