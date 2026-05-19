"""
HTTP client for esio-edge-cli.
All calls are synchronous — this is a CLI, not a server.
"""
import json
import httpx
from typing import Optional
from rich.console import Console

console = Console(stderr=True)

# Map (domain, resource, action) → (method, url_template)
ROUTES = {
    # drivers
    ("config", "driver",        "list"):   ("GET",    "/api/v1/drivers"),
    ("config", "driver",        "show"):   ("GET",    "/api/v1/drivers/{name}"),
    ("config", "driver",        "define"): ("POST",   "/api/v1/drivers"),
    ("config", "driver",        "remove"): ("DELETE", "/api/v1/drivers/{name}"),
    # protocols
    ("config", "protocol",      "list"):   ("GET",    "/api/v1/protocols"),
    ("config", "protocol",      "show"):   ("GET",    "/api/v1/protocols/{name}"),
    ("config", "protocol",      "define"): ("POST",   "/api/v1/protocols"),
    ("config", "protocol",      "remove"): ("DELETE", "/api/v1/protocols/{name}"),
    # processor-types
    ("config", "processor-type","list"):   ("GET",    "/api/v1/processor-types"),
    ("config", "processor-type","show"):   ("GET",    "/api/v1/processor-types/{name}"),
    ("config", "processor-type","define"): ("POST",   "/api/v1/processor-types"),
    ("config", "processor-type","remove"): ("DELETE", "/api/v1/processor-types/{name}"),
    # channels
    ("config", "channel",       "list"):   ("GET",    "/api/v1/channels"),
    ("config", "channel",       "show"):   ("GET",    "/api/v1/channels/{name}"),
    ("config", "channel",       "define"): ("POST",   "/api/v1/channels"),
    ("config", "channel",       "remove"): ("DELETE", "/api/v1/channels/{name}"),
    # prototypes
    ("config", "prototype",     "list"):   ("GET",    "/api/v1/prototypes"),
    ("config", "prototype",     "show"):   ("GET",    "/api/v1/prototypes/{name}"),
    ("config", "prototype",     "define"): ("POST",   "/api/v1/prototypes"),
    ("config", "prototype",     "remove"): ("DELETE", "/api/v1/prototypes/{name}"),
    # sources
    ("config", "source",        "list"):   ("GET",    "/api/v1/sources"),
    ("config", "source",        "show"):   ("GET",    "/api/v1/sources/{name}"),
    ("config", "source",        "define"): ("POST",   "/api/v1/sources"),
    ("config", "source",        "remove"): ("DELETE", "/api/v1/sources/{name}"),
    # tags
    ("config", "tag",           "list"):   ("GET",    "/api/v1/sources/{source}/tags"),
    ("config", "tag",           "show"):   ("GET",    "/api/v1/sources/{source}/tags/{name}"),
    ("config", "tag",           "define"): ("POST",   "/api/v1/sources/{source}/tags"),
    ("config", "tag",           "remove"): ("DELETE", "/api/v1/sources/{source}/tags/{name}"),
    # settings
    ("config", "settings",      "show"):   ("GET",    "/api/v1/settings"),
    ("config", "settings",      "set"):    ("PATCH",  "/api/v1/settings"),
    # device
    ("device", None,            "status"): ("GET",    "/api/v1/health"),
    # cloud
    ("cloud", None,             "status"): ("GET",    "/api/v1/cloud/status"),
    # processor
    ("processor", None,         "pull"):   ("POST",   "/api/v1/processor/pull"),
    ("processor", None,         "write"):  ("POST",   "/api/v1/processor/write"),
    # historian
    ("historian", None,         "list"):   ("GET",    "/api/v1/historian/values"),
    ("historian", None,         "show"):   ("GET",    "/api/v1/historian/values"),
}


class EdgeClient:
    def __init__(self, core_url: str = "http://localhost:8000", timeout: float = 15.0):
        self.core_url = core_url.rstrip("/")
        self.timeout = timeout

    def call(self, cmd: dict) -> dict:
        """Execute an HTTP command. Returns {"status": int, "data": any}."""
        domain = cmd.get("domain")
        resource = cmd.get("resource")
        action = cmd.get("action")
        args = cmd.get("args", {})

        route = ROUTES.get((domain, resource, action)) or ROUTES.get((domain, None, action))
        if not route:
            return {"status": 400, "data": {"error": f"No route for {domain}.{resource}.{action}"}}

        method, path_tmpl = route

        try:
            path = path_tmpl.format(**args)
        except KeyError as e:
            return {"status": 400, "data": {"error": f"Missing argument: {e}"}}

        url = self.core_url + path

        # Build request
        params = {}
        body = None

        if method == "GET":
            if domain == "historian":
                params["source"] = args.get("source", "")
                if args.get("tag"):
                    params["tag"] = args["tag"]
                params["limit"] = args.get("limit", 10)
        elif method in ("POST", "PUT", "PATCH"):
            if "body" in args:
                body = {"name": args.get("name"), **args["body"]}
                if args.get("source"):
                    body["source"] = args["source"]
                body = {k: v for k, v in body.items() if v is not None}
            elif domain == "processor" and action == "pull":
                body = {"source": args.get("source", ""), "save": bool(args.get("save", False))}
            elif domain == "processor" and action == "write":
                body = {"tags": [{"name": args.get("tag"), "value": args.get("value"),
                                  "source": args.get("source")}]}
            else:
                body = {k: v for k, v in args.items() if k not in ("name", "source") and k != "body"}
                if args.get("name"):
                    body["name"] = args["name"]

        try:
            resp = httpx.request(method, url, params=params or None,
                                 json=body, timeout=self.timeout)
            data = resp.json() if resp.content else {}
            return {"status": resp.status_code, "data": data}
        except httpx.ConnectError:
            return {"status": 503, "data": {"error": f"Cannot connect to {self.core_url}. Is esio-edge-core running?"}}
        except httpx.TimeoutException:
            return {"status": 504, "data": {"error": f"Request timed out after {self.timeout}s"}}
        except Exception as e:
            return {"status": 500, "data": {"error": str(e)}}

    def health(self) -> Optional[dict]:
        try:
            resp = httpx.get(f"{self.core_url}/api/v1/health", timeout=3.0)
            return resp.json() if resp.status_code == 200 else None
        except Exception:
            return None
