#!/bin/bash
# ==============================================================================
# LLMOps GenAI Gateway Platform - Stop Script
# ==============================================================================

CYAN='\033[0;36m'
GREEN='\033[0;32m'
NC='\033[0m'

echo -e "${CYAN}============================================================${NC}"
echo -e "${CYAN}       Stopping LLMOps Gateway Platform Containers          ${NC}"
echo -e "${CYAN}============================================================${NC}"

docker rm -f llmops-backend llmops-frontend 2>/dev/null || true
docker network rm llmops-net 2>/dev/null || true

echo -e "${GREEN}✓ LLMOps Gateway containers stopped and networks deleted.${NC}"
echo -e "${GREEN}============================================================${NC}"
