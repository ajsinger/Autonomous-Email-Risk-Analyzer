# app_agent/sub_agents/header/agent.py
import os, json, re, asyncio
from ..types import SubscoreResult
from .prompt import HEADER_PROMPT

# ADK imports (runner pattern)
from google.adk import Agent
from google.adk.runners import InMemoryRunner
from google.adk.sessions import Session
from google.genai import types

APP_NAME = "email_risk_mvp"
USER_ID = "demo"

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
    """Create Agent + Runner, make a session, stream events, concatenate text."""
    agent = Agent(
        model=model,
        name="header_agent",
        instruction=HEADER_PROMPT,  # asks for strict JSON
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
            # Most events put text in content.parts[0].text
            if getattr(event, "content", None) and event.content.parts:
                t = getattr(event.content.parts[0], "text", None)
                if isinstance(t, str):
                    chunks.append(t)

    await asyncio.wait_for(_consume(), timeout=timeout)
    return "".join(chunks).strip()

def _run_llm(raw_email: str, model: str, timeout: float = 8.0) -> str:
    """Sync wrapper for the async runner."""
    return asyncio.run(_run_llm_async(raw_email, model, timeout=timeout))

def _fallback_heuristic(raw_email: str) -> SubscoreResult:
    lower = (raw_email or "").lower()
    reasons = []
    score = 0.0

    if "authentication-results:" in lower and "dkim=fail" in lower:
        reasons.append("DKIM fail in Authentication-Results"); score += 35
    if "authentication-results:" in lower and "dmarc=fail" in lower:
        reasons.append("DMARC fail in Authentication-Results"); score += 35
    if "received-spf: fail" in lower or "received-spf: softfail" in lower:
        reasons.append("SPF fail/softfail detected"); score += 20
    if "from:" in lower and "<" in (raw_email or "") and ">" in (raw_email or "") and "@" in (raw_email or ""):
        reasons.append("From address present (inspect domain carefully)"); score += 5

    score = min(100.0, max(0.0, score))
    if not reasons:
        reasons = ["No obvious header red flags found"]

    return SubscoreResult(
        name="Header/Auth",
        score=score,
        reasons=reasons,
        evidence={"mode": "fallback_heuristic"}
    )

def run(raw_email: str) -> SubscoreResult:
    """Use ADK runner; on any error, return a safe heuristic result."""
    model = os.getenv("MODEL", "gemini-2.5-flash")
    try:
        text = _run_llm(raw_email, model, timeout=8.0)
        data = _parse_json_or_first_object(text)

        score = float(data.get("score", 0.0))
        reasons = data.get("reasons") or []
        evidence = data.get("evidence") or {}

        return SubscoreResult(
            name="Header/Auth",
            score=max(0.0, min(100.0, score)),
            reasons=[str(r) for r in reasons][:5],
            evidence=evidence if isinstance(evidence, dict) else {"raw_evidence": evidence, "mode": "llm_json"}
        )
    except Exception as e:
        fb = _fallback_heuristic(raw_email)
        fb.reasons.insert(0, f"LLM error: {type(e).__name__}")
        fb.evidence["llm_error"] = str(e)
        return fb
