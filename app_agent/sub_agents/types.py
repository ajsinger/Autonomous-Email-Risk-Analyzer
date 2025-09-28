from dataclasses import dataclass, field
from typing import Dict, Any, List

@dataclass
class SubscoreResult:
    name: str
    score: float              # 0–100
    reasons: List[str]
    evidence: Dict[str, Any] = field(default_factory=dict)
