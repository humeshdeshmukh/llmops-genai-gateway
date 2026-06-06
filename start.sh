#!/bin/bash
# ==============================================================================
# LLMOps GenAI Gateway Platform - Bootstrapping Script
# Simulates: LiteLLM, vLLM, Qdrant Semantic Cache, NeMo Guardrails, Langfuse
# ==============================================================================
set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
PURPLE='\033[0;35m'
NC='\033[0m'

echo -e "${CYAN}============================================================${NC}"
echo -e "${CYAN}   🤖 BOOTSTRAPPING LLMOPS GENAI GATEWAY PLATFORM          ${NC}"
echo -e "${CYAN}   LiteLLM · vLLM · Qdrant · NeMo Guardrails · Langfuse   ${NC}"
echo -e "${CYAN}============================================================${NC}"

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

# Validate Docker
if ! docker info > /dev/null 2>&1; then
  echo -e "${RED}❌ Docker is not running. Please start Docker first.${NC}"
  exit 1
fi

echo -e "\n${BLUE}>>> [STEP 1/5] Configuring Docker Network 'llmops-net'...${NC}"
docker network create llmops-net 2>/dev/null || true

echo -e "\n${BLUE}>>> [STEP 2/5] Cleaning existing containers...${NC}"
docker rm -f llmops-backend llmops-frontend 2>/dev/null || true

echo -e "\n${BLUE}>>> [STEP 3/5] Building & Starting FastAPI Gateway Backend...${NC}"
echo -e "${YELLOW}    ↳ Simulates: LiteLLM routing, Qdrant cache, NeMo Guardrails, Langfuse${NC}"
docker build -t llmops-backend -f Dockerfile.backend .
docker run -d \
  --name llmops-backend \
  --network llmops-net \
  --env-file .env \
  -p 8000:8000 \
  llmops-backend

echo -e "\n${BLUE}>>> [STEP 4/5] Building & Starting React Dashboard (Nginx)...${NC}"
echo -e "${YELLOW}    ↳ Chat Playground, Model Router, Cache Explorer, Langfuse Traces${NC}"
docker build -t llmops-frontend -f Dockerfile.frontend .
docker run -d \
  --name llmops-frontend \
  --network llmops-net \
  -p 3000:3000 \
  llmops-frontend

echo -e "\n${YELLOW}⏳ Waiting for Gateway API to initialize...${NC}"
retries=15
while [ $retries -gt 0 ]; do
  if curl -s http://localhost:8000/health | grep -q "ONLINE"; then
    echo -e "${GREEN}✓ Gateway API verified ONLINE!${NC}"
    break
  fi
  sleep 2
  retries=$((retries-1))
done

if [ $retries -eq 0 ]; then
  echo -e "${RED}⚠️  Warning: Gateway did not respond. Check: docker logs llmops-backend${NC}"
fi

echo -e "\n${BLUE}>>> [STEP 5/5] Verifying model backends...${NC}"
BACKENDS=$(curl -s http://localhost:8000/api/models/status 2>/dev/null | grep -o '"status":"healthy"' | wc -l || echo "0")
echo -e "${GREEN}    ✓ ${BACKENDS} model backend(s) reporting healthy${NC}"

echo -e "\n${GREEN}============================================================${NC}"
echo -e "${GREEN}  🎉 LLMOps GenAI Gateway Platform is Live!                ${NC}"
echo -e "${GREEN}============================================================${NC}"
echo -e "${CYAN}🖥️  Dashboard:       http://localhost:3000${NC}"
echo -e "${CYAN}⚙️   API Docs:        http://localhost:8000/docs${NC}"
echo -e "${CYAN}🩺  Health:          http://localhost:8000/health${NC}"
echo -e "${CYAN}📊  Gateway Metrics: http://localhost:8000/api/gateway/metrics${NC}"
echo -e "${CYAN}🗃️   Semantic Cache:  http://localhost:8000/api/cache/entries${NC}"
echo -e "${CYAN}🔍  Traces:          http://localhost:8000/api/traces${NC}"
echo -e "${GREEN}============================================================${NC}"
echo -e "${PURPLE}  Stack: Kong → LiteLLM → NeMo → Qdrant → Gemini/vLLM${NC}"
echo -e "${GREEN}============================================================${NC}"
echo -e "To view logs:  docker logs -f llmops-backend"
echo -e "To stop:       ./stop.sh"
echo -e "${GREEN}============================================================${NC}\n"
