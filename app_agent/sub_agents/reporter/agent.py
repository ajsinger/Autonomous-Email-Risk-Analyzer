# app_agent/sub_agents/reporter/agent.py
import os, json, asyncio
from .prompt import REPORTER_PROMPT
from google.adk import Agent
from google.adk.runners import InMemoryRunner
from google.adk.sessions import Session
from google.genai import types

APP_NAME = "email_risk_mvp"
USER_ID = "reporter"

async def _run_llm_async(report_json: dict, model: str, timeout: float = 12.0) -> str:
    agent = Agent(
        model=model,
        name="reporter_agent",
        instruction=REPORTER_PROMPT,
    )
    runner = InMemoryRunner(agent=agent, app_name=APP_NAME)
    session: Session = await runner.session_service.create_session(app_name=APP_NAME, user_id=USER_ID)
    
    # Pass the full JSON report as the text input to the agent
    content = types.Content(role="user", parts=[types.Part.from_text(text=json.dumps(report_json, indent=2))])
    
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

def run(report_json: dict) -> str:
    """Synchronous wrapper for the reporter agent."""
    model = os.getenv("MODEL", "gemini-2.5-flash")
    try:
        return asyncio.run(_run_llm_async(report_json, model, timeout=12.0))
    except Exception as e:
        return f"An error occurred while generating the report: {e}"