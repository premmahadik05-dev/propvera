"""Public (no sign-in) endpoints used by the marketing landing page.

Only one exists: an opt-in "try the AI" box. It reads and writes NO application data (no database access at all), stores nothing the
visitor types, and is disabled unless PROPVERA_PUBLIC_AI_DEMO=true. It reuses the same classifier and prompt as the signed-in feature,
including its rule that the text is untrusted data. It is limited per client IP and in total per hour so it cannot run up an API bill.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from .. import ai, config, ratelimit

router = APIRouter(prefix="/api/public", tags=["public"])
MAX_CHARS = 600


def _state() -> dict:
    s = ai.ai_status()
    if not config.PUBLIC_AI_DEMO:
        return {"available": False, "code": "demo_disabled", "reason": "The live AI demo is switched off on this server. The example on this page uses sample data, not live AI."}
    if not s["configured"]:
        return {"available": False, "code": "not_configured", "reason": "AI is not configured on this server (no API key), so the live demo is unavailable."}
    return {"available": True, "code": "ok", "reason": "", "provider": s["provider"]}


@router.get("/ai-demo")
def ai_demo_status():
    return {**_state(), "max_chars": MAX_CHARS, "disclaimer": ai.DISCLAIMER}


class DemoIn(BaseModel):
    text: str = Field(min_length=10, max_length=MAX_CHARS)

    @field_validator("text")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 10:
            raise ValueError("Describe the issue in at least 10 characters")
        return v


@router.post("/ai-demo")
def ai_demo(body: DemoIn, request: Request):
    st = _state()
    if not st["available"]:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, {"code": st["code"], "message": st["reason"]})
    ip = ratelimit.client_ip(request)
    if not ratelimit.hit(f"pubai|{ip}", config.PUBLIC_AI_DEMO_PER_IP_PER_HOUR, 3600) or not ratelimit.hit("pubai|ALL", config.PUBLIC_AI_DEMO_TOTAL_PER_HOUR, 3600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "The live demo limit has been reached. Please try again later.", headers={"Retry-After": "3600"})
    try:
        out = ai.classify("Sample request typed on the website", body.text, "Sample property (website demo), unit 0")
    except ai.AIError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, {"code": e.code, "message": e.message})
    r = out.result
    return {"source": out.provider, "model": out.model, "demo": True, "note": ai.DISCLAIMER,
            "result": {"summary": r.summary, "category": r.category, "suggested_priority": r.suggested_priority, "recommended_trade": r.recommended_trade,
                       "safety_concern": r.safety_concern, "safety_notes": r.safety_notes, "missing_information": r.missing_information,
                       "follow_up_questions": r.follow_up_questions, "confidence": r.confidence}}
