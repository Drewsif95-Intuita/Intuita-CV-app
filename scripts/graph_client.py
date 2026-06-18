"""
graph_client.py — thin Microsoft Graph wrapper used by the setup scripts.

Auth model for the SETUP SCRIPTS (one-time, run by you as an admin):
  Uses MSAL device-code or client-credentials flow to get a token with
  Sites.Manage.All / Sites.ReadWrite.All so it can create lists and load data.

NOTE: the runtime BACKEND uses a *different*, narrower auth path (on-behalf-of the
signed-in user). This module is for the admin-run migration only.

Env vars expected (see docs/SETUP.md):
  TENANT_ID, CLIENT_ID                 — the registered Entra app
  CLIENT_SECRET                        — for client-credentials (app-only) flow
  SP_HOSTNAME   e.g. contoso.sharepoint.com
  SP_SITE_PATH  e.g. /sites/SkillsMatrix
"""
import os, time

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

import requests, msal
from env_loader import load_env

load_env()  # pull config from .env if present (real env vars still win)

GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES_APP = ["https://graph.microsoft.com/.default"]


def get_app_token() -> str:
    """Client-credentials (app-only) token for the migration scripts."""
    tenant = os.environ["TENANT_ID"]
    app = msal.ConfidentialClientApplication(
        client_id=os.environ["CLIENT_ID"],
        client_credential=os.environ["CLIENT_SECRET"],
        authority=f"https://login.microsoftonline.com/{tenant}",
    )
    result = app.acquire_token_for_client(scopes=SCOPES_APP)
    if "access_token" not in result:
        raise RuntimeError(f"Token error: {result.get('error_description', result)}")
    return result["access_token"]


class Graph:
    def __init__(self, token: str):
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}",
                               "Content-Type": "application/json"})

    def _req(self, method, url, **kw):
        if not url.startswith("http"):
            url = GRAPH + url
        for attempt in range(5):
            r = self.s.request(method, url, **kw)
            if r.status_code == 429:  # throttled
                wait = int(r.headers.get("Retry-After", "5"))
                time.sleep(wait); continue
            if r.status_code >= 500:
                time.sleep(2 ** attempt); continue
            if not r.ok:
                raise RuntimeError(f"{method} {url} -> {r.status_code}: {r.text[:500]}")
            return r.json() if r.text else {}
        raise RuntimeError(f"{method} {url} failed after retries")

    def get(self, url, **kw):    return self._req("GET", url, **kw)
    def post(self, url, **kw):   return self._req("POST", url, **kw)
    def patch(self, url, **kw):  return self._req("PATCH", url, **kw)
    def delete(self, url, **kw): return self._req("DELETE", url, **kw)

    # --- site / list helpers ---
    def get_site_id(self, hostname: str, site_path: str) -> str:
        data = self.get(f"/sites/{hostname}:{site_path}")
        return data["id"]

    def list_exists(self, site_id: str, display_name: str):
        data = self.get(f"/sites/{site_id}/lists?$filter=displayName eq '{display_name}'")
        items = data.get("value", [])
        return items[0]["id"] if items else None

    def paged(self, url):
        """Yield all items across @odata.nextLink pages."""
        while url:
            data = self.get(url)
            for v in data.get("value", []):
                yield v
            url = data.get("@odata.nextLink")
