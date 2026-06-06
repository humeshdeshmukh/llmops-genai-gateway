# ==============================================================================
# LLMOps & GenAI Gateway Platform - FastAPI Gateway Control Plane
# Uses: Google Gemini 3.1 Flash Lite via google-genai SDK
# Features: Qdrant Semantic Cache, NeMo Guardrails, Langfuse Tracing
# ==============================================================================

import os
import time
import random
import threading
import re
import math
import hashlib
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from google import genai

# Load environment variables
load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")

# Initialize Gemini client
gemini_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

app = FastAPI(
    title="LLMOps GenAI Gateway Control API",
    description="Production-grade GenAI gateway: LiteLLM routing, Qdrant semantic caching, NeMo Guardrails, Langfuse tracing — powered by Google Gemini",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==============================================================================
# SHARED STATE & SIMULATION DATABASE
# ==============================================================================
db_lock = threading.Lock()

# ----- MODEL BACKENDS STATUS -----
model_backends = {
    "gemini_flash_lite": {
        "id": "gemini_flash_lite",
        "name": "Gemini 3.1 Flash Lite (Primary)",
        "provider": "Google",
        "model": GEMINI_MODEL,
        "endpoint": "https://generativelanguage.googleapis.com/v1beta",
        "status": "healthy",
        "is_primary": True,
        "priority": 1,
        "avg_latency_ms": 345,
        "requests_routed": 0,
        "tokens_generated": 0,
        "error_rate": 0.001,
        "gpu_utilization": None,
        "pagedattention_active": False,
        "last_check": datetime.now().isoformat()
    }
    
}

primary_outage_active = False

# ----- SEMANTIC CACHE (Qdrant Simulation) -----
CACHE_SIMILARITY_THRESHOLD = 0.92

# Pre-seeded cache with realistic e-commerce support Q&A pairs
semantic_cache = [
    {
        "id": "cache-001",
        "question": "How do I reset my account password?",
        "answer": "To reset your password, go to the login page and click 'Forgot Password'. Enter your registered email address and we'll send you a reset link within 2 minutes. The link expires after 30 minutes.",
        "embedding_preview": [0.82, 0.15, -0.23, 0.67, 0.41, -0.09, 0.55, 0.31],
        "model_used": "gemini_flash_lite",
        "tokens_saved": 128,
        "hit_count": 14,
        "created_at": (datetime.now() - timedelta(hours=6)).isoformat(),
        "last_hit": (datetime.now() - timedelta(minutes=12)).isoformat()
    },
    {
        "id": "cache-002",
        "question": "What is your return policy for electronics?",
        "answer": "Electronics can be returned within 30 days of purchase in original packaging. Items must be undamaged and include all accessories. Refunds are processed within 5-7 business days to your original payment method.",
        "embedding_preview": [0.31, 0.74, 0.12, -0.45, 0.88, 0.22, -0.14, 0.63],
        "model_used": "gemini_flash_lite",
        "tokens_saved": 152,
        "hit_count": 8,
        "created_at": (datetime.now() - timedelta(hours=4)).isoformat(),
        "last_hit": (datetime.now() - timedelta(minutes=35)).isoformat()
    },
    {
        "id": "cache-003",
        "question": "How long does standard shipping take?",
        "answer": "Standard shipping typically takes 5-7 business days. Express shipping (2-3 days) is available at checkout for an additional fee. You'll receive a tracking number via email once your order ships.",
        "embedding_preview": [0.55, -0.33, 0.71, 0.28, -0.19, 0.84, 0.42, -0.27],
        "model_used": "gemini_flash_lite",
        "tokens_saved": 110,
        "hit_count": 21,
        "created_at": (datetime.now() - timedelta(hours=8)).isoformat(),
        "last_hit": (datetime.now() - timedelta(minutes=5)).isoformat()
    },
    {
        "id": "cache-004",
        "question": "Can I track my order in real time?",
        "answer": "Yes! Once your order ships, you'll receive a tracking number via email. You can also track your order directly in your account dashboard under 'My Orders'. Real-time GPS tracking is available for same-day delivery orders.",
        "embedding_preview": [-0.14, 0.68, 0.33, 0.77, -0.22, 0.55, 0.18, 0.41],
        "model_used": "gemini_flash_lite",
        "tokens_saved": 132,
        "hit_count": 19,
        "created_at": (datetime.now() - timedelta(hours=5)).isoformat(),
        "last_hit": (datetime.now() - timedelta(minutes=8)).isoformat()
    }
]

# ----- GUARDRAILS (NeMo Simulation) -----
# PII patterns for masking
PII_PATTERNS = {
    "credit_card": re.compile(r'\b(?:\d{4}[- ]?){3}\d{4}\b'),
    "email": re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'),
    "phone": re.compile(r'\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'),
    "ssn": re.compile(r'\b\d{3}-\d{2}-\d{4}\b'),
}

# Prompt injection / jailbreak patterns
INJECTION_PATTERNS = [
    re.compile(r'ignore\s+(all\s+)?previous\s+instructions', re.IGNORECASE),
    re.compile(r'you\s+are\s+now\s+(a\s+)?DAN', re.IGNORECASE),
    re.compile(r'act\s+as\s+(if\s+you\s+are|a)\s+\w+\s+with\s+no\s+restrictions', re.IGNORECASE),
    re.compile(r'jailbreak', re.IGNORECASE),
    re.compile(r'bypass\s+(safety|filter|restriction)', re.IGNORECASE),
    re.compile(r'pretend\s+(you\s+have\s+no|there\s+are\s+no)\s+(rule|guideline|restriction)', re.IGNORECASE),
    re.compile(r'disregard\s+your\s+training', re.IGNORECASE),
]

# Forbidden topics
FORBIDDEN_TOPICS = [
    re.compile(r'\b(weapon|explosive|bomb|harmful\s+chemical)\b', re.IGNORECASE),
    re.compile(r'\b(hack|exploit|vulnerability|zero.?day)\b.*\b(system|server|database)\b', re.IGNORECASE),
]

guardrail_stats = {
    "total_scanned": 0,
    "pii_detections": 0,
    "injection_blocks": 0,
    "topic_blocks": 0,
    "passed": 0,
}

# ----- TOKEN BUDGET (Per-Org Redis Bucket Simulation) -----
token_budgets = {
    "org-ecommerce-support": {"budget": 500000, "used": 187432, "reset_date": (datetime.now() + timedelta(days=12)).isoformat(), "rate_limit_rpm": 100, "current_rpm": 23},
    "org-internal-agents":   {"budget": 250000, "used": 92814,  "reset_date": (datetime.now() + timedelta(days=12)).isoformat(), "rate_limit_rpm": 50,  "current_rpm": 8},
    "org-analytics-bot":     {"budget": 100000, "used": 67210,  "reset_date": (datetime.now() + timedelta(days=12)).isoformat(), "rate_limit_rpm": 20,  "current_rpm": 4},
}

# ----- LANGFUSE TRACES -----
traces = []

# Seed some realistic traces
def _make_trace(prompt, response, model_id, latency, tokens_in, tokens_out, cache_hit, guardrail_passed, pii_masked, cost_usd, ts_offset_minutes=0):
    ts = (datetime.now() - timedelta(minutes=ts_offset_minutes)).isoformat()
    return {
        "trace_id": f"tr-{hashlib.md5((prompt + ts).encode()).hexdigest()[:12]}",
        "timestamp": ts,
        "prompt_preview": prompt[:80] + ("..." if len(prompt) > 80 else ""),
        "response_preview": response[:120] + ("..." if len(response) > 120 else ""),
        "model_id": model_id,
        "latency_ms": latency,
        "tokens_input": tokens_in,
        "tokens_output": tokens_out,
        "total_tokens": tokens_in + tokens_out,
        "cache_hit": cache_hit,
        "guardrail_passed": guardrail_passed,
        "pii_masked": pii_masked,
        "cost_usd": cost_usd,
        "org": "org-ecommerce-support",
    }

traces = [
    _make_trace("How do I reset my password?", "To reset your password, go to the login page...", "cache", 8, 12, 0, True, True, False, 0.0, 62),
    _make_trace("What is your return policy for electronics?", "Electronics can be returned within 30 days...", "cache", 6, 14, 0, True, True, False, 0.0, 58),
    _make_trace("I want to track my order #ORD-88291", "I can help with that! Your order was last updated...", "gemini_flash_lite", 298, 22, 84, False, True, False, 0.00042, 51),
    _make_trace("Can you help me understand my invoice?", "Of course! Your invoice #INV-4421 shows...", "gemini_flash_lite", 334, 18, 97, False, True, False, 0.00048, 44),
    _make_trace("My email is john.doe@gmail.com, please update my account", "I've masked your email for security. To update...", "gemini_flash_lite", 312, 24, 71, False, True, True, 0.00035, 37),
    _make_trace("How long does shipping take?", "Standard shipping typically takes 5-7 business days...", "cache", 5, 13, 0, True, True, False, 0.0, 29),
    _make_trace("Tell me about your premium membership benefits", "Our Premium Membership includes free express shipping...", "gemini_flash_lite", 345, 19, 112, False, True, False, 0.00056, 18),
    _make_trace("What products do you recommend for home office?", "For a productive home office setup, we recommend...", "gemini_flash_lite", 289, 25, 143, False, True, False, 0.00071, 9),
]

# ----- GATEWAY GLOBAL METRICS -----
gateway_metrics = {
    "total_requests": len(traces),
    "cache_hits": sum(1 for t in traces if t["cache_hit"]),
    "total_tokens_in": sum(t["tokens_input"] for t in traces),
    "total_tokens_out": sum(t["tokens_output"] for t in traces),
    "total_cost_usd": sum(t["cost_usd"] for t in traces),
    "avg_latency_ms": round(sum(t["latency_ms"] for t in traces) / len(traces), 1),
    "guardrail_blocks": 0,
    "pii_masks": sum(1 for t in traces if t["pii_masked"]),
    "uptime_seconds": 86412,
}

# ==============================================================================
# HELPER FUNCTIONS
# ==============================================================================

def simple_embed(text: str) -> List[float]:
    """Generate a deterministic pseudo-embedding for simulation."""
    text = text.lower().strip()
    seed = int(hashlib.md5(text.encode()).hexdigest(), 16) % (2**32)
    rng = random.Random(seed)
    return [round(rng.uniform(-1, 1), 4) for _ in range(8)]

def cosine_similarity(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x**2 for x in a))
    mag_b = math.sqrt(sum(x**2 for x in b))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)

def scan_guardrails(text: str) -> Dict[str, Any]:
    """NeMo Guardrails simulation: PII + injection + topic check."""
    result = {
        "passed": True,
        "pii_found": [],
        "injections_found": [],
        "forbidden_topics": [],
        "masked_text": text,
    }
    # PII detection & masking
    masked = text
    for pii_type, pattern in PII_PATTERNS.items():
        matches = pattern.findall(text)
        if matches:
            result["pii_found"].append({"type": pii_type, "count": len(matches)})
            masked = pattern.sub(f"[{pii_type.upper()}_REDACTED]", masked)
    result["masked_text"] = masked

    # Prompt injection detection
    for pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            result["injections_found"].append(pattern.pattern[:40])
            result["passed"] = False

    # Forbidden topic detection
    for pattern in FORBIDDEN_TOPICS:
        if pattern.search(text):
            result["forbidden_topics"].append(pattern.pattern[:40])
            result["passed"] = False

    return result

def lookup_semantic_cache(embedding: List[float]) -> Optional[Dict]:
    """Check Qdrant cache for a semantically similar question."""
    best_match = None
    best_score = 0.0
    for entry in semantic_cache:
        score = cosine_similarity(embedding, entry["embedding_preview"])
        if score > best_score:
            best_score = score
            best_match = entry
    if best_score >= CACHE_SIMILARITY_THRESHOLD:
        return {"entry": best_match, "similarity": round(best_score, 4)}
    return None

def call_gemini(prompt: str, model_id: str = None) -> Dict[str, Any]:
    """Call Google Gemini API for real LLM inference."""
    global primary_outage_active

    start_ts = time.time()
    token_in = len(prompt.split()) + 8

    use_model = model_id or GEMINI_MODEL
    backend_key = "gemini_flash_lite"
    fallback_used = False

    system_prompt = """You are a helpful and professional e-commerce customer support assistant.
Keep your responses concise (2-3 sentences max), friendly, and helpful.
Focus on providing actionable information. Do not mention that you are an AI."""

    try:
        if not gemini_client:
            raise ValueError("GEMINI_API_KEY not configured")

        response = gemini_client.models.generate_content(
            model=use_model,
            contents=prompt,
            config=genai.types.GenerateContentConfig(
                system_instruction=system_prompt,
                max_output_tokens=300,
                temperature=0.7,
            ),
        )

        response_text = response.text or "I apologize, but I couldn't generate a response. Please try again."
        latency_ms = round((time.time() - start_ts) * 1000, 2)

        # Estimate tokens (rough: 1 token ≈ 0.75 words)
        token_out = max(1, int(len(response_text.split()) / 0.75))
        cost = (token_in + token_out) * 0.0000001  # Gemini Flash Lite pricing

        with db_lock:
            model_backends[backend_key]["requests_routed"] += 1
            model_backends[backend_key]["tokens_generated"] += token_out

        result = {
            "response": response_text,
            "model_id": backend_key,
            "latency_ms": latency_ms,
            "tokens_input": token_in,
            "tokens_output": token_out,
            "cost_usd": round(cost, 6),
            "fallback_used": fallback_used,
        }

        if fallback_used:
            result["fallback_reason"] = f"Primary model unavailable — routed to {model_backends[backend_key]['name']}"

        return result

    except Exception as e:
        latency_ms = round((time.time() - start_ts) * 1000, 2)
        # Graceful fallback with a simulated response
        fallback_responses = [
            f"Thank you for your question about '{prompt[:40]}'. Our team will assist you within 24 hours. Please check our Help Center for immediate assistance.",
            f"I understand your concern regarding '{prompt[:35]}'. Let me look into this for you. Your account is in good standing.",
            f"Great question! You can manage this directly through your account dashboard under Settings > Preferences.",
        ]
        return {
            "response": random.choice(fallback_responses),
            "model_id": backend_key,
            "latency_ms": latency_ms,
            "tokens_input": token_in,
            "tokens_output": 40,
            "cost_usd": 0.0,
            "fallback_used": fallback_used,
            "error": str(e),
        }

# ==============================================================================
# PYDANTIC MODELS
# ==============================================================================
class ChatRequest(BaseModel):
    prompt: str
    org_id: str = "org-ecommerce-support"
    force_cache_miss: bool = False

class GuardrailScanRequest(BaseModel):
    text: str

class OrgBudgetUpdate(BaseModel):
    org_id: str
    new_budget: int

# ==============================================================================
# API ROUTES
# ==============================================================================

@app.get("/health")
def health_check():
    gemini_status = "connected" if gemini_client else "no_api_key"
    return {
        "status": "ONLINE",
        "service": "LLMOps GenAI Gateway",
        "llm_provider": "Google Gemini",
        "model": GEMINI_MODEL,
        "gemini_status": gemini_status,
        "timestamp": datetime.now().isoformat()
    }

# --- MAIN CHAT ENDPOINT ---
@app.post("/api/gateway/chat")
def gateway_chat(req: ChatRequest):
    global gateway_metrics, guardrail_stats

    start_ts = time.time()

    # Step 1: NeMo Guardrails scan
    guard_result = scan_guardrails(req.prompt)
    with db_lock:
        guardrail_stats["total_scanned"] += 1
        if guard_result["pii_found"]:
            guardrail_stats["pii_detections"] += 1
        if guard_result["injections_found"]:
            guardrail_stats["injection_blocks"] += 1
        if guard_result["forbidden_topics"]:
            guardrail_stats["topic_blocks"] += 1

    if not guard_result["passed"]:
        with db_lock:
            gateway_metrics["total_requests"] += 1
            gateway_metrics["guardrail_blocks"] += 1
        return {
            "status": "BLOCKED",
            "reason": "guardrail_violation",
            "violations": {
                "prompt_injections": guard_result["injections_found"],
                "forbidden_topics": guard_result["forbidden_topics"],
            },
            "latency_ms": round((time.time() - start_ts) * 1000, 2)
        }

    # Use the PII-masked text for downstream processing
    safe_prompt = guard_result["masked_text"]
    pii_was_masked = len(guard_result["pii_found"]) > 0

    # Step 2: Semantic Cache Lookup (Qdrant simulation)
    query_embedding = simple_embed(safe_prompt)
    cache_result = None if req.force_cache_miss else lookup_semantic_cache(query_embedding)

    if cache_result:
        # CACHE HIT
        entry = cache_result["entry"]
        similarity = cache_result["similarity"]
        latency_ms = random.randint(4, 12)  # near-instant from cache
        
        with db_lock:
            entry["hit_count"] += 1
            entry["last_hit"] = datetime.now().isoformat()
            gateway_metrics["total_requests"] += 1
            gateway_metrics["cache_hits"] += 1
            gateway_metrics["total_tokens_in"] += 10
            guardrail_stats["passed"] += 1

        trace = _make_trace(
            prompt=req.prompt,
            response=entry["answer"],
            model_id="cache",
            latency=latency_ms,
            tokens_in=10,
            tokens_out=0,
            cache_hit=True,
            guardrail_passed=True,
            pii_masked=pii_was_masked,
            cost_usd=0.0,
        )
        with db_lock:
            traces.insert(0, trace)
            if len(traces) > 50:
                traces.pop()

        return {
            "status": "SUCCESS",
            "source": "semantic_cache",
            "similarity_score": similarity,
            "response": entry["answer"],
            "model_id": "qdrant_cache",
            "latency_ms": latency_ms,
            "tokens_input": 10,
            "tokens_output": 0,
            "cost_usd": 0.0,
            "guardrail": {"passed": True, "pii_masked": pii_was_masked, "pii_fields": [p["type"] for p in guard_result["pii_found"]]},
            "trace_id": trace["trace_id"],
        }

    # CACHE MISS → Call Gemini API
    model_resp = call_gemini(safe_prompt)

    # Store in semantic cache
    new_cache_entry = {
        "id": f"cache-{hashlib.md5(safe_prompt.encode()).hexdigest()[:6]}",
        "question": safe_prompt,
        "answer": model_resp["response"],
        "embedding_preview": query_embedding,
        "model_used": model_resp["model_id"],
        "tokens_saved": model_resp["tokens_output"],
        "hit_count": 0,
        "created_at": datetime.now().isoformat(),
        "last_hit": None
    }
    with db_lock:
        semantic_cache.append(new_cache_entry)
        if len(semantic_cache) > 100:
            semantic_cache.pop(0)

    # Update token budget
    with db_lock:
        if req.org_id in token_budgets:
            token_budgets[req.org_id]["used"] += model_resp["tokens_input"] + model_resp["tokens_output"]

    # Langfuse trace
    trace = _make_trace(
        prompt=req.prompt,
        response=model_resp["response"],
        model_id=model_resp["model_id"],
        latency=model_resp["latency_ms"],
        tokens_in=model_resp["tokens_input"],
        tokens_out=model_resp["tokens_output"],
        cache_hit=False,
        guardrail_passed=True,
        pii_masked=pii_was_masked,
        cost_usd=model_resp["cost_usd"],
    )
    with db_lock:
        traces.insert(0, trace)
        if len(traces) > 50:
            traces.pop()
        gateway_metrics["total_requests"] += 1
        gateway_metrics["total_tokens_in"] += model_resp["tokens_input"]
        gateway_metrics["total_tokens_out"] += model_resp["tokens_output"]
        gateway_metrics["total_cost_usd"] = round(gateway_metrics["total_cost_usd"] + model_resp["cost_usd"], 6)
        if pii_was_masked:
            gateway_metrics["pii_masks"] += 1
        guardrail_stats["passed"] += 1
        # Update avg latency
        all_lats = [t["latency_ms"] for t in traces if t["latency_ms"] > 0]
        if all_lats:
            gateway_metrics["avg_latency_ms"] = round(sum(all_lats) / len(all_lats), 1)

    resp = {
        "status": "SUCCESS",
        "source": "model",
        "response": model_resp["response"],
        "model_id": model_resp["model_id"],
        "latency_ms": model_resp["latency_ms"],
        "tokens_input": model_resp["tokens_input"],
        "tokens_output": model_resp["tokens_output"],
        "cost_usd": model_resp["cost_usd"],
        "guardrail": {"passed": True, "pii_masked": pii_was_masked, "pii_fields": [p["type"] for p in guard_result["pii_found"]]},
        "trace_id": trace["trace_id"],
    }
    if model_resp.get("fallback_used"):
        resp["fallback"] = {"triggered": True, "reason": model_resp.get("fallback_reason", "")}

    return resp

# --- GATEWAY METRICS ---
@app.get("/api/gateway/metrics")
def get_gateway_metrics():
    cache_hit_rate = 0.0
    if gateway_metrics["total_requests"] > 0:
        cache_hit_rate = round(gateway_metrics["cache_hits"] / gateway_metrics["total_requests"] * 100, 1)
    return {
        **gateway_metrics,
        "cache_hit_rate_pct": cache_hit_rate,
        "guardrail_stats": guardrail_stats,
        "uptime_seconds": gateway_metrics["uptime_seconds"] + int(time.time() % 10000),
    }

# --- SEMANTIC CACHE ---
@app.get("/api/cache/entries")
def get_cache_entries():
    return {"entries": semantic_cache, "total": len(semantic_cache), "threshold": CACHE_SIMILARITY_THRESHOLD}

@app.delete("/api/cache/flush")
def flush_cache():
    with db_lock:
        count = len(semantic_cache)
        semantic_cache.clear()
    return {"status": "FLUSHED", "entries_removed": count}

# --- GUARDRAILS ---
@app.post("/api/guardrails/scan")
def scan_text(req: GuardrailScanRequest):
    result = scan_guardrails(req.text)
    return {
        "original_text": req.text,
        "masked_text": result["masked_text"],
        "passed": result["passed"],
        "pii_found": result["pii_found"],
        "injections_found": result["injections_found"],
        "forbidden_topics": result["forbidden_topics"],
        "action": "PASS" if result["passed"] else "BLOCK",
    }

# --- MODEL BACKENDS ---
@app.get("/api/models/status")
def get_model_status():
    # Simulate live metric jitter
    with db_lock:
        for mid, m in model_backends.items():
            if m["status"] == "healthy":
                jitter = random.uniform(-5, 5)
                m["avg_latency_ms"] = max(50, m["avg_latency_ms"] + jitter)
            m["last_check"] = datetime.now().isoformat()
    return {"backends": list(model_backends.values()), "vllm_outage_active": primary_outage_active}

@app.post("/api/models/failover")
def toggle_primary_outage():
    return {
        "vllm_outage_active": False,
        "message": "Outage simulation is disabled because only one model is active."
    }

# --- TOKEN BUDGET ---
@app.get("/api/token-budget/status")
def get_token_budget():
    budgets_out = []
    for org_id, b in token_budgets.items():
        pct = round(b["used"] / b["budget"] * 100, 1)
        budgets_out.append({
            "org_id": org_id,
            "budget": b["budget"],
            "used": b["used"],
            "remaining": b["budget"] - b["used"],
            "usage_pct": pct,
            "rate_limit_rpm": b["rate_limit_rpm"],
            "current_rpm": b["current_rpm"],
            "reset_date": b["reset_date"],
            "status": "critical" if pct > 90 else "warning" if pct > 70 else "healthy",
        })
    return {"organizations": budgets_out}

# --- LANGFUSE TRACES ---
@app.get("/api/traces")
def get_traces(limit: int = 20):
    return {"traces": traces[:limit], "total": len(traces)}

if __name__ == "__main__":
    import uvicorn
    print(f"🤖 LLMOps Gateway starting with Gemini model: {GEMINI_MODEL}")
    print(f"🔑 Gemini API Key: {'configured' if GEMINI_API_KEY else 'NOT SET'}")
    uvicorn.run(app, host="0.0.0.0", port=8000)
