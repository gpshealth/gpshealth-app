# Contributing

How to work on HealthGPS. Read [ARCHITECTURE.md](ARCHITECTURE.md) first for how the parts
fit together.

## Setup

Everything runs in Docker; you need Docker with Compose v2, and `make`. There is no host
Python environment, so do not `pip install` on the host.

## Commands

- `make init`: start everything and wait for the worker's startup task. Safe to re-run.
- `make up` / `make down` / `make ps` / `make logs s=<service>`
- `make dev`: like `make up`, but the UI runs on the Vite dev server with live reload.
  `make up` switches back to the built UI.
- `make reset`: delete the database and GeoServer volumes.
- `make migrate`, `make revision m="..."`, `make check-migrations`
- `make load [layer=<name>]`, `make publish [layer=<name>]`: reload every source's CSV,
  re-publish to GeoServer.
- `make add-layer layer=<name>`: create the table for, and publish, a layer that has a row.
- `make delete-layer layer=<name>`: remove a layer's GeoServer layer, data table, sources
  and row.
- `make load-source source=<id>`, `make delete-source source=<id>`: load or remove one source.
- `make tiger year=<year>`: download and load the TIGER/Line states and counties for a
  year, unless already loaded.
- `make layers`, `make sources` (print the two tables), `make psql` (SQL shell)
- `make lock`: regenerate `uv.lock`.
- UI checks: `docker compose run --rm ui npm run typecheck` and `npm run build`. (`make up`
  already runs the build, typecheck included; if it fails, `make logs s=ui` shows why.)
- `make help` lists them all.

Start the stack with `make up`, not a bare `docker compose up --build`: the Makefile sets a
variable that stops Docker from restarting unchanged containers on every build.

The API reloads on code changes. The UI does under `make dev`; under `make up`, run
`make up` again to rebuild it. The worker does not: `docker compose restart pipelines`
after changing `pipelines/` or `models/`.

## Rules

**Keep it plain.** This is boilerplate. Name things after what they are (`managed_layers`,
`load.py`, `add_layer`), and do not add abstractions, schemas or services for needs that
do not exist yet. Raise those for discussion first. Do not add a new service (broker,
cache, proxy) without asking.

### Python

- **Imports name the whole path:** `from healthgps.api.auth import AdminUser`, never
  `from ..auth import AdminUser`. Ruff rejects relative imports.
- **The `healthgps/` folder in each package's `src/` has no `__init__.py`.** The three
  packages share that name, and one of them claiming it would hide the other two.

### Database

- **Schema changes go through Alembic.** Never edit a migration that has been applied
  anywhere; add a new one. Run `make check-migrations` after changing a model.
- **Autogenerate is a draft.** Read the generated migration. It misses renames and data
  backfills.
- **Data tables are the one exception.** A layer's data table is created from its row and
  Alembic does not see it. Its shape comes only from `generate_layer_table()`; do not
  write its columns out anywhere else. A layer's columns and geometry type do not change
  once it is added.
- **One file per table** in `models/src/healthgps/models/tables/`, holding only the
  declaration, imported in `tables/__init__.py`.
- **Geometry columns** are named `geom`, stored in EPSG:4326, declared with
  `spatial_index=False` plus an explicit GiST `Index`.
- **Names that reach SQL are checked.** A layer's name and column names go through
  `check_layer_names()` before they are used as identifiers.

### Worker

- **A load replaces one source's rows in one transaction** (those with its `source_id`)
  and must stay safe to re-run. It never touches another source's rows.
- **The `startup` task must stay safe to repeat.** It runs on every worker start.
- **GeoServer is configured only by the worker's tasks.** Do not click changes into its
  admin console; they are lost on `make reset`.
- **A task that fails writes why to the `status`** of the layer or source it was working on.
  (The TIGER tasks work on neither; theirs is in the job's status and the log.)
- **A background table is loaded once per year.** Its task skips a year that already has
  rows, and keeps downloaded files in `data/downloads/` so they are fetched only once.
- **Background table tasks are async and make no blocking calls.** Use `httpx` and
  psycopg's async connection, and run a library with no async API (such as `pyshp`) in
  `asyncio.to_thread`.
- **Setup steps belong in the `startup` task,** not in `compose.yml` as one-shot services.

### API

- **Protect routes in the API, not the UI.** Use the `CurrentUser`, `AdminUser` or
  `OptionalUser` dependency from `auth.py`.
- **A route that reads layer data must leave out private layers when there is no user,**
  and layers that are not published. See `list_layers` and `features_at`.
- **After changing `is_public`, re-publish the layer.** GeoServer's rule is only written
  when a layer is published.
- **Routes return Pydantic models.** Keep the types in `ui/src/api.ts` in step with
  `api/src/healthgps/api/schemas.py`.
- **The API hands slow work to the worker** with `queue_task()`; it does not load data or
  call GeoServer itself.

### Sign-in

- **Keep it provider-neutral.** No Keycloak-specific code in the UI or API; provider
  details stay in the `OIDC_*` settings and `keycloak/healthgps-realm.json`.
- **Roles are named in three places:** `Role` in the API's `schemas.py`, `ROLE_NAMES` in
  the pipelines' `geoserver.py`, and the realm roles in `keycloak/healthgps-realm.json`.
  Change them together.
- **Only `/api/auth/session/check-admin` reads the session cookie** (`SessionAdmin` in
  `auth.py`). Every other route takes the `Authorization` header alone; a route that
  accepted the cookie could be called by another website through a signed-in browser.

### UI

- Never build popup or other HTML from data with string concatenation; use DOM nodes or
  React.
- MapLibre is imported by name (`import { Map } from "maplibre-gl"`), and its worker URL
  is set in `ui/src/main.tsx`; leave that in place.

### Secrets

No secrets in git. The defaults in `compose.yml` and `.env.example` are for local use only.

## How to

**Change the `managed_layers` or `managed_layer_sources` table.** Edit its file in
`tables/`, run `make revision m="..."`, read the generated migration in
`models/alembic/versions/`, then `make migrate` and `make check-migrations`. If the API
returns the column, add it to `schemas.py` and `ui/src/api.ts`.

**Add a table.** Add a file for it in `tables/`, import it in `tables/__init__.py`, then
make the migration as above.

**Add a TIGER layer** (tracts, block groups). Add a file for its table in
`tables/tiger/`, naming its columns after the files' fields in lowercase, and import it in
`tables/tiger/__init__.py` and `tables/__init__.py`. Make the migration as above. Add the
layer to `LAYERS` in `pipelines/src/healthgps/pipelines/tiger.py`, with a `*` in the file
name when it comes one file per state (`TRACT/tl_{year}_*_tract.zip`). Add an async task
for it in `tasks.py` (with its own lock), to `TRIGGERABLE` and `NEED_A_YEAR`, and to
`make tiger`.

**Add a route.** Add it to the file for its group in `api/src/healthgps/api/routes/`
(`layers.py`, `features.py`, `admin.py`). For a new group, add a file with its own
`router` and include it in `routes/__init__.py`.

**Add a worker task.** Add a function to `pipelines/src/healthgps/pipelines/tasks.py`,
add it to `TRIGGERABLE` if it should run from the command line, then
`docker compose restart pipelines`.

**Change Python dependencies.** Edit the relevant `pyproject.toml`, run `make lock`, then
`make up`.

**Bump the version.** Change `VERSION` in `ui/src/version.ts`. The header and the About
page both show it.

**Add a UI package.** `docker compose run --rm ui npm install <package>`, so the
container's own `node_modules` gets it. This also updates `ui/package.json` and the lockfile.

## Checking a change

- **Backend:** `make init`, then `make ps` (all seven services running), then call the
  endpoint through the proxy, e.g. `curl -k https://localhost/api/layers` (`-k` because
  the certificate is self-signed).
- **Migrations:** `make check-migrations` reports no drift.
- **Worker tasks:** the make targets print `succeeded` or `failed`; details are in
  `make logs s=pipelines`, and on the layer's or source's `status` (`make layers`,
  `make sources`).
- **Map layers:** request an image and look at it, e.g.
  `curl -k -o t.png "https://localhost/geoserver/wms?service=WMS&version=1.1.1&request=GetMap&layers=healthgps:<name>&styles=&format=image/png&srs=EPSG:4326&bbox=-125,24,-66,50&width=900&height=400"`
- **Access:** check a private layer both signed out and signed in, at the API and at
  GeoServer.
- **UI:** the typecheck passes, and the page works in a browser. Type checks alone have
  missed runtime failures here before (the MapLibre worker).
- **Lint:** Ruff, with the settings in `pyproject.toml`.

There are no automated tests yet.

## Documentation

Keep these in step with the code in the same change:

- [README.md](README.md): what it is, how to run it and use it.
- [ARCHITECTURE.md](ARCHITECTURE.md): how it fits together, and why.
- This file: how to work on it.
- [CLAUDE.md](CLAUDE.md): instructions for Claude Code only. It points here and does not
  repeat these rules.
