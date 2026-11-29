"""Live smoke test for the Material UI, OAuth, and unrestricted Open API changes.

Run against a locally started AstrBot:
    python scripts/smoke_test.py --base http://127.0.0.1:6185 --password <password>
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urlparse

PASS = "\033[32mPASS\033[0m"
FAIL = "\033[31mFAIL\033[0m"


def request(
    base: str,
    path: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    token: str | None = None,
    api_key: str | None = None,
    follow: bool = True,
) -> tuple[int, dict, bytes]:
    """Send one HTTP request and return the status, headers and body.

    Args:
        base: Base URL of the running server.
        path: Request path.
        method: HTTP method.
        body: Optional JSON body.
        token: Optional dashboard JWT.
        api_key: Optional Open API key.
        follow: Whether redirects are followed.

    Returns:
        A tuple of status code, response headers and raw body.
    """
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if api_key:
        headers["X-API-Key"] = api_key
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = (
        urllib.request.build_opener()
        if follow
        else urllib.request.build_opener(NoRedirect)
    )
    try:
        with opener.open(req, timeout=30) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def json_body(raw: bytes) -> dict:
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}


def report(name: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{PASS if ok else FAIL}] {name}{(' - ' + detail) if detail else ''}")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:6185")
    parser.add_argument("--username", default="astrbot")
    parser.add_argument("--password", required=True)
    args = parser.parse_args()
    base = args.base.rstrip("/")

    failures = 0

    print("\n== 1. Dashboard login ==")
    status, _, raw = request(
        base,
        "/api/v1/auth/login",
        method="POST",
        body={"username": args.username, "password": args.password},
    )
    payload = json_body(raw)
    token = payload.get("data", {}).get("token")
    if not report("login returns a session token", status == 200 and bool(token)):
        print("     cannot continue without a session")
        return 1
    failures += 0

    print("\n== 2. Material Design 3 assets ==")
    status, _, raw = request(base, "/")
    html = raw.decode("utf-8", "replace")
    failures += not report(
        "login page is served", status == 200 and '<div id="app">' in html
    )
    failures += not report("Roboto is loaded", "Roboto" in html)

    css_href = ""
    for part in html.split('href="')[1:]:
        candidate = part.split('"')[0]
        if candidate.endswith(".css"):
            css_href = candidate
            break
    if css_href:
        status, _, raw = request(base, css_href)
        css = raw.decode("utf-8", "replace")
        failures += not report(
            "M3 shape tokens are present",
            "--md-sys-shape-corner" in css,
        )
        failures += not report(
            "M3 state-layer tokens are present",
            "--md-sys-state-hover-opacity" in css,
        )
        failures += not report(
            "M3 elevation tokens are present",
            "--md-sys-elevation-3" in css,
        )

    # Vuetify injects the theme colours at runtime, so the M3 palette is
    # verified against the JavaScript bundle that carries it.
    js_href = ""
    for part in html.split('src="')[1:]:
        candidate = part.split('"')[0]
        if candidate.endswith(".js"):
            js_href = candidate
            break
    if js_href:
        status, _, raw = request(base, js_href)
        js = raw.decode("utf-8", "replace")
        failures += not report(
            "M3 baseline primary colour is bundled",
            "6750A4" in js,
        )
        failures += not report(
            "M3 surface-container roles are bundled",
            "surface-container-highest" in js,
        )

    print("\n== 3. Unrestricted Open API access ==")
    status, _, raw = request(
        base,
        "/api/v1/api-keys",
        method="POST",
        body={"name": "smoke-test"},
        token=token,
    )
    key_payload = json_body(raw).get("data", {})
    raw_key = key_payload.get("api_key")
    if not report("API key created", status == 200 and bool(raw_key)):
        return 1
    failures += not report(
        "key reports full access",
        key_payload.get("scopes") == ["*"],
        str(key_payload.get("scopes")),
    )

    for label, path in [
        ("im/bots", "/api/v1/im/bots"),
        ("chat/sessions", "/api/v1/chat/sessions?page=1&page_size=5&username=smoke"),
        ("configs", "/api/v1/configs"),
        ("skills", "/api/v1/skills"),
        ("agent-runtimes", "/api/v1/agent-runtimes"),
    ]:
        status, _, raw = request(base, path, api_key=raw_key)
        envelope = json_body(raw)
        failures += not report(
            f"key reaches {label}",
            status == 200 and envelope.get("status") == "ok",
            f"HTTP {status}",
        )

    status, _, raw = request(base, "/api/v1/im/bots", api_key="abk_bogus")
    failures += not report(
        "an invalid key is still rejected",
        status == 401,
        f"HTTP {status}",
    )

    print("\n== 4. OAuth login ==")
    status, _, raw = request(base, "/api/v1/auth/oauth/providers")
    providers = json_body(raw).get("data", {}).get("providers", [])
    failures += not report(
        "providers endpoint answers", status == 200, f"HTTP {status}"
    )
    print(f"     configured providers: {[p['id'] for p in providers]}")

    if providers:
        provider_id = providers[0]["id"]
        status, headers, _ = request(
            base,
            f"/api/v1/auth/oauth/{provider_id}/authorize?redirect=/dashboard/default",
            follow=False,
        )
        location = ""
        for name, value in headers.items():
            if name.lower() == "location":
                location = value
                break
        query = parse_qs(urlparse(location).query)
        failures += not report(
            f"{provider_id} authorize returns a redirect",
            status in (302, 303) and location.startswith("http"),
            f"HTTP {status}",
        )
        failures += not report(
            "redirect carries PKCE and state",
            bool(query.get("code_challenge"))
            and query.get("code_challenge_method") == ["S256"]
            and bool(query.get("state")),
        )
        failures += not report(
            "redirect carries the client id",
            bool(query.get("client_id")),
        )

        status, _, raw = request(
            base,
            f"/api/v1/auth/oauth/{provider_id}/callback?code=abc&state=tampered",
        )
        message = json_body(raw).get("message", "")
        failures += not report(
            "callback rejects a tampered state",
            status == 400 and "state" in message.lower(),
            message,
        )
    else:
        print("     (OAuth disabled - enable dashboard.oauth to exercise the flow)")

    print("\n== 5. Hand-off endpoint ==")
    status, _, raw = request(
        base, "/api/v1/auth/oauth/exchange", method="POST", body={"handoff": "x" * 32}
    )
    failures += not report(
        "an unknown hand-off is rejected",
        status == 400,
        f"HTTP {status}",
    )

    print(
        f"\n{'ALL CHECKS PASSED' if failures == 0 else f'{failures} CHECK(S) FAILED'}"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
