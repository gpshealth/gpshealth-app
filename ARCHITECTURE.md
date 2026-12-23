# Architecture

How HealthGPS is put together, and why. For commands and rules see
[CONTRIBUTING.md](CONTRIBUTING.md); for running and using it see [README.md](README.md).

## The parts

```
                         browser
                            |
                          proxy
            /api      /geoserver    /auth         /
              |            |           |          |
             api       geoserver    keycloak    ui (built files, or Vite dev server)
              |            |      (signs tokens; api and
              '--- db -----'       geoserver check them)
                    |
                pipelines
              (worker; also
           configures geoserver)
```

| Service | What it does |
|---|---|
| `proxy` | nginx: the one address the browser uses (`PUBLIC_URL`), over HTTPS with the certificate in `proxy/certs/`; plain HTTP only redirects there. Sends `/api`, `/geoserver` and `/auth` to those services and everything else to the UI, without rewriting the paths. The other services publish no ports of their own, except the database. |
| `ui` | React and MapLibre. Its container does one of two things, by `UI_MODE`. `prod` (`make up`): builds the UI into `ui/dist` and exits; the proxy serves those files directly. `dev` (`make dev`): runs the Vite dev server, with live reload, which the proxy forwards to. The dev server also proxies `/api` and `/geoserver`, for when it is reached without the proxy. |
| `api` | FastAPI, everything under `/api`. Lists layers, finds features at a location, and takes an admin's requests to add or delete layers and their sources. |
| `pipelines` | Background worker. Creates and fills data tables, and configures GeoServer. |
| `db` | Postgres with PostGIS. Holds the layers, their data, and the worker's job queue. |
| `geoserver` | Serves data tables as map images (WMS) and features (WFS), to the UI and to desktop GIS tools. |
| `keycloak` | Sign-in server, under `/auth`. Holds the accounts and issues the tokens the API and GeoServer check. |

`api` and `pipelines` run from one Docker image and share one Python package, `models`.
The three are installed side by side under one name, so they import as `healthgps.api`,
`healthgps.models` and `healthgps.pipelines`.

## Repository layout

```
compose.yml         the services
Makefile            everyday commands
pyproject.toml      uv workspace (models, api, pipelines) and lint settings
docker/             the shared Python image
db/                 Postgres + PostGIS image
geoserver/          GeoServer image, with the extension that checks sign-in tokens
keycloak/           sign-in settings (realm, clients, roles, the two accounts) and theme
proxy/              nginx.conf: which path goes to which service; prod.conf and dev.conf:
                      how the map UI is served, by UI_MODE; certs/ (not in git)
models/             shared Python package
  alembic/            migrations
  src/healthgps/models/
    tables/           one file per table, holding only its declaration
                      (managed_layer.py, managed_layer_source.py), and base.py
                      (naming convention); tiger/ holds the TIGER background tables
    utils/            layer.py builds a layer's data table from its row and checks
                      names and sources; db.py makes database connections
api/                FastAPI application
  src/healthgps/api/
    routes/           one file per group of routes: layers.py, features.py, geocode.py, admin.py
    main.py, schemas.py, auth.py, tasks.py (queues worker tasks)
pipelines/          the worker
  src/healthgps/pipelines/  tasks.py, load.py (CSV loader), geoserver.py (publisher),
                            tiger.py (TIGER/Line downloader and loader)
ui/                 React application
data/               CSV files; data/uploads/ holds the ones uploaded through the API,
                      data/downloads/ the files the worker downloads (not in git)
```

## Layers

A layer is one dataset on the map. Three things share its name (for example `efos`): a row
in the `managed_layers` table, a data table, and a GeoServer layer. Its data comes from any
number of sources, each a CSV file with a row in `managed_layer_sources`.

### The `managed_layers` table

One row per layer. It says what the layer is, not where its data comes from.

- **Settings:** title, description, public or private, the geometry type, the list of
  text `columns` its data table has, which of them label a feature, and the style.
- **Status,** written by the worker: `status` (`pending`, `ready`, `deleting`, or
  `failed: ...` with the reason), the total row count, and when it was last published.

The geometry type and the columns are fixed when the layer is added, so the data table
never changes shape.

### The `managed_layer_sources` table

One row per CSV file loaded into a layer. A layer has none, one or many.

- **Settings:** the file, which of its columns hold the shape (longitude and latitude, or
  one column of WKT) and the metric, and a `mapping` from the layer's columns to the
  file's columns. Each source has its own mapping, so files with different headings can
  feed the same layer. A layer column a source does not map stays empty for its rows.
- **Status,** written by the worker: `status`, row count, and when it was loaded.

### Data tables

Each layer's data table is built from its row by `generate_layer_table()`
([models/src/healthgps/models/utils/layer.py](models/src/healthgps/models/utils/layer.py)):

| Column | Type | From |
|---|---|---|
| `id` | bigint identity | generated |
| `source_id` | bigint, indexed | the `managed_layer_sources` row the data row came from |
| one per entry in the layer's `columns` | text | the CSV column the source maps to it |
| `metric` | double precision | the source's metric column, if it has one |
| `geom` | point, multi-line or multi-polygon, EPSG:4326, GiST-indexed | longitude and latitude, or a WKT column |

Lines and polygons are stored in their multi form so one file can mix single and multi
shapes.

Data tables have no model class and no migration. Alembic manages the fixed tables
(`managed_layers`, `managed_layer_sources`) and does not see data tables. This is what
lets a layer be added while the app is running, without a code change.

Because a layer's name and column names become SQL identifiers, `check_layer_names()`
restricts them to lowercase letters, digits and underscores, and refuses the names of the
app's own tables. `check_source_columns()` checks that a source maps only to its layer's
columns and says where its shapes are.

### The life of a layer

1. **Add the layer.** An admin sends its settings to `POST /api/admin/managed-layers`. The
   API checks them, inserts the row as `pending`, and queues the worker's `add_layer` task.
2. **Publish.** The worker creates the empty data table and tells GeoServer which table to
   serve, its title, its style (from the geometry type, shape, color and size), and who
   may read it. The layer is now on the map with nothing in it.
3. **Add a source.** An admin sends a CSV and its column choices to
   `POST /api/admin/managed-layers/<name>/sources`. The API checks them against the layer,
   saves the file to `data/uploads/<layer>_<source id>.csv`, inserts the source's row as
   `pending`, and queues `load_source`.
4. **Load.** The worker replaces that source's rows in the data table (those with its
   `source_id`) with the CSV's rows, in one transaction. Rows with no usable shape are
   skipped; a malformed shape fails the load. Other sources' rows are untouched. This
   repeats for each source, one at a time.
5. **Display.** The UI asks the API for the published layers and draws each as map tiles
   from GeoServer. A click asks the API for the features at that location. For a
   signed-in user each layer has a download button, which fetches the layer's rows as CSV
   from GeoServer (WFS).
6. **Change.** `PATCH /api/admin/managed-layers/<name>` changes a layer's title,
   description, access or style, and queues `publish_layer` to pass the change on to
   GeoServer.
7. **Delete.** Deleting a source removes its rows, its uploaded file and its row. Deleting
   a layer hides it at once, then removes the GeoServer layer, the data table, every
   source and its file, and the row.

GeoServer reads data live, so loading or removing a source needs no re-publish. A change
to a layer's title, style or access does.

## Background tables

Background tables hold reference data that the app loads itself, rather than an admin
uploading it. They are ordinary tables, with a model class and a migration, and they are
not map layers: they have no row in `managed_layers` and nothing publishes them to
GeoServer. A managed layer's name may not be one of theirs (`check_layer_names()` refuses
the names of every table in `Base.metadata`).

The first are the Census Bureau's TIGER/Line boundaries, one table per TIGER layer:

| Table | Key | Columns | File |
|---|---|---|---|
| `tiger_states` | `year`, `geoid` | `statefp`, `stusps`, `name`, `region`, `division`, `aland`, `awater`, `geom` | `tl_<year>_us_state.zip` |
| `tiger_counties` | `year`, `geoid` | `statefp`, `countyfp`, `name`, `namelsad`, `aland`, `awater`, `geom` | `tl_<year>_us_county.zip` |

Apart from `year` and `geom`, a table's columns are the file's fields in lowercase, so the
loader needs no mapping. `geom` is a multi-polygon in EPSG:4326; the files are in NAD83
(EPSG:4269) and the loader converts them.

`LAYERS` in `pipelines/src/healthgps/pipelines/tiger.py` gives each layer its table and
its file under `TIGER<year>/`. A `*` in the file name means every matching file in that
folder, which is how tracts and block groups will be loaded (one file per state).

Each layer has its own worker task, `load_tiger_states` and `load_tiger_counties`, taking a
year. A task:

1. Does nothing if its table already has rows for that year. Several years can sit side by
   side; reloading one means deleting its rows first.
2. Downloads all the layer's file(s) from `www2.census.gov` into
   `data/downloads/tiger/<year>/`, skipping any already there, `DOWNLOAD_CONCURRENCY` (4)
   at a time. For a `*`, it reads the folder's listing to find the files. Nothing is
   loaded until every file is there, so a failed download leaves the database untouched.
3. Loads the files `UPLOAD_CONCURRENCY` (4) at a time, each on its own connection: it
   reads the shapefile straight from its zip (with `pyshp`), copies the rows into that
   connection's temporary table, and has PostGIS build the shapes into a staging table,
   `_load_<table>` (unlogged, no indexes).
4. Moves the staged rows into the real table in one transaction and drops the staging
   table. If any file fails, the others are cancelled and the staging table is dropped, so
   a year is loaded whole or not at all.

The tasks are async: downloads (`httpx`) and database calls (`psycopg`) are awaited, and
reading a shapefile, which has no async API, runs in a thread. Within one task, a `*`
layer's files download several at a time. `make tiger` queues both tasks together, and the
worker runs them side by side. Each task holds a lock named after its layer, so two jobs
for the same layer never run together.

## Address search

`GET /api/geocode?q=` turns text into places. The API asks Nominatim (`geocoder_url` in
`settings.py`) and returns up to five matches with a label, coordinates and a bounding box.
The browser asks only the API, never Nominatim, so the provider can change in one place and
the user's browser does not reveal their searches to it. The public server asks for at most
one request a second, so the route runs one search at a time and waits between them. The
search text is not logged or stored.

## The worker

`pipelines` is a [Procrastinate](https://procrastinate.readthedocs.io) worker. Its job
queue is a set of tables in Postgres, so there is no separate message broker.

- **How it knows to run.** Queuing a task adds a row to the queue. Postgres notifies the
  worker, which also checks the queue every few seconds. The API queues tasks by name
  (`api/src/healthgps/api/tasks.py`) and does not import the worker's code; `make load`
  and the other make targets queue them from the command line.
- **Tasks** (`pipelines/src/healthgps/pipelines/tasks.py`): `add_layer` creates a new
  layer's table and publishes it; `load_source` loads one source; `delete_source` and
  `delete_layer` remove one. `publish_layer` and `load_csv` redo a step for one layer or
  all. `load_tiger_states` and `load_tiger_counties` load a year of
  [background tables](#background-tables).
- **Concurrency.** One worker runs up to `WORKER_CONCURRENCY` jobs at once (default 4).
  A sync task runs in a thread; an async task runs on the worker's event loop, so it must
  not make blocking calls. More workers add more.
- **`startup`** runs every time the worker starts: apply migrations, publish every
  layer, load every source that has never been loaded. It is safe to repeat, and it is the
  safety net for a job lost to a crash. A layer or source that fails does not hold up the
  others.
- **Failures** are written to the `status` of the layer or source concerned, where the
  Layers page shows them. The TIGER tasks have no layer or source: their failures are in
  the job's status and the worker's log.

## Sign-in and access

Sign-in is standard OpenID Connect. Keycloak is the local provider.

A token names the address it was issued at (its issuer), and the API and GeoServer only
accept that one. The browser reaches Keycloak at `PUBLIC_URL/auth` through the proxy, which
tells Keycloak the address the browser used, so `PUBLIC_URL` is also what makes the issuer.
The API and GeoServer fetch Keycloak's keys over Docker's own network, at
`http://keycloak:8080/auth`.

1. The UI opens Keycloak's sign-in page. Keycloak checks the password and hands the UI a
   signed token.
2. The UI sends the token with API calls that need it, and with map tile requests for
   private layers.
3. The API and GeoServer each verify the token's signature against Keycloak's public keys
   and read the user's roles from its `roles` claim. Neither sees a password.

There are two roles. Everyone who signs in is a `researcher`; an `admin` can also manage
layers.

A layer is public or private (`layers.is_public`). Two places enforce it, from the same
token:

- **The API** leaves private layers out of `/api/layers` and `/api/features` for a caller
  with no valid token. Admin routes answer 403 to anyone who is not an admin.
- **GeoServer** gets a rule for each private layer, written when the layer is published,
  that only the two roles may read it. This covers map tiles, legends and downloads. To
  anyone else GeoServer answers as if the layer did not exist.

### The session cookie

GeoServer's and Keycloak's admin consoles are pages the browser opens itself, so their
requests carry no `Authorization` header. For them the API keeps a copy of the token in a
cookie:

| Route | What it does |
|---|---|
| `POST /api/auth/session` | Checks the caller's `Authorization` token and sets the `healthgps_session` cookie to it, expiring with the token. Called again with each renewed token. |
| `DELETE /api/auth/session` | Removes the cookie, on sign-out. |
| `GET /api/auth/session/check-admin` | 200 if the cookie's token is valid and belongs to an admin, 401 if there is no cookie or it has expired, 403 otherwise. For the proxy to ask before the admin consoles. |

The cookie is `HttpOnly` (page scripts cannot read it), `Secure` (sent only over HTTPS, so a
browser on plain `http://` drops it) and `SameSite=Strict` (never sent with a request
another site starts). Only `check-admin` reads it; every other route takes the header
alone, so another website cannot act through a signed-in admin's browser.

The UI posts its token on sign-in and on each renewal (`SessionCookie` in `ui/src/auth.tsx`)
and deletes the cookie on sign-out. The proxy asks `check-admin` (nginx's `auth_request`)
before these paths, which are for admins only:

- `/geoserver/web`, `/geoserver/rest` and `/geoserver/j_spring_security_check`: GeoServer's
  console, its REST API and its login form. The worker reaches GeoServer inside Docker, not
  through the proxy, so it is not affected.
- `/auth/admin` and `/auth/realms/master`: Keycloak's console and the realm it signs in
  through. The app's own `healthgps` realm stays open, since everyone signs in there.

A request with no valid cookie is sent to `/account?next=<path>`, which signs in, sets the
cookie and goes back. A signed-in researcher gets 403. Behind the check, the consoles still
ask for their own logins.

The cookie lasts only as long as the token it holds (Keycloak's default is 5 minutes), and
only the app renews it. So an admin keeps the app open in another tab while using a
console; otherwise the console's requests start being sent to sign in once the token expires.

## Decisions

- **A layer and its sources are separate.** A layer can exist before it has data, grow
  file by file, and lose one bad file without losing the rest. Each source keeps its own
  mapping, so the files need not share headings.
- **Layers are rows, not files or code.** An admin must be able to add one on a deployed
  server, where the source tree cannot be changed. So a layer's whole definition is in the
  database, and its table is created at run time.
- **Data tables are outside Alembic.** The cost is that Alembic cannot check them. The
  rule that contains this: `generate_layer_table()` is the only place that says what a
  data table looks like.
- **The job queue is in Postgres.** One less service, and queuing a job can sit next to
  the database change that calls for it.
- **GeoServer is configured only by the worker.** Its settings can be rebuilt from the
  `managed_layers` table at any time, and nothing depends on clicks in its admin console.
- **Sign-in is provider-neutral.** The UI and API speak OpenID Connect and hold no
  Keycloak-specific code, so another way of signing in (Microsoft, for example) is a
  Keycloak setting.
- **Access is enforced where data leaves,** in the API and in GeoServer. The UI hiding
  something is not access control.
- **One address for the browser.** The proxy puts every service behind `PUBLIC_URL`, so a
  server needs one open port, and the addresses that the app gives out (sign-in, WMS)
  all come from one setting. Each service keeps its own path prefix, so the proxy rewrites
  nothing.
- **`compose.yml` holds only long-running services.** One-time setup is in the `startup`
  task, which runs on every worker start.
- **It is boilerplate.** Things are named after what they are, and nothing is added for a
  need that does not exist yet.
