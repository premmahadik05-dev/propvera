"""Photo and voice intake. Nothing here creates or changes a request: it returns a DRAFT that a person edits and confirms
(the normal 'create request' form does the creating). Uploaded photos and audio are NOT stored by these endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from .. import ai, ratelimit, speech, storage
from ..db import get_db
from ..deps import Ctx, get_owned, log, require
from ..intelligence import rules
from ..models import Property, Unit

router = APIRouter(prefix="/api/intake", tags=["intake"])
IMG = {"image/jpeg", "image/png", "image/gif", "image/webp"}
MAX_IMAGE = 5 * 1024 * 1024  # the vision API's per-image limit


def _context(db: Session, unit: Unit) -> str:
    p = db.get(Property, unit.property_id)
    return f"{p.city if p else ''}, unit {unit.unit_number}"


def _out(res, kind: str, extra: dict | None = None) -> dict:
    d = res.result.model_dump()
    return {"kind": kind, "draft": d, "provider": res.provider, "model": res.model, "confirm_required": True,
            "live_tested": False,
            "notice": "This is a draft from an AI model. 'Observed' and 'inferred' are listed separately. Nothing has been created. Check it and edit it before creating the request. "
                      "This capability has not been verified against the live provider in this build.", **(extra or {})}


@router.get("/status")
def intake_status(ctx: Ctx = Depends(require("request.write"))):
    a, sp = ai.ai_status(), speech.status()
    vision_ok = a["configured"] and a["provider"] == "anthropic"
    return {"photo": {"available": vision_ok, "live_tested": False, "message": "Photo understanding uses the configured Anthropic model." if vision_ok else a["message"]},
            "voice": {"available": sp["configured"], "live_tested": False, "message": sp["message"],
                      "extraction": "after transcription, the transcript is turned into a draft by the Anthropic model" if a["configured"] else "without an Anthropic key the transcript is shown and a rule-based draft is made"},
            "formats": {"image": ["jpg", "png", "gif", "webp"], "audio": ["wav", "mp3", "m4a", "ogg", "webm", "flac"], "max_image_mb": 5, "max_audio_mb": 10}}


@router.post("/photo")
async def photo(file: UploadFile = File(...), unit_id: int = Form(...), ctx: Ctx = Depends(require("request.write")), db: Session = Depends(get_db),
                _rl=Depends(ratelimit.limiter("ai", "AI_RATE_LIMIT_PER_MINUTE"))):
    unit = get_owned(db, Unit, unit_id, ctx, "Unit")
    data = await file.read(MAX_IMAGE + 1)
    try:
        ctype = storage.sniff(data, (file.filename or "photo").replace("\\", "/").rsplit("/", 1)[-1])
    except storage.UploadRejected as e:
        raise HTTPException(422, str(e))
    if ctype not in IMG:
        raise HTTPException(422, "Send a JPG, PNG, GIF or WebP photo")
    if len(data) > MAX_IMAGE:
        raise HTTPException(422, "The photo is larger than 5 MB")
    try:
        res = ai.extract_intake_from_image(data, ctype, _context(db, unit))
    except ai.AIError as e:
        raise HTTPException(503 if e.code in ("not_configured", "not_available") else 502, {"code": e.code, "message": e.message})
    log(db, ctx, "intake.photo_drafted", "unit", unit.id, "Photo analysed for a draft request (photo not stored)")
    db.commit()
    return _out(res, "photo")


@router.post("/voice")
async def voice(file: UploadFile = File(...), unit_id: int = Form(...), ctx: Ctx = Depends(require("request.write")), db: Session = Depends(get_db),
                _rl=Depends(ratelimit.limiter("ai", "AI_RATE_LIMIT_PER_MINUTE"))):
    unit = get_owned(db, Unit, unit_id, ctx, "Unit")
    data = await file.read(speech.MAX_AUDIO_BYTES + 1)
    try:
        ctype, ext = speech.sniff(data)
    except speech.SpeechError as e:
        raise HTTPException(422, {"code": e.code, "message": e.message})
    try:
        transcript = speech.transcribe(data, ctype, ext)
    except speech.SpeechError as e:
        raise HTTPException(503 if e.code == "not_configured" else 502, {"code": e.code, "message": e.message})
    log(db, ctx, "intake.voice_transcribed", "unit", unit.id, "Voice message transcribed for a draft request (audio not stored)")
    db.commit()
    try:
        res = ai.extract_intake_from_transcript(transcript, _context(db, unit))
        return _out(res, "voice", {"transcript": transcript})
    except ai.AIError as e:
        # The transcript is still useful: show it with a rule-based draft and say plainly what was and was not done.
        t = rules.triage(transcript[:200], transcript)
        first = transcript.strip().split(".")[0][:120] or "Voice message"
        return {"kind": "voice", "transcript": transcript, "provider": "rules", "model": None, "confirm_required": True, "live_tested": False,
                "draft": {"title": first, "description": transcript, "observed": [transcript], "inferred": [], "category": "other",
                          "suggested_priority": t.suggested_priority or "normal", "safety_concern": t.safety_concern, "uncertainties": ["Draft made by keyword rules, not AI"], "missing_information": t.missing_information},
                "notice": f"The transcript is shown, but AI extraction was unavailable ({e.code}). This draft comes from keyword rules. Nothing has been created."}
