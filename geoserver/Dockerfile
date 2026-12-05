# GeoServer plus its OpenID Connect extension, which lets GeoServer accept the same sign-in
# tokens as the API. Installed at build time so starting the container needs no download.
FROM docker.osgeo.org/geoserver:3.0.2

RUN INSTALL_EXTENSIONS=true STABLE_EXTENSIONS=sec-oidc /opt/install-extensions.sh
