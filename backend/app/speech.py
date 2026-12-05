"""Speech-to-text provider interface for voice intake.

Anthropic's Messages API (as documented when this was written) accepts images and PDFs but not audio, so transcription needs a separate provider.
"openai_compatible" calls any server that implements POST {base}/audio/transcriptions (multipart: file, model). The key comes from the
environment only. This path has NOT been run against a live provider in this build.
"""
from __future__ import annotations

import httpx2 as httpx

from . import config

MAX_AUDIO_BYTES = 10 * 1024 * 1024
# content sniffing, never trusting the client's extension alone
_MAGICS = [(b"RIFF", "audio/wav", "wav", lambda d: d[8:12] == b"WAVE"), (b"OggS", "audio/ogg", "ogg", None), (b"\x1a\x45\xdf\xa3", "audio/webm", "webm", None),
           (b"ID3", "audio/mpeg", "mp3", None), (b"\xff\xfb", "audio/mpeg", "mp3", None), (b"\xff\xf3", "audio/mpeg", "mp3", None), (b"fLaC", "audio/flac", "flac", None)]


class SpeechError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def sniff(data: bytes) -> tuple[str, str]:
    if not data:
        raise SpeechError("empty", "The recording is empty")
    if len(data) > MAX_AUDIO_BYTES:
        raise SpeechError("too_large", "The recording is larger than 10 MB")
    for magic, ctype, ext, extra in _MAGICS:
        if data.startswith(magic) and (extra is None or extra(data)):
            return ctype, ext
    if data[4:8] == b"ftyp":
        return "audio/mp4", "m4a"
    raise SpeechError("unsupported_format", "Unsupported audio format. Use WAV, MP3, M4A, OGG, WebM or FLAC.")


def status() -> dict:
    p = config.SPEECH_PROVIDER
    if p == "openai_compatible":
        if not config.SPEECH_API_KEY:
            return {"provider": p, "configured": False, "message": "Speech provider selected but PROPVERA_SPEECH_API_KEY is empty."}
        return {"provider": p, "configured": True, "model": config.SPEECH_MODEL, "message": "Speech provider configured. Live transcription NOT tested in this build."}
    return {"provider": "", "configured": False, "message": "No speech provider configured (PROPVERA_SPEECH_PROVIDER). Voice intake is unavailable; type or paste the message instead."}


def transcribe(data: bytes, ctype: str, ext: str) -> str:
    s = status()
    if not s["configured"]:
        raise SpeechError("not_configured", s["message"])
    try:
        r = httpx.post(config.SPEECH_BASE_URL.rstrip("/") + "/audio/transcriptions", headers={"Authorization": f"Bearer {config.SPEECH_API_KEY}"},
                       data={"model": config.SPEECH_MODEL}, files={"file": (f"audio.{ext}", data, ctype)}, timeout=90)
    except httpx.TimeoutException:
        raise SpeechError("timeout", "The speech provider took too long.")
    except httpx.HTTPError:
        raise SpeechError("connection_error", "Could not reach the speech provider.")
    if r.status_code in (401, 403):
        raise SpeechError("auth_failed", "The speech provider rejected the key.")
    if r.status_code == 429:
        raise SpeechError("rate_limited", "The speech provider rate limit was hit.")
    if r.status_code != 200:
        raise SpeechError("api_error", f"The speech provider returned HTTP {r.status_code}.")
    try:
        text = str(r.json()["text"]).strip()
    except (KeyError, ValueError, TypeError):
        raise SpeechError("invalid_output", "The speech provider returned an unreadable answer.")
    if not text:
        raise SpeechError("no_speech", "No speech was recognised in the recording.")
    return text[:6000]
