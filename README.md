# 🤖 Project 12: LLMOps & GenAI Gateway Platform

> **Production-grade GenAI gateway with semantic caching, NeMo Guardrails, LiteLLM routing, and Langfuse observability** — running on Docker with a full React control-plane dashboard.

[![Stack](https://img.shields.io/badge/Stack-LiteLLM%20%7C%20vLLM%20%7C%20Qdrant%20%7C%20NeMo-blueviolet)]()
[![Dashboard](https://img.shields.io/badge/Dashboard-React%20%2B%20Vite-61dafb)]()
[![Backend](https://img.shields.io/badge/Backend-FastAPI%20%2B%20Python-009688)]()
[![Infra](https://img.shields.io/badge/Infra-Terraform%20%7C%20Helm%20%7C%20GKE-orange)]()

---

## 📋 Business Scenario

A large e-commerce platform uses GenAI to power multiple customer support chatbots and internal agents. To manage cost, prevent prompt injections or leakage of private data (PII), and route requests gracefully to open-source models (Llama-3 via vLLM) when public APIs (OpenAI/Anthropic) fail, they require a highly resilient gateway.

---

## 🏗️ Architecture

```
[Client / App] ──► [Kong API Gateway] (Rate Limits, TLS)
                          │
                          ▼
[Langfuse] ◄─────► [LiteLLM Gateway] ◄────► [NeMo Guardrails]
(Observability)           │                    (Safety Check)
                          ├────────────────────────┐
                     (Cache Hit)              (Cache Miss)
                          ▼                        ▼
                  [Qdrant Semantic Cache]    [vLLM / OpenAI Cluster]
```

---

## 🛠️ Tech Stack

| Category | Technology | Role |
|---|---|---|
| **LLM Serving** | vLLM | Self-hosted Llama-3 with PagedAttention |
| **Gateway** | LiteLLM + Kong | Routing, fallbacks, rate limiting |
| **Semantic Cache** | Qdrant | Vector similarity Q&A cache (>0.92 threshold) |
| **Safety** | NeMo Guardrails | PII masking, injection blocking, topic filters |
| **Observability** | Langfuse | Traces, latency, cost per request |
| **Frontend** | React + Vite | Control-plane dashboard |
| **Backend** | FastAPI + Python | Simulated gateway control API |
| **IaC** | Terraform (GCP) | GPU node pool provisioning |
| **K8s Deploy** | Helm | LiteLLM + vLLM Helm charts |

---

## 🚀 Quick Start

```bash
# Clone and start (requires Docker)
git clone <repo-url> && cd 12-llmops-genai-gateway
./start.sh
```

**Dashboard:** http://localhost:3000  
**API Docs:** http://localhost:8000/docs

```bash
# Stop
./stop.sh
```

---

## 📂 Repository Structure

```
├── Dockerfile.backend          # FastAPI gateway API
├── Dockerfile.frontend         # React dashboard (Vite → Nginx)
├── docker-compose.yml
├── start.sh / stop.sh
├── requirements.txt
│
├── config/
│   ├── litellm_config.yaml     # Model routing, fallbacks, rate limits
│   └── guardrails/
│       ├── config.yml          # NeMo Guardrails configuration
│       └── main.co             # Colang safety flow definitions
│
├── src/
│   ├── gateway_api.py          # FastAPI control plane (main entrypoint)
│   ├── cache_handler.py        # Qdrant semantic cache module
│   └── gateway_utils.py        # PII masking, token budget, cost calc
│
├── helm/
│   ├── litellm/Chart.yaml      # Helm chart for LiteLLM proxy
│   └── vllm-gpu/Chart.yaml     # Helm chart for vLLM GPU deployment
│
├── terraform/
│   └── gcp/
│       ├── main.tf             # GKE cluster + NVIDIA T4 GPU node pool
│       └── variables.tf
│
└── frontend/                   # React + Vite dashboard
    ├── index.html
    ├── vite.config.js
    ├── package.json
    └── src/
        ├── App.jsx             # 8-tab control plane UI
        ├── main.jsx
        └── index.css
```

---

## 🖥️ Dashboard Tabs

| Tab | Description |
|---|---|
| 📊 **Overview** | Gateway metrics, request flow diagram, guardrail stats |
| 💬 **Chat Playground** | Interactive prompt testing with live badges (cache/model/block) |
| 🗃️ **Semantic Cache** | Qdrant cache entries, embedding visualizations, flush control |
| 🔀 **Model Router** | Live status of vLLM, OpenAI, Anthropic backends + failover toggle |
| 🔍 **Langfuse Traces** | Request timeline with latency, tokens, cost, cache decisions |
| 🛡️ **Guardrails** | NeMo scanner — test PII detection, injection blocking, topics |
| 💰 **Token Budget** | Per-org Redis token bucket usage and rate limits |
| 📁 **Infra Config** | Live view of LiteLLM YAML, Colang flows, Terraform configs |

---

## ⚡ Key Features Demonstrated

### 🗃️ Semantic Cache (Qdrant)
- Cosine similarity embedding lookup with configurable threshold (0.92)
- "How do I reset my password?" and "I forgot my password" → same cache hit
- Shows tokens saved and cumulative cost reduction

### 🔀 LiteLLM Fallback Chain
- **Primary:** Llama-3 8B on vLLM (self-hosted, near-zero cost)
- **Fallback 1:** GPT-4o Mini (OpenAI API)
- **Fallback 2:** Claude 3 Haiku (Anthropic API)
- Toggle vLLM outage to watch live failover in the dashboard

### 🛡️ NeMo Guardrails
- PII masking: credit cards, emails, phone numbers, SSNs
- Prompt injection detection: DAN, jailbreak, instruction override patterns
- Forbidden topic blocking: weapons, hacking, illegal activity

### 💰 Token Budget
- Per-organization monthly token limits
- Redis-backed token buckets with RPM rate limiting
- Visual usage meters with warning/critical thresholds

---

## 🏃 Implementation Phases

| Phase | Focus |
|---|---|
| Phase 1 | **Infrastructure** — GKE GPU node pool (Terraform), Kubernetes setup |
| Phase 2 | **Gateway Config** — LiteLLM YAML, fallback chain, Qdrant cache hookup |
| Phase 3 | **Guardrails** — NeMo Colang flows, PII regex, injection patterns |
| Phase 4 | **Observability** — Self-hosted Langfuse, SDK tracing, cost dashboards |
| Phase 5 | **Load Testing** — Locust scripts for TTFT (Time to First Token) benchmarks |

---

## 🧠 Recruiter Talking Points

- **LLMOps concepts:** Semantic caching, PagedAttention memory management, LLM load balancing
- **Prompt Safety:** PII filtering, injection detection, forbidden topic guardrails
- **Cost Control:** Cache hit rates, token budgeting, multi-provider cost comparison
- **Architecture:** Kong → LiteLLM → NeMo → Qdrant → vLLM fallback chain
- **Observability:** Full request tracing with Langfuse (latency, tokens, cost)
- **IaC:** Terraform GPU node pools, Helm chart packaging for LLMs
