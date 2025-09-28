# app_agent/sub_agents/reputation/agent.py
import re
from ..types import SubscoreResult

# Suspicious TLDs list
_SUSPICIOUS_TLDS = {"zip", "mov", "men", "top", "xyz", "cam", "work", "surf", "pw"}

# Common brands for impersonation checks
_BRANDS = {"microsoft", "google", "apple", "paypal", "amazon", "bankofamerica", "chase", "wellsfargo", "office365", "outlook"}

# Simple confusable/normalization map for quick typosquat checks
_CONF_MAP = str.maketrans({
    "0": "o",
    "1": "l",
    "3": "e",
    "5": "s",
    "$": "s",
    "@": "a",
})

# Regex to find URLs/domains in text
_URL_RE = re.compile(
    r'(?i)\b('
    r'(?:https?://|www\.)[^\s<>"\']+'                           # http(s) or www.*
    r'|(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?(?:/[^\s<>"\']*)?'   # bare IPv4
    r')'
)

# Reserved IP address ranges to ignore
_TEST_IP_RANGES = ["127.0.0.1", "192.0.2.", "198.51.100.", "203.0.113."]


def _extract_sender_domain(text: str) -> str | None:
    """Extracts a domain from the 'From:' header."""
    # naive From: extractor: From: Name <user@domain>
    m = re.search(r'(?im)^from:\s*.*?<[^@>]+@([^>]+)>', text)
    if m:
        host = m.group(1).strip().lower()
        if host.startswith("www."):
            host = host[4:]
        return host
    # fallback "From: user@domain"
    m = re.search(r'(?im)^from:\s*[^<\n]*?([A-Za-z0-9._%+\-]+@([A-Za-z0-9.\-]+\.[A-Za-z]{2,}))', text)
    if m:
        host = m.group(2).strip().lower()
        if host.startswith("www."):
            host = host[4:]
        return host
    return None

def _extract_domains(text: str) -> list[str]:
    """Extracts all linked domains from the body."""
    hosts = []
    for m in _URL_RE.finditer(text):
        u = m.group(1)
        # host part
        h = None
        mm = re.match(r'(?i)https?://([^/]+)', u)
        if mm:
            h = mm.group(1).lower()
        else:
            # www.* or bare IP w/optional path
            h = u.split("/", 1)[0].lower()
        if h.startswith("www."):
            h = h[4:]
        hosts.append(h)
    # de-dup
    return list(dict.fromkeys(hosts))

def _is_ip_literal(host: str) -> bool:
    """Checks if a host is an IPv4 literal and not a reserved IP."""
    is_ip = bool(re.match(r'^(?:\d{1,3}\.){3}\d{1,3}$', host))
    if not is_ip:
        return False
    # Check for reserved/test ranges and ignore them
    if any(host.startswith(r) for r in _TEST_IP_RANGES):
        return False
    return True

def _tld(host: str) -> str:
    """Returns the top-level domain."""
    parts = host.split(".")
    return parts[-1] if len(parts) >= 2 else ""

def _core_label(host: str) -> str:
    """Returns the second-level label of a domain (e.g., 'google' from 'www.google.com')."""
    parts = host.split(".")
    if len(parts) >= 2:
        return parts[-2]
    return host

def _looks_like_typosquat(host: str) -> bool:
    """Checks for simple typosquatting patterns."""
    core = _core_label(host)
    norm = core.translate(_CONF_MAP).lower()
    
    for b in _BRANDS:
        # Check if normalized core is close to a brand name
        if norm == b:
            return False  # Exact match is not typosquatting
        if len(b) > 3 and abs(len(norm) - len(b)) <= 1 and (
            (b in norm and len(norm) > len(b)) or (norm in b and len(b) > len(norm))
        ):
            return True
            
        # Check for brand name with extra characters (e.g., "microsoft-secure")
        if b in norm and len(norm) - len(b) <= 3 and not norm.startswith(b + "."):
            return True
            
    # Obvious digit injection (e.g., "m1crosoft", "paypa1")
    if re.search(r'[a-z][0-9][a-z]', norm):
        return True
    
    return False

def run(raw_email: str) -> SubscoreResult:
    """Main function to run the reputation analysis."""
    text = raw_email or ""
    reasons: list[str] = []
    evidence = {"sender_domain": None, "linked_domains": [], "flags": []}
    score = 0.0

    sender = _extract_sender_domain(text)
    if sender:
        evidence["sender_domain"] = sender

    linked = _extract_domains(text)
    evidence["linked_domains"] = linked

    # Evaluate sender domain
    if sender:
        if _is_ip_literal(sender):
            reasons.append(f"Sender domain is an IP literal: {sender}")
            evidence["flags"].append("ip_literal")
            score += 25
        tld = _tld(sender)
        if tld in _SUSPICIOUS_TLDS:
            reasons.append(f"Sender uses suspicious TLD: .{tld}")
            evidence["flags"].append("suspicious_tld")
            score += 15
        if _looks_like_typosquat(sender):
            reasons.append(f"Sender domain looks like a typosquat: {sender}")
            evidence["flags"].append("typosquat")
            score += 30

    # Evaluate linked domains
    for d in linked:
        if _is_ip_literal(d):
            reasons.append(f"Link to IP literal host: {d}")
            evidence["flags"].append("ip_literal")
            score += 15
        tld = _tld(d)
        if tld in _SUSPICIOUS_TLDS:
            reasons.append(f"Suspicious TLD in link: .{tld} ({d})")
            evidence["flags"].append("suspicious_tld")
            score += 10
        if _looks_like_typosquat(d):
            reasons.append(f"Domain in link looks like a typosquat: {d}")
            evidence["flags"].append("typosquat")
            score += 20

    # Brand mismatch heuristic: if body claims a brand but sender/links don't match
    body = text.lower()
    claimed = [b for b in _BRANDS if b in body]
    if claimed and sender:
        core = _core_label(sender)
        is_match = any(b in core for b in claimed)
        if not is_match and not any(b in d for b in claimed for d in linked):
            reasons.append("Claimed brand in body doesn't match sender or linked domains")
            evidence["flags"].append("brand_mismatch")
            score += 15

    # Cap and finalize
    score = max(0.0, min(100.0, score))
    if not reasons:
        reasons = ["No obvious reputation red flags found"]

    return SubscoreResult(
        name="Reputation",
        score=score,
        reasons=list(dict.fromkeys(reasons))[:6],
        evidence=evidence
    )