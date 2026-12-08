# Common commands. Run `make help` to list them.
MANAGE = cd backend && uv run python manage.py
NPM = cd frontend && npm

.PHONY: help up down reset install migrate run web test lint format seed seed-demo-account check-embeddings large-file eval-retrieval eval-replies shell

help:  ## List the commands
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-18s %s\n", $$1, $$2}'

up:  ## Start Postgres in Docker and wait until it is healthy
	docker compose up -d --wait

down:  ## Stop Postgres, keeping its data
	docker compose stop

reset:  ## Delete the database and start an empty one (asks first)
	@read -p "Delete all local data? [y/N] " answer && [ "$$answer" = "y" ]
	docker compose down -v && docker compose up -d --wait && $(MANAGE) migrate

install:  ## Install backend and frontend dependencies
	cd backend && uv sync
	$(NPM) install --no-audit --no-fund

migrate:  ## Apply database migrations
	$(MANAGE) migrate

run:  ## Start the API on http://127.0.0.1:8000
	$(MANAGE) runserver

web:  ## Start the frontend on http://localhost:5173 (needs make run)
	$(NPM) run dev

test:  ## Run backend and frontend tests (they never call paid APIs)
	$(MANAGE) test
	$(NPM) test

lint:  ## Check code: Ruff for the backend; ESLint, TypeScript and Prettier for the frontend
	cd backend && uv run ruff check . && uv run ruff format --check .
	$(NPM) run lint

format:  ## Fix lint issues and format all code
	cd backend && uv run ruff check . --fix && uv run ruff format .
	$(NPM) run format

seed:  ## Create demo agents emma and james with companies and chats (no AI calls)
	$(MANAGE) seed_demo

seed-demo-account:  ## Also create agent "demo": 20 companies, 800 chats, 40,000 replies (~4 s, no AI calls)
	$(MANAGE) seed_demo --demo-account

check-embeddings:  ## Embed a few sentences with Gemini to check the key works
	$(MANAGE) check_embeddings

large-file:  ## Write a realistic 10 MB guidelines file to example_guidelines/generated/
	$(MANAGE) make_large_guidelines

eval-retrieval:  ## Compare keyword, vector and hybrid search on a 10 MB file (first run ~$0.55)
	$(MANAGE) evaluate_retrieval

eval-replies:  ## Score AI replies on 23 cases, 3 runs each (about 25 cents)
	$(MANAGE) evaluate_replies --repeats 3

shell:  ## Open a Django shell
	$(MANAGE) shell
