from pathlib import Path

from pydantic_settings import BaseSettings


class PipelinesSettings(BaseSettings):
    """Configuration from environment variables, which compose.yml sets (e.g. GEOSERVER_URL)."""

    # Where the layers' CSV files are, and where Alembic is run from.
    data_dir: Path = Path("/data")
    models_dir: str = "/app/models"
    # How many jobs one worker runs at once. Sync tasks run in threads, async ones on the
    # event loop; either way, up to this many at a time.
    worker_concurrency: int = 4
    # Where downloaded files (the TIGER/Line zips) are kept, so they are fetched only once.
    downloads_dir: Path = Path("/data/downloads")

    # The Census Bureau's TIGER/Line files: TIGER<year>/ under this address.
    tiger_url: str = "https://www2.census.gov/geo/tiger"

    # GeoServer's REST API, and the workspace the layers are published in.
    geoserver_url: str = "http://geoserver:8080/geoserver"
    geoserver_admin_user: str = "admin"
    geoserver_admin_password: str = "geoserver"
    geoserver_workspace: str = "healthgps"

    # The database as GeoServer reaches it, for the connection `publish_layer` gives it.
    postgres_host: str = "db"
    postgres_port: str = "5432"
    postgres_db: str = "healthgps"
    postgres_user: str = "healthgps"
    postgres_password: str = "healthgps"

    # Sign-in: the same provider settings the API uses. GeoServer checks the same tokens.
    # Its settings form also requires the client ID and the two URLs, although it never
    # signs anyone in itself.
    oidc_jwks_url: str = "http://keycloak:8080/auth/realms/healthgps/protocol/openid-connect/certs"
    oidc_audience: str = "healthgps-api"
    oidc_roles_claim: str = "roles"
    oidc_client_id: str = "healthgps-ui"
    oidc_authorization_url: str = (
        "https://localhost/auth/realms/healthgps/protocol/openid-connect/auth"
    )
    oidc_token_url: str = "http://keycloak:8080/auth/realms/healthgps/protocol/openid-connect/token"


pipelines_settings = PipelinesSettings()
