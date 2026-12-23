# HealthGPS

A platform for exploring the social determinants of health by location.

This repository holds the working baseline: a map UI, an API, a PostGIS database,
GeoServer, a sign-in server and a background worker, all run locally with Docker Compose.
An admin adds map layers and fills them from CSV files; anyone can view the public ones, and signed-in
researchers can also view the private ones.

- [ARCHITECTURE.md](ARCHITECTURE.md): how the application is designed.
- [CONTRIBUTING.md](CONTRIBUTING.md): rules for contributing developers.

## Quick start

Requires Docker Desktop (or another Docker engine with Compose v2) and `make`.

```sh
make init
```

This makes a self-signed HTTPS certificate for `localhost` in `proxy/certs/` if there is
none, builds and starts the services, then waits for the worker's startup task to finish. A new database has no layers, so the map is empty until you add one. It is safe to re-run.

`make help` lists every command.

After services are running, open:

| What | URL |
|---|---|
| Map UI | https://localhost |
| API docs | https://localhost/api/docs |
| GeoServer admin | https://localhost/geoserver/web (admin / geoserver) |
| Keycloak admin | https://localhost/auth/admin (admin / admin) |
| App sign-in | admin / admin, or researcher / researcher |
| WMS for QGIS / ArcGIS | https://localhost/geoserver/healthgps/wms |
| Postgres | localhost:5432 (healthgps / healthgps) |

Everything but Postgres is behind one address, served over HTTPS by the `proxy` service
(nginx) on port 443: the map at `/`, the API at `/api`, GeoServer at `/geoserver` and
Keycloak at `/auth`. Port 80 only redirects to it.

`make up` builds the map UI into `ui/dist` and the proxy serves those files. To work on
the UI with live reload, run `make dev` instead: the proxy then sends the map to the Vite
dev server. The dev server is not meant to face the internet, so on a server that others
can reach, go back to `make up` when done.

The certificate is self-signed, so the browser warns about it once. To stop the warning,
import `proxy/certs/server.crt` as a trusted authority (in Firefox: Settings, Privacy &
Security, Certificates, View Certificates, Authorities, Import).

No `.env` file is needed; copy [.env.example](.env.example) to `.env` to change ports or
passwords.

The two admin consoles are only for the app's admins: sign in to the map as an admin
first (opening a console signed out goes to the Account page, and back once signed in).
Keep the map open in another tab while using a console; it is what keeps the sign-in
current. The consoles then ask for their own logins, shown above.

### On a server

Set `PUBLIC_URL` in `.env` to the address a browser uses to reach the server, for example
`https://192.168.50.76`, then run `make up`. Every other address the app gives out comes
from it. If port 443 is taken, set `PROXY_HTTPS_PORT` and put the same port in
`PUBLIC_URL` (`https://192.168.50.76:9443`); `PROXY_PORT` does the same for the redirect
on port 80. Those two ports are the only ones that need to be reachable from other
computers.

The certificate must name that address. `make cert` only makes one for `localhost`, so
replace it with one for the server (delete the old one first, or it is kept):

```sh
openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
  -keyout proxy/certs/server.key -out proxy/certs/server.crt -subj "/CN=healthgps" \
  -addext "subjectAltName=IP:192.168.50.76,DNS:localhost"
```

Use `DNS:<name>` in place of `IP:<address>` for a domain name. `proxy/certs/` is kept
out of git. Sign-in needs HTTPS: browsers only allow the sign-in's cryptography on
`https://` pages or on `localhost`.

## Address search

The map has a search box at its top. Type an address or place and press Enter: the map moves
to it and drops a marker. If there are several matches, pick one from the list. Escape or the
x clears it. It is open to everyone, signed in or not.

The search is answered by [Nominatim](https://nominatim.org) (OpenStreetMap's public server)
through the API's `GET /api/geocode?q=...`, so the browser never contacts it, and what was
searched for is not logged or stored. The public server allows about one request a second
and has no autocomplete, so the API spaces requests out and the box searches on Enter. To use
another server with the same format, change `geocoder_url` (and `geocoder_user_agent`) in
`api/src/healthgps/api/settings.py`, or set `GEOCODER_URL` in the `api` service's environment
in `compose.yml`.

## Layers

A layer is one dataset on the map: points, lines or polygons, each with a few text
columns and an optional numeric score (its metric). Its data comes from one or more
sources, each a CSV file. A layer can exist with no sources yet, and more can be added at
any time.

### Add a layer and its data

Sign in as an admin and open Layers in the menu.

1. **Add a layer.** Give it a title and name, say whether it holds points, lines or
   polygons, list the columns to keep about each feature (for example
   `name, address, zip_code`), and choose how it is drawn. It appears as `pending` and
   turns `ready` once the worker has published it. It is on the map at once, empty.
2. **Add a source.** On the layer, choose "Add a source" and a CSV file. Say which of the
   file's columns hold the coordinates (or, for lines and polygons, the shape as WKT text
   in longitude and latitude), which holds the metric, and which fills each of the layer's
   columns. The worker loads it; its status turns `ready`, or `failed: ...` with the reason.
3. **Add more sources** the same way. Each file has its own column choices, so files with
   different headings can feed one layer. Sources load one at a time.

A layer's name, columns and geometry type are fixed once it is added. To change them,
delete the layer and add it again.

### Example: `data/example.csv`

`data/example.csv` is a sample upload: 2,268 metabolic and bariatric surgeons, one per
row, with 19 columns. `data/` is not kept in git, so ask for the file if you do not have
it.

1. **Add a layer** with these settings:

   | Setting | Value |
   |---|---|
   | Title | Surgeons |
   | Name | `surgeons` |
   | Geometry type | Points |
   | Columns | `name, status, address, phone, surgeries` |
   | Title of a feature | `name` |
   | Description of a feature | `address` |

   The columns are the ones to keep; the file's other 14 are left out. Paste the list
   into the Columns box and it becomes five tags.

2. **Add a source** to the layer, choosing `data/example.csv`. The form fills in every
   choice from the file's headings; check they read:

   | Setting | Value |
   |---|---|
   | Longitude column | `lng` |
   | Latitude column | `lat` |
   | Metric column | none |
   | Each layer column | the file column of the same name |

The source turns `ready` with 1,596 rows: the 672 surgeons with no coordinates in the file
are skipped. The map shows the rest, across the United States.

The same steps are available without the page: `POST /api/admin/managed-layers` and
`POST /api/admin/managed-layers/<name>/sources` (see `NewLayer` and `NewSource` in the
[API docs](https://localhost/api/docs)), or rows inserted into `managed_layers` and
`managed_layer_sources` followed by `make add-layer` and `make load-source`.

### Change or delete

On the Layers page, click a layer's title to open it and change its title, description,
access (public or private), color, shape or size. The trashcan deletes a layer, or one
source and the rows that came from it. From the command line:

```sh
make layers                        # the layers
make sources                       # their sources, with ids

make psql
# update managed_layers set color = '#2ca02c', is_public = false where name = 'surgeons';
make publish layer=surgeons        # a change to title, style or access needs a re-publish

make load-source source=3          # reload one source's CSV
make load layer=surgeons           # reload all of a layer's sources
make delete-source source=3        # remove one source and its rows
make delete-layer layer=surgeons   # remove the layer, its table and its sources
```

Deleting removes uploaded files with it. A CSV you placed in `data/` yourself is kept.

## Census boundaries (TIGER)

The app can load the Census Bureau's TIGER/Line state and county boundaries into the
`tiger_states` and `tiger_counties` tables, for use as reference data:

```sh
make tiger year=2026
```

It downloads the national files (about 90 MB) into `data/downloads/tiger/2026/` and loads
them. Running it again does nothing for a year already loaded. These tables are not map
layers. See [ARCHITECTURE.md](ARCHITECTURE.md#background-tables).

## Sign-in

The map and its public layers need no account. To sign in, click the account icon in the
header and choose "Log in"; once signed in, the icon opens the Account page, which shows
your username and role and has the "Log out" button. Signing in adds the private layers and a
download button beside each layer in the map's layer list, which saves all of the layer's
rows as a CSV file. Admins also get the Layers page.

| Role | Can do |
|---|---|
| `researcher` | See and download private layers. Every account has this role. |
| `admin` | Everything a researcher can, plus managing layers. |

There are two accounts to start with, one per role. Their usernames and passwords come
from `.env` (`ADMIN_USERNAME`, `ADMIN_PASSWORD`, `RESEARCHER_USERNAME`,
`RESEARCHER_PASSWORD`); the defaults are admin / admin and researcher / researcher. To
change them, edit `.env` and run `make up`.

Keycloak only lets one address sign in: `PUBLIC_URL` in `.env`, which is
`https://localhost` unless you change it. Opened at any other address, the site
shows the public layers but logging in fails.

Accounts added later in the Keycloak console (https://localhost/auth/admin, a separate login:
`KEYCLOAK_ADMIN_USER` / `KEYCLOAK_ADMIN_PASSWORD`) are researchers. Use an account's first
and last name to say who it was made for; the Account page shows them as its Name. To
make one an admin:
Users, the user, Role mapping, assign `admin`. Changes made in the console are lost when
the Keycloak container is recreated; lasting ones belong in
[keycloak/healthgps-realm.json](keycloak/healthgps-realm.json).

### Desktop GIS tools (the QGIS setup below is untested)

GeoServer accepts the same sign-in from desktop tools, so a researcher can load private
layers there with the same account. In QGIS, add an authentication configuration of type
OAuth2 with:

| Setting | Value |
|---|---|
| Grant flow | Authorization Code with PKCE |
| Request URL | `https://localhost/auth/realms/healthgps/protocol/openid-connect/auth` |
| Token URL | `https://localhost/auth/realms/healthgps/protocol/openid-connect/token` |
| Client ID | `healthgps-desktop` |
| Scope | `openid` |
| Redirect | `http://127.0.0.1:7070/` (the QGIS default) |

Then use that configuration on a WMS or WFS connection to
`https://localhost/geoserver/healthgps/wms`. QGIS opens the sign-in page in a browser
the first time. On a server, put `PUBLIC_URL` in place of `https://localhost` in these
addresses.

A tool that can only send a username and password with each request, as ArcGIS Pro does
for WMS, cannot use these accounts: GeoServer checks tokens, not passwords. Public layers
work in any tool.

## Start over

`make reset` deletes the database and GeoServer volumes; `make init` rebuilds them. Files
in `data/`, including uploads and downloads, are kept. The TIGER tables are emptied with
the database; `make tiger year=<year>` reloads them from the files already downloaded.

## TODOs
- [ ] Enable time-series analytics
- [ ] Integrate O365 integration for login
- [ ] Enable account management for admins
