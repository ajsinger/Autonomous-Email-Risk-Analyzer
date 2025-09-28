# app_agent/agent.py
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Any, Callable, List
from .sub_agents.types import SubscoreResult
from .sub_agents.header.agent import run as header_run
from .sub_agents.url.agent import run as url_run
from .sub_agents.content.agent import run as content_run
from .sub_agents.reputation.agent import run as reputation_run
from .sub_agents.reporter.agent import run as reporter_run

WEIGHTS = {
    "Header/Auth": 0.35,
    "URL": 0.30,
    "Content": 0.25,
    "Reputation": 0.10,
}

def _verdict(score: float) -> str:
    if score >= 70: return "high-risk"
    if score >= 40: return "medium-risk"
    return "low-risk"

def _aggregate(subs: List[SubscoreResult]) -> float:
    # Find the maximum subscore to establish the baseline
    max_score = 0.0
    for s in subs:
        if s.score > max_score:
            max_score = s.score

    # Calculate a contribution from the other scores
    # This adds a percentage of the other scores to the max
    sum_of_other_scores = 0.0
    for s in subs:
        sum_of_other_scores += s.score

    total_score = max_score + (0.15 * (sum_of_other_scores - max_score))
    
    return round(max(0.0, min(100.0, total_score)), 2)

def _safe_call(name: str, fn: Callable[[str], SubscoreResult], raw_email: str) -> SubscoreResult:
    try:
        res = fn(raw_email)
        # ensure the name matches weights to avoid accidental 0 weight
        if not getattr(res, "name", None):
            res.name = name
        return res
    except Exception as e:
        # Fail-soft: neutral score with an error note
        return SubscoreResult(
            name=name,
            score=0.0,
            reasons=[f"{name} analyzer error: {type(e).__name__}"],
            evidence={"error": str(e)}
        )

def analyze_email(raw_email: str) -> Dict[str, Any]:
    plan = [
        ("Header/Auth", header_run),
        ("URL", url_run),
        ("Content", content_run),
        ("Reputation", reputation_run),
    ]

    results: List[SubscoreResult] = []
    with ThreadPoolExecutor(max_workers=len(plan)) as ex:
        futs = {ex.submit(_safe_call, name, fn, raw_email): name for name, fn in plan}
        for fut in as_completed(futs):
            results.append(fut.result())

    subs_out = [{
        "name": r.name,
        "score": r.score,
        "reasons": r.reasons,
        "evidence": r.evidence
    } for r in results]

    score = _aggregate(results)
    v = _verdict(score)
    final_report = {
        "risk_score": score,
        "verdict": v,
        "subscores": subs_out,
        "summary": f"Final verdict: {v} ({score}/100)"
    }
    
    # Call the reporter agent to generate the human-readable summary
    human_summary = reporter_run(final_report)
    
    final_report["human_summary"] = human_summary
    
    return final_report

if __name__ == "__main__":
    import json
    sample = (
        "From: IT Support <it-help@micros0ft.com>\n"
        "Received-SPF: softfail\n"
        "Authentication-Results: dkim=fail dmarc=fail\n\n"
        "Urgent: verify your account in 24 hours.\n"
        "Reset link: http://bit.ly/reset-now\n"
        "Also visit https://micros0ft.com-security-reset.example\n"
        "Or http://203.0.113.42/login\n"
    )
    print(json.dumps(analyze_email(sample), indent=2))

    ## step 1: export GEMINI_API_KEY="YOUR_API_KEY_HERE"
    ##step 2: run website with "python3 web_app/server.py" on port 5000