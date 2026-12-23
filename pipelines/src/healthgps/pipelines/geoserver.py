"""Publish a layer's table through GeoServer, using GeoServer's REST API.

Publishing a layer means telling GeoServer three things: which table to read, what to call
it, and how to draw it. GeoServer then serves it as WMS (map images) and WFS (features).
Everything here is safe to re-run.

It also sets who may read each layer. GeoServer accepts the same sign-in tokens as the API
and takes the user's roles from them; a private layer gets a rule naming those roles.
"""

import base64
import json
import logging
import time
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

from healthgps.models import ManagedLayer
from healthgps.pipelines.settings import pipelines_settings

logger = logging.getLogger(__name__)

BASE_URL = pipelines_settings.geoserver_url.rstrip("/")
WORKSPACE = pipelines_settings.geoserver_workspace
DATASTORE = "postgis"
SIGN_IN_FILTER = "oidc"
# The roles in a token (see Role in the API's schemas.py) and their GeoServer names.
ROLE_NAMES = {"researcher": "ROLE_RESEARCHER", "admin": "ROLE_ADMIN"}

# GeoServer's settings for checking sign-in tokens. It only checks tokens sent with a
# request (resource server mode); it never sends anyone to a sign-in page. The client ID
# and the two URLs are required by GeoServer's form but unused in this mode.
SIGN_IN_FILTER_TEMPLATE = """
<org.geoserver.security.oauth2.config.GeoServerOAuth2LoginFilterConfig>
  <name>{name}</name>
  <className>org.geoserver.security.oauth2.login.GeoServerOAuth2LoginAuthenticationFilter</className>
  <roleSource class="org.geoserver.security.oauth2.config.OpenIdRoleSource">AccessToken</roleSource>
  <oidcEnabled>true</oidcEnabled>
  <enableResourceServerMode>true</enableResourceServerMode>
  <enableRedirectAuthenticationEntryPoint>false</enableRedirectAuthenticationEntryPoint>
  <oidcJwkSetUri>{jwks_url}</oidcJwkSetUri>
  <validateTokenAudience>true</validateTokenAudience>
  <validateTokenAudienceClaimName>aud</validateTokenAudienceClaimName>
  <validateTokenAudienceClaimValue>{audience}</validateTokenAudienceClaimValue>
  <!-- The user's ID, not their username: GeoServer gives no roles to a token whose
       user name matches its own built-in "admin" account. -->
  <oidcUserNameAttribute>sub</oidcUserNameAttribute>
  <allowAdminLogin>false</allowAdminLogin>
  <tokenRolesClaim>{roles_claim}</tokenRolesClaim>
  <roleConverterString>{role_names}</roleConverterString>
  <onlyExternalListedRoles>true</onlyExternalListedRoles>
  <oidcClientId>{client_id}</oidcClientId>
  <oidcScopes>openid</oidcScopes>
  <oidcUsePKCE>true</oidcUsePKCE>
  <oidcAuthorizationUri>{authorization_url}</oidcAuthorizationUri>
  <oidcTokenUri>{token_url}</oidcTokenUri>
  <oidcForceAuthorizationUriHttps>false</oidcForceAuthorizationUriHttps>
  <oidcForceTokenUriHttps>false</oidcForceTokenUriHttps>
</org.geoserver.security.oauth2.config.GeoServerOAuth2LoginFilterConfig>
"""

# The checks GeoServer runs on map and data requests, in order: its own admin login,
# then a sign-in token, then no sign-in at all.
DEFAULT_CHAIN = """
<filters name="default" class="org.geoserver.security.ServiceLoginFilterChain" path="/**"
    disabled="false" allowSessionCreation="false" ssl="false" matchHTTPMethod="false"
    interceptorName="interceptor" exceptionTranslationName="exception">
  <filter>basic</filter>
  <filter>{name}</filter>
  <filter>anonymous</filter>
</filters>
"""

# Declared up front so GeoServer doesn't compute bounds from a table that may still be empty.
WORLD = {"minx": -180, "maxx": 180, "miny": -90, "maxy": 90, "crs": "EPSG:4326"}

SLD_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld">
  <NamedLayer>
    <Name>{name}</Name>
    <UserStyle>
      <Title>{title}</Title>
      <FeatureTypeStyle>
        <Rule>
          <Title>{title}</Title>
          {symbolizer}
        </Rule>
      </FeatureTypeStyle>
    </UserStyle>
  </NamedLayer>
</StyledLayerDescriptor>
"""

# How each geometry type is drawn, from the layer's shape, color and size.
SYMBOLIZERS = {
    "point": """<PointSymbolizer>
            <Graphic>
              <Mark>
                <WellKnownName>{shape}</WellKnownName>
                <Fill>
                  <CssParameter name="fill">{color}</CssParameter>
                  <CssParameter name="fill-opacity">0.8</CssParameter>
                </Fill>
                <Stroke>
                  <CssParameter name="stroke">#ffffff</CssParameter>
                  <CssParameter name="stroke-width">0.75</CssParameter>
                </Stroke>
              </Mark>
              <Size>{size}</Size>
            </Graphic>
          </PointSymbolizer>""",
    "line": """<LineSymbolizer>
            <Stroke>
              <CssParameter name="stroke">{color}</CssParameter>
              <CssParameter name="stroke-width">{size}</CssParameter>
            </Stroke>
          </LineSymbolizer>""",
    "polygon": """<PolygonSymbolizer>
            <Fill>
              <CssParameter name="fill">{color}</CssParameter>
              <CssParameter name="fill-opacity">0.4</CssParameter>
            </Fill>
            <Stroke>
              <CssParameter name="stroke">{color}</CssParameter>
              <CssParameter name="stroke-width">1</CssParameter>
            </Stroke>
          </PolygonSymbolizer>""",
}


def _call(
    method: str,
    path: str,
    body: bytes | dict | None = None,
    content_type: str = "application/json",
    allow: tuple[int, ...] = (),
) -> int:
    """Send a request to the REST API and return the status. Raises on an error status,
    except a 404 on GET and any status listed in `allow`."""
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    request = urllib.request.Request(f"{BASE_URL}/rest{path}", data=data, method=method)
    user = pipelines_settings.geoserver_admin_user
    login = f"{user}:{pipelines_settings.geoserver_admin_password}"
    token = base64.b64encode(login.encode()).decode()
    request.add_header("Authorization", f"Basic {token}")
    request.add_header("Accept", "application/json")
    if data is not None:
        request.add_header("Content-Type", content_type)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status
    except urllib.error.HTTPError as error:
        if error.code in allow or (error.code == 404 and method == "GET"):
            return error.code
        detail = error.read().decode(errors="replace")[:500]
        raise RuntimeError(f"GeoServer {method} {path} -> {error.code}: {detail}") from error


def _exists(path: str) -> bool:
    return _call("GET", f"{path}?quietOnNotFound=true") == 200


def _wait_until_ready(attempts: int = 60, delay: float = 5) -> None:
    for _ in range(attempts):
        try:
            if _call("GET", "/about/version.json") == 200:
                return
        except (RuntimeError, OSError):
            pass
        time.sleep(delay)
    raise RuntimeError(f"GeoServer did not become ready at {BASE_URL}")


def _ensure_workspace() -> None:
    if not _exists(f"/workspaces/{WORKSPACE}.json"):
        _call("POST", "/workspaces", {"workspace": {"name": WORKSPACE}})
        logger.info("created GeoServer workspace %s", WORKSPACE)


def _ensure_datastore() -> None:
    """The connection from GeoServer to our Postgres database."""
    params = {
        "dbtype": "postgis",
        "host": pipelines_settings.postgres_host,
        "port": pipelines_settings.postgres_port,
        "database": pipelines_settings.postgres_db,
        "schema": "public",
        "user": pipelines_settings.postgres_user,
        "passwd": pipelines_settings.postgres_password,
    }
    body = {
        "dataStore": {
            "name": DATASTORE,
            "enabled": True,
            "connectionParameters": {
                "entry": [{"@key": key, "$": value} for key, value in params.items()]
            },
        }
    }
    base = f"/workspaces/{WORKSPACE}/datastores"
    if _exists(f"{base}/{DATASTORE}.json"):
        _call("PUT", f"{base}/{DATASTORE}", body)
    else:
        _call("POST", base, body)
        logger.info("created GeoServer datastore %s", DATASTORE)


def _ensure_sign_in() -> None:
    """Make GeoServer accept the provider's sign-in tokens and read roles from them."""
    settings = SIGN_IN_FILTER_TEMPLATE.format(
        name=SIGN_IN_FILTER,
        jwks_url=pipelines_settings.oidc_jwks_url,
        audience=pipelines_settings.oidc_audience,
        roles_claim=pipelines_settings.oidc_roles_claim,
        role_names=";".join(f"{role}={name}" for role, name in ROLE_NAMES.items()),
        client_id=pipelines_settings.oidc_client_id,
        authorization_url=pipelines_settings.oidc_authorization_url,
        token_url=pipelines_settings.oidc_token_url,
    ).encode()
    base = "/security/authfilters"
    # Update it, or add it if the update says it is not there. (Asking first does not
    # work: GeoServer answers 200 for a filter that does not exist.)
    xml = "application/xml"
    if _call("PUT", f"{base}/{SIGN_IN_FILTER}", settings, xml, allow=(404,)) == 404:
        _call("POST", base, settings, xml)
        logger.info("added sign-in token check to GeoServer")
    chain = DEFAULT_CHAIN.format(name=SIGN_IN_FILTER).encode()
    _call("PUT", "/security/filterchain/default", chain, "application/xml")


def _set_access(layer: ManagedLayer) -> None:
    """A private layer gets a rule: only the signed-in roles may read it. A public layer
    has no rule, so GeoServer's default (anyone may read) applies. To anyone not allowed,
    GeoServer answers as if the layer did not exist."""
    rule = f"{WORKSPACE}.{layer.name}.r"
    base = "/security/acl/layers"
    if layer.is_public:
        _call("DELETE", f"{base}/{rule}", allow=(404,))
        return
    body = {rule: ",".join(ROLE_NAMES.values())}
    if _call("POST", base, body, allow=(409,)) == 409:  # the rule already exists
        _call("PUT", base, body)


def _ensure_style(layer: ManagedLayer) -> None:
    name = layer.name
    symbolizer = SYMBOLIZERS[layer.geometry_type].format(
        shape=escape(layer.shape), color=escape(layer.color), size=layer.size
    )
    sld = SLD_TEMPLATE.format(name=name, title=escape(layer.title), symbolizer=symbolizer).encode()
    base = f"/workspaces/{WORKSPACE}/styles"
    sld_type = "application/vnd.ogc.sld+xml"
    if _exists(f"{base}/{name}.json"):
        _call("PUT", f"{base}/{name}", sld, sld_type)
    else:
        _call("POST", f"{base}?name={name}", sld, sld_type)


def publish_layer(layer: ManagedLayer) -> str:
    """Create or update the GeoServer layer for this table. Returns its WMS name."""
    _wait_until_ready()
    _ensure_workspace()
    _ensure_datastore()
    _ensure_sign_in()
    # Before the layer exists in GeoServer, so a private layer is never briefly open.
    _set_access(layer)

    base = f"/workspaces/{WORKSPACE}/datastores/{DATASTORE}/featuretypes"
    if not _exists(f"{base}/{layer.name}.json"):
        _call(
            "POST",
            base,
            {
                "featureType": {
                    "name": layer.name,
                    "nativeName": layer.name,
                    "title": layer.title,
                    "srs": "EPSG:4326",
                    "nativeBoundingBox": WORLD,
                    "latLonBoundingBox": WORLD,
                }
            },
        )
    else:
        _call("PUT", f"{base}/{layer.name}", {"featureType": {"title": layer.title}})

    _ensure_style(layer)
    _call(
        "PUT",
        f"/layers/{WORKSPACE}:{layer.name}",
        {"layer": {"defaultStyle": {"name": layer.name, "workspace": WORKSPACE}}},
    )
    wms_name = f"{WORKSPACE}:{layer.name}"
    logger.info("published GeoServer layer %s", wms_name)
    return wms_name


def unpublish_layer(name: str) -> None:
    """Remove a layer from GeoServer: the layer, its style and its access rule. Safe to
    repeat. The rule goes last, so a private layer is never briefly open."""
    _wait_until_ready()
    featuretypes = f"/workspaces/{WORKSPACE}/datastores/{DATASTORE}/featuretypes"
    _call("DELETE", f"{featuretypes}/{name}?recurse=true", allow=(404,))
    _call("DELETE", f"/workspaces/{WORKSPACE}/styles/{name}?purge=true", allow=(404,))
    _call("DELETE", f"/security/acl/layers/{WORKSPACE}.{name}.r", allow=(404,))
    logger.info("removed GeoServer layer %s:%s", WORKSPACE, name)
