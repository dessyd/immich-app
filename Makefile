# Immich Management Makefile
# Usage: make <target>

.PHONY: help up down status cleanup cleanup-dry cleanup-scan health logs cleanup-logs

# Colors
GREEN := \033[0;32m
YELLOW := \033[1;33m
NC := \033[0m

help: ## Show this help message
	@echo "Immich Management Commands:"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(GREEN)%-15s$(NC) %s\n", $$1, $$2}'
	@echo ""

# Scripts directory
SCRIPTS_DIR := scripts
COMPOSE_ENV_FILES := --env-file .env.config --env-file .env.secrets

up: ## Start all services
	@test -f .env.config || { echo "Missing .env.config"; exit 1; }
	@test -f .env.secrets || { echo "Missing .env.secrets"; exit 1; }
	docker compose $(COMPOSE_ENV_FILES) up -d

down: ## Stop all services
	@echo "$(YELLOW)Stopping services...$(NC)"
	docker compose $(COMPOSE_ENV_FILES) down

status: ## Show status of all services
	@echo "$(YELLOW)Service Status:$(NC)"
	docker compose ps -a

cleanup: ## Run duplicate cleanup (automatic mode)
	@echo "$(YELLOW)Running duplicate cleanup...$(NC)"
	$(SCRIPTS_DIR)/clean_duplicates.sh

cleanup-dry: ## Run duplicate cleanup in dry-run mode
	@echo "$(YELLOW)Running duplicate cleanup (dry-run)...$(NC)"
	$(SCRIPTS_DIR)/clean_duplicates.sh --dry-run

cleanup-scan: ## Run duplicate scan only (no deletion)
	@echo "$(YELLOW)Running duplicate scan...$(NC)"
	curl -X POST http://localhost:3001/api/v1/scan \
		-H "Content-Type: application/json" \
		-d '{"similarity_threshold": 5, "force_recompute": true}' | jq

health: ## Check health of all services
	@echo "$(YELLOW)Checking service health...$(NC)"
	docker compose ps -a
	curl -s http://localhost:2283/api/users/me -H "x-api-key: $$(grep IMMICH_API_KEY .env.secrets | cut -d= -f2)" | jq '{status: "ok", user: .email}' || echo "Immich server: DOWN"
	curl -s http://localhost:3001/api/v1/health | jq || echo "pHash plugin: DOWN"

logs: ## Show all service logs (follow)
	@echo "$(YELLOW)Following all service logs (Ctrl+C to stop):$(NC)"
	docker compose $(COMPOSE_ENV_FILES) logs -f

cleanup-logs: ## Show cleanup logs
	@echo "$(YELLOW)Recent cleanup logs:$(NC)"
	ls -lh logs/ 2>/dev/null || echo "No logs directory"

install: ## Install/Update the pHash plugin
	@echo "$(YELLOW)Building pHash plugin...$(NC)"
	docker compose build immich-phash-plugin
	docker compose up -d immich-phash-plugin

# Direct script access
%:
	@if [ -f "$(SCRIPTS_DIR)/$@.sh" ]; then \
		$(SCRIPTS_DIR)/$@.sh; \
	else \
		@echo "Unknown command: $@"; \
		@make help; \
	fi
