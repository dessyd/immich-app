# Immich pHash Plugin - Makefile
# Use `make help` to see available commands

.PHONY: help install dev install-dev lint format test type-check clean docker-build docker-up docker-down

# Default Python
PYTHON ?= python
PIP ?= pip

# Virtual environment
VENV ?= .venv
VENV_PYTHON ?= $(VENV)/bin/python
VENV_PIP ?= $(VENV)/bin/pip

# Project paths
SRC_DIR ?= src
TESTS_DIR ?= tests

# Colors for output
GREEN := \033[0;32m
YELLOW := \033[1;33m
NC := \033[0m

help:  # Show this help message
	@echo "Immich pHash Plugin - Available Commands"
	@echo "========================================"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*#' $(MAKEFILE_LIST) | sort | while read -r line; do \
		cmd=$$(echo "$$line" | cut -d: -f1 | tr -d ' '); \
		desc=$$(echo "$$line" | cut -d'#' -f2 | sed 's/^[ \t]*//'); \
		printf "  $(GREEN)%-20s$(NC) %s\n" "$$cmd" "$$desc"; \
	end
	@echo ""

install:  # Install the package and dependencies
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	@echo "$(GREEN)Dependencies installed successfully$(NC)"

install-dev:  # Install development dependencies
	$(PIP) install --upgrade pip
	$(PIP) install -e .[dev]
	@echo "$(GREEN)Development dependencies installed successfully$(NC)"

# Create virtual environment
venv:
	$(PYTHON) -m venv $(VENV)
	@echo "$(GREEN)Virtual environment created at $(VENV)$(NC)"

# Activate virtual environment and install
install-venv: venv
	$(VENV_PIP) install --upgrade pip
	$(VENV_PIP) install -e .[dev]
	@echo "$(GREEN)Package installed in virtual environment$(NC)"
	@echo "To activate: source $(VENV)/bin/activate"

# Linting
lint:
	$(VENV_PYTHON) -m ruff check $(SRC_DIR) $(TESTS_DIR)
	@echo "$(GREEN)Linting passed$(NC)"

# Format code
format:
	$(VENV_PYTHON) -m ruff format $(SRC_DIR) $(TESTS_DIR)
	@echo "$(GREEN)Code formatted$(NC)"

# Run tests
test:
	$(VENV_PYTHON) -m pytest $(TESTS_DIR) -v --cov=$(SRC_DIR) --cov-report=term-missing
	@echo "$(GREEN)Tests completed$(NC)"

# Type checking
type-check:
	$(VENV_PYTHON) -m mypy $(SRC_DIR)
	@echo "$(GREEN)Type checking passed$(NC)"

# Clean up
clean:
	rm -rf $(VENV)
	rm -rf __pycache__ */__pycache__ */*/__pycache__
	rm -rf .mypy_cache .pytest_cache .ruff_cache
	rm -rf *.pyc *.pyo *.pyd
	rm -rf dist/ build/ *.egg-info/
	@echo "$(GREEN)Cleaned up build artifacts$(NC)"

# Docker commands
docker-build:  # Build Docker image
	docker build -t immich-phash-plugin:latest .
	@echo "$(GREEN)Docker image built$(NC)"

docker-up:  # Start Docker containers
	docker-compose up -d
	@echo "$(GREEN)Docker containers started$(NC)"

docker-down:  # Stop Docker containers
	docker-compose down
	@echo "$(GREEN)Docker containers stopped$(NC)"

docker-logs:  # Show Docker logs
	docker logs -f immich-phash-plugin

# Run the plugin
run:  # Run the plugin server
	$(VENV_PYTHON) -m uvicorn src.main:app --host 0.0.0.0 --port 3000 --reload

# CLI commands
cli-scan:  # Run a duplicate scan via CLI
	$(VENV_PYTHON) -m immich_phash_plugin.cli.main scan

cli-health:  # Check plugin health via CLI
	$(VENV_PYTHON) -m immich_phash_plugin.cli.main health

# Setup
setup: .env  # Create .env file interactively
	@echo "Running setup..."
	$(VENV_PYTHON) -m immich_phash_plugin.cli.main setup

.env: .env.example
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "$(YELLOW)Created .env from .env.example$(NC)"; \
		echo "Please edit .env with your settings"; \
	fi

# Pre-commit hooks
pre-commit:
	$(VENV_PYTHON) -m ruff format $(SRC_DIR) $(TESTS_DIR)
	$(VENV_PYTHON) -m ruff check $(SRC_DIR) $(TESTS_DIR)
	$(VENV_PYTHON) -m mypy $(SRC_DIR)
	@echo "$(GREEN)Pre-commit checks passed$(NC)"

# Full quality check
quality: lint format type-check test
	@echo "$(GREEN)All quality checks passed$(NC)"
