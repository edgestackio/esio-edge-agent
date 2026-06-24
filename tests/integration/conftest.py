"""
Integration test configuration.

Environment:
  ESIO_TEST_ENV=local       (default) — local Docker stack
  ESIO_TEST_ENV=esiotest    — staging deployment at esiotest.com

All URLs can be overridden individually via environment variables.

Local stack assumptions:
  - Cloud runs via docker compose in ~/Development/esio
  - Edge runs via docker compose in ~/Development/esio-edge-agent
  - Caddy routes https://*.localhost → cloud services
  - Caddy TLS cert is installed (caddy trust / caddy-local-root.crt)
  - Edge registration exposed at http://localhost:8802
  - Edge bridge exposed at http://localhost:8801

Staging assumptions:
  - Cloud at https://acme.esiotest.com
  - Edge registration reachable via ESIO_EDGE_REGISTRATION_URL
  - Edge bridge reachable via ESIO_EDGE_BRIDGE_URL
"""
import os
import ssl
from dataclasses import dataclass, field

import pytest


@dataclass
class IntegrationConfig:
    # Cloud (Caddy-routed)
    cloud_url: str              # e.g. https://acme.localhost
    # Edge (direct port — no Caddy in front of edge)
    edge_registration_url: str  # e.g. http://localhost:8802
    edge_bridge_url: str        # e.g. http://localhost:8801
    # SSL — local uses self-signed Caddy cert
    verify_ssl: bool
    # Tenant context (set by Caddy hostname routing)
    tenant: str = "acme"


def _env(key: str, default: str) -> str:
    return os.environ.get(key, default)


def get_config() -> IntegrationConfig:
    env = _env("ESIO_TEST_ENV", "local")

    if env == "esiotest":
        return IntegrationConfig(
            cloud_url=_env("ESIO_CLOUD_URL", "https://acme.esiotest.com"),
            edge_registration_url=_env("ESIO_EDGE_REGISTRATION_URL", "http://localhost:8802"),
            edge_bridge_url=_env("ESIO_EDGE_BRIDGE_URL", "http://localhost:8801"),
            verify_ssl=True,
            tenant="acme",
        )

    return IntegrationConfig(
        cloud_url=_env("ESIO_CLOUD_URL", "https://acme.localhost"),
        edge_registration_url=_env("ESIO_EDGE_REGISTRATION_URL", "http://localhost:8802"),
        edge_bridge_url=_env("ESIO_EDGE_BRIDGE_URL", "http://localhost:8801"),
        verify_ssl=False,  # local Caddy self-signed cert
        tenant="acme",
    )


@pytest.fixture(scope="session")
def config() -> IntegrationConfig:
    return get_config()
