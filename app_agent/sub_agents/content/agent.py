# app_agent/sub_agents/content/agent.py

import os, json, re, asyncio
from ..types import SubscoreResult
from .prompt import CONTENT_PROMPT

# ADK runner pattern (lazy creation)
from google.adk import Agent
from google.adk.runners import InMemoryRunner
from google.adk.sessions import Session
from google.genai import types

APP_NAME = "email_risk_mvp"
USER_ID = "content"

def _parse_json_or_first_object(text: str) -> dict:
    text = (text or "").strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            return {}
    return {}

async def _run_llm_async(raw_email: str, model: str, timeout: float = 8.0) -> str:
    agent = Agent(
        model=model,
        name="content_agent",
        instruction=CONTENT_PROMPT,
    )
    runner = InMemoryRunner(agent=agent, app_name=APP_NAME)
    session: Session = await runner.session_service.create_session(app_name=APP_NAME, user_id=USER_ID)

    content = types.Content(role="user", parts=[types.Part.from_text(text=raw_email)])
    chunks = []

    async def _consume():
        async for event in runner.run_async(
            user_id=USER_ID,
            session_id=session.id,
            new_message=content,
        ):
            if getattr(event, "content", None) and event.content.parts:
                t = getattr(event.content.parts[0], "text", None)
                if isinstance(t, str):
                    chunks.append(t)

    await asyncio.wait_for(_consume(), timeout=timeout)
    return "".join(chunks).strip()

def _run_llm(raw_email: str, model: str, timeout: float = 8.0) -> str:
    return asyncio.run(_run_llm_async(raw_email, model, timeout=timeout))

# -------- Heuristic fallback (fast & local) --------
_KEYWORDS = {
    "urgency": ["urgent", "immediately", "24 hours", "48 hours", "asap", "final notice"],
    "credential_harvest": ["verify your account", "password", "sign in", "login", "reset your account", "mfa", "2fa"],
    "payment_request": ["gift card", "wire transfer", "bitcoin", "crypto", "invoice", "payment"],
    "attachment_pressure": ["enable content", "enable macros", "open the attachment", "download and open"],
    "brand_mismatch": ["it support", "helpdesk", "security team", "bank", "paypal", "microsoft"],
}

def _fallback_heuristic(raw_email: str) -> SubscoreResult:
    body = (raw_email or "").lower()
    reasons = []
    cues = []

    def hit(keys):
        return any(k in body for k in keys)

    score = 0.0
    if hit(_KEYWORDS["urgency"]):
        reasons.append("Urgency/pressure language"); cues.append("urgency"); score += 20
    if hit(_KEYWORDS["credential_harvest"]):
        reasons.append("Credential reset/verification request"); cues.append("credential_harvest"); score += 30
    if hit(_KEYWORDS["payment_request"]):
        reasons.append("Payment/gift card/crypto request"); cues.append("payment_request"); score += 25
    if hit(_KEYWORDS["attachment_pressure"]):
        reasons.append("Attachment execution pressure"); cues.append("attachment_pressure"); score += 15
    if hit(_KEYWORDS["brand_mismatch"]):
        reasons.append("Authority/brand language likely out of context"); cues.append("brand_mismatch"); score += 10

    score = min(100.0, score)
    if not reasons:
        reasons = ["No obvious content red flags found"]

    return SubscoreResult(
        name="Content (LLM)",
        score=score,
        reasons=reasons,
        evidence={"mode": "fallback_heuristic", "cues": cues}
    )

def run(raw_email: str) -> SubscoreResult:
    model = os.getenv("MODEL") or "gemini-2.5-flash"
    try:
        text = _run_llm(raw_email, model, timeout=8.0)
        data = _parse_json_or_first_object(text)
        score = float(data.get("score", 0.0))
        reasons = data.get("reasons") or []
        evidence = data.get("evidence") or {}
        return SubscoreResult(
            name="Content (LLM)",
            score=max(0.0, min(100.0, score)),
            reasons=[str(r) for r in reasons][:5],
            evidence=evidence if isinstance(evidence, dict) else {"raw": evidence, "mode": "llm_json"}
        )
    except Exception as e:
        fb = _fallback_heuristic(raw_email)
        fb.reasons.insert(0, f"LLM error: {type(e).__name__}")
        fb.evidence["llm_error"] = str(e)
        return fb