"""
backend/graph_runtime.py — runtime Graph access for the web app.

AUTH MODEL (changed): APP-ONLY with backend-enforced visibility.

  The app authenticates to Graph as ITSELF (a service principal, via client secret)
  using application permissions. Individual users have NO direct SharePoint access at
  all — they only ever talk to THIS API. The backend reads the user's verified identity
  from their sign-in token, computes what they are allowed to see, and filters every
  Graph query to that scope.

  Why this model (vs on-behalf-of):
    - SharePoint list permissions are list-level, not row-level, so OBO would let any
      user read every row. App-only keeps users off the list entirely.
    - Visibility rules (self / discipline-lead / SLT) live in ONE place we control.
    - A normal user physically cannot request another person's data — they have no
      path to SharePoint except endpoints that pre-filter to their scope.

  Trade-off: SharePoint's own audit shows "the app" as the writer. We preserve the real
  actor by stamping the acting user's identity + timestamp into every written row.

Env vars: TENANT_ID, CLIENT_ID, CLIENT_SECRET, SP_HOSTNAME, SP_SITE_PATH
"""
import os, time
from functools import lru_cache

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

import requests, msal
from env_loader import load_env

load_env()  # pull config from .env if present (real env vars still win)

GRAPH = "https://graph.microsoft.com/v1.0"


@lru_cache(maxsize=1)
def _msal_app():
    return msal.ConfidentialClientApplication(
        client_id=os.environ["CLIENT_ID"],
        client_credential=os.environ["CLIENT_SECRET"],
        authority=f"https://login.microsoftonline.com/{os.environ['TENANT_ID']}",
    )


@lru_cache(maxsize=1)
def _app_token_cache():
    return {"token": None, "exp": 0}


def app_token() -> str:
    """App-only (client-credentials) Graph token, cached until ~expiry."""
    cache = _app_token_cache()
    if cache["token"] and time.time() < cache["exp"] - 60:
        return cache["token"]
    result = _msal_app().acquire_token_for_client(
        scopes=["https://graph.microsoft.com/.default"]
    )
    if "access_token" not in result:
        raise PermissionError(result.get("error_description", "app token failed"))
    cache["token"] = result["access_token"]
    cache["exp"] = time.time() + int(result.get("expires_in", 3600))
    return cache["token"]


class GraphRuntime:
    """Graph client authenticated as the application (app-only)."""

    def __init__(self):
        self.s = requests.Session()

    def _headers(self, etag=None):
        h = {"Authorization": f"Bearer {app_token()}", "Content-Type": "application/json",
             # allow $filter on non-indexed list columns (e.g. PersonId) on large lists
             "Prefer": "HonorNonIndexedQueriesWarningMayFailRandomly"}
        if etag:
            h["If-Match"] = etag
        return h

    def _req(self, method, url, etag=None, **kw):
        if not url.startswith("http"):
            url = GRAPH + url
        for attempt in range(4):
            r = self.s.request(method, url, headers=self._headers(etag), **kw)
            if r.status_code == 429:
                time.sleep(int(r.headers.get("Retry-After", "3"))); continue
            if r.status_code == 412:
                raise ConcurrencyError("The record changed since you loaded it.")
            if r.status_code >= 500:
                time.sleep(2 ** attempt); continue
            if not r.ok:
                raise GraphError(f"{method} {url} -> {r.status_code}: {r.text[:400]}")
            return r.json() if r.text else {}
        raise GraphError(f"{method} {url} failed after retries")

    def get(self, url):                     return self._req("GET", url)
    def post(self, url, json):              return self._req("POST", url, json=json)
    def patch(self, url, json, etag=None):  return self._req("PATCH", url, json=json, etag=etag)

    def paged(self, url):
        while url:
            data = self._req("GET", url)
            for v in data.get("value", []):
                yield v
            url = data.get("@odata.nextLink")


class GraphError(Exception): ...
class ConcurrencyError(Exception): ...
