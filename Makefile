.PHONY: help init up dev cert down reset ps logs migrate load publish add-layer delete-layer load-source delete-source tiger layers sources revision check-migrations psql lock

# Docker attaches build provenance by default, which gives every rebuild a new image ID and
# makes `up --build` restart containers that have not changed. Turning it off keeps IDs stable.
export BUILDX_NO_DEFAULT_ATTESTATIONS := 1

# Run a command inside the already-running pipelines worker container.
PIPELINES := docker compose exec -T pipelines

help: ## List targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-18s %s\n", $$1, $$2}'

init: up ## Start everything and wait for the startup pipeline (tables, data, layers)
	$(PIPELINES) python -m healthgps.pipelines trigger startup
	@echo "Ready: $$(sed -n 's/^PUBLIC_URL=//p' .env 2>/dev/null | grep . || echo https://localhost)"

up: proxy/certs/server.crt ## Build and start the services, with the UI built for production
	UI_MODE=prod docker compose up --build -d

dev: proxy/certs/server.crt ## Like up, but with the Vite dev server (live reload) for the UI
	UI_MODE=dev docker compose up --build -d

cert: proxy/certs/server.crt ## Make a self-signed HTTPS certificate for localhost, if there is none

# Only made when missing: a certificate already in proxy/certs (e.g. for a server's
# address, see README.md) is left alone.
proxy/certs/server.crt:
	mkdir -p proxy/certs
	openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
		-keyout proxy/certs/server.key -out proxy/certs/server.crt -subj "/CN=healthgps" \
		-addext "subjectAltName=DNS:localhost,IP:127.0.0.1"

down: ## Stop everything (data is kept)
	docker compose down

reset: ## Stop everything and DELETE the database and GeoServer volumes
	docker compose down -v

ps: ## Show service status
	docker compose ps -a

logs: ## Follow logs (make logs s=api for one service)
	docker compose logs -f $(s)

migrate: ## Create or update database tables (Alembic)
	$(PIPELINES) sh -c 'cd /app/models && alembic upgrade head'

load: ## Reload every source's CSV (make load layer=efos for one layer)
	$(PIPELINES) python -m healthgps.pipelines trigger load_csv $(if $(layer),--layer $(layer))

publish: ## Re-publish to GeoServer (make publish layer=efos for one layer)
	$(PIPELINES) python -m healthgps.pipelines trigger publish_layer $(if $(layer),--layer $(layer))

add-layer: ## Create the table for, and publish, a layer that has a row (make add-layer layer=efos)
	$(PIPELINES) python -m healthgps.pipelines trigger add_layer --layer "$(layer)"

delete-layer: ## DELETE a layer: its map layer, data table, sources and row (make delete-layer layer=efos)
	$(PIPELINES) python -m healthgps.pipelines trigger delete_layer --layer "$(layer)"

load-source: ## Load one source's CSV into its layer (make load-source source=3)
	$(PIPELINES) python -m healthgps.pipelines trigger load_source --source "$(source)"

delete-source: ## DELETE one source: its rows, uploaded file and row (make delete-source source=3)
	$(PIPELINES) python -m healthgps.pipelines trigger delete_source --source "$(source)"

# The two loads are queued together, so the worker can run them at the same time. Fails if
# either fails.
tiger: ## Download and load TIGER/Line states and counties for a year, once (make tiger year=2026)
	$(PIPELINES) python -m healthgps.pipelines trigger load_tiger_states --year "$(year)" & states=$$!; \
	$(PIPELINES) python -m healthgps.pipelines trigger load_tiger_counties --year "$(year)"; counties=$$?; \
	wait $$states && exit $$counties

revision: ## Draft a migration from model changes (make revision m="add table")
	$(PIPELINES) sh -c 'cd /app/models && alembic revision --autogenerate -m "$(m)"'

check-migrations: ## Fail if the models and the migrations have drifted apart
	$(PIPELINES) sh -c 'cd /app/models && alembic check'

layers: ## Show the managed_layers table
	docker compose exec -T db sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -c "select name, title, is_public, geometry_type, columns, status, row_count, published_at from managed_layers order by name"'

sources: ## Show the managed_layer_sources table
	docker compose exec -T db sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -c "select id, layer, csv, mapping, status, row_count, loaded_at from managed_layer_sources order by id"'

psql: ## Open a SQL shell
	docker compose exec db sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

lock: ## Regenerate uv.lock after changing Python dependencies
	docker run --rm -v "$(CURDIR)":/app -w /app ghcr.io/astral-sh/uv:python3.13-bookworm-slim uv lock
