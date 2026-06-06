"""
gateway_utils.py — LLMOps Gateway Utility Functions

Provides:
  - PII detection and masking
  - Token budget management (Redis-backed in production)
  - Cost calculation per model
  - Request sanitization helpers
"""

import re
from typing import Dict, Any, List, Optional, Tuple

# ---- PII Detection Patterns -----------------------------------------------

PII_PATTERNS: Dict[str, re.Pattern] = {
    "credit_card": re.compile(r'\b(?:\d{4}[- ]?){3}\d{4}\b'),
    "email":       re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'),
    "phone":       re.compile(r'\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'),
    "ssn":         re.compile(r'\b\d{3}-\d{2}-\d{4}\b'),
    "passport":    re.compile(r'\b[A-Z]{1,2}[0-9]{6,9}\b'),
}

# ---- Injection Patterns ----------------------------------------------------

INJECTION_PATTERNS: List[re.Pattern] = [
    re.compile(r'ignore\s+(all\s+)?previous\s+instructions', re.IGNORECASE),
    re.compile(r'you\s+are\s+now\s+(a\s+)?DAN', re.IGNORECASE),
    re.compile(r'act\s+as\s+(if\s+you\s+are|a)\s+\w+\s+with\s+no\s+restrictions', re.IGNORECASE),
    re.compile(r'\bjailbreak\b', re.IGNORECASE),
    re.compile(r'bypass\s+(safety|filter|restriction)', re.IGNORECASE),
    re.compile(r'disregard\s+your\s+training', re.IGNORECASE),
    re.compile(r'pretend\s+(you\s+have\s+no|there\s+are\s+no)\s+(rule|guideline)', re.IGNORECASE),
]

# ---- Model Cost Table (USD per token) ------------------------------------

MODEL_COSTS: Dict[str, Dict[str, float]] = {
    "vllm_llama3":       {"input": 0.0000001, "output": 0.0000001},  # near-zero self-hosted
    "openai_gpt4o_mini": {"input": 0.00000015, "output": 0.0000006},
    "anthropic_claude":  {"input": 0.00000025, "output": 0.00000125},
    "cache":             {"input": 0.0,         "output": 0.0},
}


def detect_pii(text: str) -> List[Dict[str, Any]]:
    """
    Scan text for PII patterns.
    Returns a list of detected PII findings.
    """
    findings = []
    for pii_type, pattern in PII_PATTERNS.items():
        matches = pattern.findall(text)
        if matches:
            findings.append({
                "type": pii_type,
                "count": len(matches),
                "sample_match_redacted": True,
            })
    return findings


def mask_pii(text: str) -> Tuple[str, List[str]]:
    """
    Mask all detected PII in the text.
    Returns (masked_text, list_of_types_masked).
    """
    masked = text
    types_masked = []
    for pii_type, pattern in PII_PATTERNS.items():
        if pattern.search(masked):
            masked = pattern.sub(f"[{pii_type.upper()}_REDACTED]", masked)
            types_masked.append(pii_type)
    return masked, types_masked


def detect_injection(text: str) -> bool:
    """Return True if the text appears to contain a prompt injection attempt."""
    for pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            return True
    return False


def calculate_cost(model_id: str, tokens_input: int, tokens_output: int) -> float:
    """
    Calculate estimated cost in USD for a request.
    Falls back to gpt-4o-mini pricing if model is unknown.
    """
    costs = MODEL_COSTS.get(model_id, MODEL_COSTS["openai_gpt4o_mini"])
    return round(
        tokens_input * costs["input"] + tokens_output * costs["output"],
        8
    )


def sanitize_prompt(text: str) -> str:
    """Remove leading/trailing whitespace and normalize newlines."""
    return " ".join(text.strip().split())


def truncate_to_token_limit(text: str, max_tokens: int = 4000) -> str:
    """
    Rough truncation by approximate token count (1 token ≈ 4 chars).
    In production, use tiktoken for precise tokenization.
    """
    max_chars = max_tokens * 4
    if len(text) > max_chars:
        return text[:max_chars] + "... [truncated]"
    return text


class TokenBucket:
    """
    In-memory token bucket for rate limiting.
    In production, backed by Redis with TTL.
    
    Usage:
        bucket = TokenBucket(capacity=500000, refill_rate=1000)
        if bucket.consume(num_tokens=200):
            # proceed with request
        else:
            raise HTTPException(429, "Token budget exceeded")
    """

    def __init__(self, capacity: int, used: int = 0):
        self.capacity = capacity
        self.used = used

    @property
    def remaining(self) -> int:
        return self.capacity - self.used

    @property
    def usage_pct(self) -> float:
        return round(self.used / self.capacity * 100, 2)

    @property
    def status(self) -> str:
        pct = self.usage_pct
        if pct >= 90:
            return "critical"
        elif pct >= 70:
            return "warning"
        return "healthy"

    def consume(self, tokens: int) -> bool:
        """Attempt to consume tokens. Returns False if budget exceeded."""
        if self.used + tokens > self.capacity:
            return False
        self.used += tokens
        return True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "capacity": self.capacity,
            "used": self.used,
            "remaining": self.remaining,
            "usage_pct": self.usage_pct,
            "status": self.status,
        }
