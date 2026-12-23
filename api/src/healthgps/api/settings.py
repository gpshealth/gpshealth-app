"""The API's configuration. Import `api_settings` and read values from it."""

from pathlib import Path

from pydantic_settings import BaseSettings


class ApiSettings(BaseSettings):
    """Configuration from environment variables, which compose.yml sets (e.g. OIDC_ISSUER)."""

    # The OpenID Connect provider that issues the JWTs we accept. The issuer URL is
    # in the `iss` claim of the token, and is used to fetch the provider's public signing keys.
    oidc_issuer: str = "https://localhost/auth/realms/healthgps"
    oidc_jwks_url: str = "http://keycloak:8080/auth/realms/healthgps/protocol/openid-connect/certs"
    oidc_audience: str = "healthgps-api"
    oidc_roles_claim: str = "roles"
    # The signing algorithms we accept on a token.
    oidc_algorithms: list[str] = ["RS256"]

    # The GeoServer workspace that contains the layers we serve over WMS. This is used to
    # construct the `wms_layer` property of each layer, e.g. "healthgps:efos".
    geoserver_workspace: str = "healthgps"

    # The address search provider, in Nominatim's search format. The public server allows
    # about one request a second and asks clients to say who they are in the User-Agent.
    geocoder_url: str = "https://nominatim.openstreetmap.org/search"
    geocoder_user_agent: str = "healthgps-app"

    # Where the layers' CSV files are. Uploaded files go in its `uploads` folder, the only
    # part the API may write to. The worker reads them from the same place.
    data_dir: Path = Path("/data")
    max_upload_mb: int = 500


api_settings = ApiSettings()
