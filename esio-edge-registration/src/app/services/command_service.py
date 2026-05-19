"""
CommandService — maps CLI command messages from the cloud to esio-edge-core HTTP API calls.

Command message format (from cloud terminal):
{
    "trxid": str,
    "mtype": "command",
    "topic": "services/command",
    "payload": {
        "domain": "config" | "processor" | "device" | "settings",
        "resource": "source" | "tag" | "channel" | "driver" | ...,
        "action": "list" | "show" | "define" | "remove" | ...,
        "args": { ... }
    }
}

Returns RESPONSE with {trxid, status, payload}.
"""
import httpx
from typing import Callable
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)


# Map (domain, resource, action) → (HTTP method, URL path template)
COMMAND_MAP = {
    # config.driver
    ("config", "driver",        "list"):   ("GET",    "/api/v1/drivers"),
    ("config", "driver",        "show"):   ("GET",    "/api/v1/drivers/{name}"),
    ("config", "driver",        "define"): ("POST",   "/api/v1/drivers"),
    ("config", "driver",        "remove"): ("DELETE", "/api/v1/drivers/{name}"),
    # config.protocol
    ("config", "protocol",      "list"):   ("GET",    "/api/v1/protocols"),
    ("config", "protocol",      "show"):   ("GET",    "/api/v1/protocols/{name}"),
    ("config", "protocol",      "define"): ("POST",   "/api/v1/protocols"),
    ("config", "protocol",      "remove"): ("DELETE", "/api/v1/protocols/{name}"),
    # config.channel
    ("config", "channel",       "list"):   ("GET",    "/api/v1/channels"),
    ("config", "channel",       "show"):   ("GET",    "/api/v1/channels/{name}"),
    ("config", "channel",       "define"): ("POST",   "/api/v1/channels"),
    ("config", "channel",       "remove"): ("DELETE", "/api/v1/channels/{name}"),
    # config.source
    ("config", "source",        "list"):   ("GET",    "/api/v1/sources"),
    ("config", "source",        "show"):   ("GET",    "/api/v1/sources/{name}"),
    ("config", "source",        "define"): ("POST",   "/api/v1/sources"),
    ("config", "source",        "remove"): ("DELETE", "/api/v1/sources/{name}"),
    # config.tag
    ("config", "tag",           "list"):   ("GET",    "/api/v1/sources/{source}/tags"),
    ("config", "tag",           "show"):   ("GET",    "/api/v1/sources/{source}/tags/{name}"),
    ("config", "tag",           "define"): ("POST",   "/api/v1/sources/{source}/tags"),
    ("config", "tag",           "remove"): ("DELETE", "/api/v1/sources/{source}/tags/{name}"),
    # config.prototype
    ("config", "prototype",     "list"):   ("GET",    "/api/v1/prototypes"),
    ("config", "prototype",     "show"):   ("GET",    "/api/v1/prototypes/{name}"),
    ("config", "prototype",     "define"): ("POST",   "/api/v1/prototypes"),
    ("config", "prototype",     "remove"): ("DELETE", "/api/v1/prototypes/{name}"),
    # device
    ("device", None,            "status"): ("GET",    "/api/v1/health"),
    # settings
    ("config", "settings",      "show"):   ("GET",    "/api/v1/settings"),
    ("config", "settings",      "set"):    ("PATCH",  "/api/v1/settings"),
    # processor
    ("processor", None,         "write"):  ("POST",   "/api/v1/processor/write"),
}


class CommandService:
    def __init__(self, core_url: str, send_fn: Callable[[str, str, dict], None]):
        self._core_url = core_url
        self._send = send_fn

    def handle(self, msg: dict) -> None:
        trxid = msg.get("trxid", "")
        payload = msg.get("payload", {})
        domain = payload.get("domain")
        resource = payload.get("resource")
        action = payload.get("action")
        args = payload.get("args", {})

        log.info("CommandService received", domain=domain, resource=resource, action=action)

        # Lookup route
        route = COMMAND_MAP.get((domain, resource, action)) or \
                COMMAND_MAP.get((domain, None, action))

        if not route:
            self._respond(trxid, 404, {"error": f"Unknown command: {domain}.{resource}.{action}"})
            return

        method, path_template = route
        try:
            path = path_template.format(**args)
        except KeyError as e:
            self._respond(trxid, 400, {"error": f"Missing argument: {e}"})
            return

        url = f"{self._core_url}{path}"
        body = args.get("body") or {k: v for k, v in args.items()
                                     if k not in ("name", "source", "tag_name")}

        try:
            resp = httpx.request(method, url, json=body if method in ("POST", "PUT", "PATCH") else None,
                                 timeout=15)
            data = resp.json() if resp.content else {}
            self._respond(trxid, resp.status_code, data)
        except Exception as e:
            log.warning("CommandService HTTP error", url=url, error=str(e))
            self._respond(trxid, 503, {"error": str(e)})

    def _respond(self, trxid: str, status: int, payload: dict) -> None:
        self._send("response", "services/registration/response", {
            "trxid": trxid,
            "status": status,
            "payload": payload,
        })
