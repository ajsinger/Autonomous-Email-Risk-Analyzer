# app_agent/sub_agents/url/agent.py
import re
from ..types import SubscoreResult

_URL_RE = re.compile(
    r'(?i)\b((?:https?://|www\.)[^\s<>"\'\)\]]+)|\b((?:[0-9]{1,3}\.){3}[0-9]{1,3}(?::\d{1,5})?(?:/[^\s<>"\')\]]*)?)'
)

_SHORTENERS = {
    "bit.ly","tinyurl.com","t.co","goo.gl","ow.ly","is.gd","buff.ly","cutt.ly","rebrand.ly","shorturl.at",
}

_SUSPICIOUS_TLDS = {
    "zip","mov","men","top","xyz","cam","work","surf","pw",
}

def _domain(host: str) -> str:
    host = host.lower()
    if host.startswith("www."): host = host[4:]
    return host

def _host_from_url(u: str) -> str:
    # very light host extraction
    m = re.match(r'(?i)https?://([^/]+)', u)
    if m: return _domain(m.group(1))
    if u.lower().startswith("www."): return _domain(u.split("/",1)[0])
    return _domain(u.split("/",1)[0])

def _is_ip_literal(host: str) -> bool:
    return bool(re.match(r'^(?:\d{1,3}\.){3}\d{1,3}$', host))

def _has_punycode(host: str) -> bool:
    return "xn--" in host

def _has_confusable_chars(host: str) -> bool:
    # very light check: non-ASCII letters
    try:
        host.encode("ascii")
        return False
    except UnicodeEncodeError:
        return True

def _tld(host: str) -> str:
    parts = host.split(".")
    return parts[-1] if len(parts) >= 2 else ""

def _extract_email_body(raw_email: str) -> str:
    """Extracts the body of the email by finding the first blank line."""
    if "\r\n\r\n" in raw_email:
        _, body = raw_email.split("\r\n\r\n", 1)
        return body
    if "\n\n" in raw_email:
        _, body = raw_email.split("\n\n", 1)
        return body
    return raw_email

def run(raw_email: str) -> SubscoreResult:
    # Process only the body of the email
    body = _extract_email_body(raw_email)
    
    reasons = []
    score = 0.0
    evidence = {"urls": []}

    urls = []
    for m in _URL_RE.finditer(body):
        url = m.group(1) or m.group(2)
        urls.append(url)

    urls = list(dict.fromkeys(urls))  # de-dup preserve order

    for u in urls:
        host = _host_from_url(u)
        ev = {"url": u, "host": host}
        bump = 0

        # 1) Non-HTTPS
        if u.lower().startswith("http://"):
            bump += 12; reasons.append(f"Non-HTTPS link: {u}")

        # 2) URL shortener
        if host in _SHORTENERS:
            bump += 18; reasons.append(f"URL shortener detected: {host}")

        # 3) IP literal host
        if _is_ip_literal(host):
            bump += 22; reasons.append(f"Direct IP URL: {u}")

        # 4) Punycode / confusables
        if _has_punycode(host):
            bump += 20; reasons.append(f"Punycode in host: {host}")
        if _has_confusable_chars(host):
            bump += 15; reasons.append(f"Confusable characters in host: {host}")

        # 5) Suspicious TLDs
        tld = _tld(host)
        if tld in _SUSPICIOUS_TLDS:
            bump += 10; reasons.append(f"Suspicious TLD: .{tld}")

        # Cap per-URL bump to avoid runaway
        bump = min(bump, 40)
        score += bump
        ev["score_add"] = bump
        evidence["urls"].append(ev)

    if not urls:
        reasons.append("No URLs detected")
    # Normalize final score: cap at 100
    score = max(0.0, min(100.0, score))
    if not reasons:
        reasons = ["No obvious URL red flags found"]

    return SubscoreResult(
        name="URL",
        score=score,
        reasons=list(dict.fromkeys(reasons))[:6],  # unique, top 6
        evidence=evidence
    )