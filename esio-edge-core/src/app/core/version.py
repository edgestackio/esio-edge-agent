"""
Software version for esio-edge-core.

RULE: Update VERSION before every commit and push.
      This file is intentionally not driven by an env var — the version represents
      the software release, not a deployment configuration.

VERSIONING SCHEME: semantic versioning  MAJOR.MINOR.PATCH
  MAJOR — breaking changes to the public API or architecture
  MINOR — new features, backward-compatible
  PATCH — bug fixes, documentation, dependency updates

LOGGED AT STARTUP:
  The version is printed by the lifespan handler in api.py so it is always
  visible in logs immediately after the service starts, making it easy to
  confirm which build is running in a given container.
"""

VERSION = "0.1.0"
