"""
backend/token_validation.py — verify incoming user access tokens properly.

The prototype read token claims WITHOUT verifying the signature. That is unsafe on a
public URL: it trusts whatever identity the token claims. This module fixes that by:

  1. fetching Microsoft Entra's public signing keys (JWKS) for your tenant, cached
  2. verifying the token's cryptographic SIGNATURE against those keys
  3. checking the token was ISSUED BY your tenant (issuer)
  4. checking the token was issued FOR your app (audience)
  5. checking it hasn't expired

If any check fails, the token is rejected. This closes the impersonation hole.

Env vars used: TENANT_ID, CLIENT_ID
"""
import os, time, requests, jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError
from env_loader import load_env

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

load_env()

_TENANT = os.environ.get("TENANT_ID", "")
_CLIENT = os.environ.get("CLIENT_ID", "")

# Entra publishes signing keys here; tokens are signed with rotating keys from this set.
_JWKS_URL = f"https://login.microsoftonline.com/{_TENANT}/discovery/v2.0/keys"

# Accepted issuers — v2.0 tokens use this form. (v1.0 tokens use sts.windows.net; we
# accept both to be safe across MSAL configurations.)
_ISSUERS = {
    f"https://login.microsoftonline.com/{_TENANT}/v2.0",
    f"https://sts.windows.net/{_TENANT}/",
}

# Accepted audiences — a token minted for THIS app will have aud = our client id, or
# the api://<client-id> App ID URI when issued for the custom API scope.
_AUDIENCES = {_CLIENT, f"api://{_CLIENT}"}

_jwk_client = None
class RequestsJWKClient(PyJWKClient):
    def fetch_data(self):
        try:
            response = requests.get(self.uri, headers=self.headers, timeout=self.timeout)
            response.raise_for_status()
            jwk_set = response.json()
        except Exception as e:
            raise PyJWKClientConnectionError(
                f'Fail to fetch data from the url, err: "{e}"'
            ) from e

        if self.jwk_set_cache is not None:
            self.jwk_set_cache.put(jwk_set)
        return jwk_set


def _client():
    global _jwk_client
    if _jwk_client is None:
        _jwk_client = RequestsJWKClient(_JWKS_URL, cache_keys=True, lifespan=3600)
    return _jwk_client


class TokenError(Exception):
    pass


def validate(token: str) -> dict:
    """Validate the token fully and return its claims, or raise TokenError."""
    if not _TENANT or not _CLIENT:
        raise TokenError("Server not configured (TENANT_ID/CLIENT_ID missing)")
    try:
        signing_key = _client().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=list(_AUDIENCES),
            options={"verify_aud": True, "verify_signature": True, "verify_exp": True},
        )
    except jwt.ExpiredSignatureError:
        raise TokenError("Token expired")
    except jwt.InvalidAudienceError:
        raise TokenError("Token was not issued for this application")
    except Exception as e:
        raise TokenError(f"Token validation failed: {e}")

    # issuer check (PyJWT doesn't enforce a *set* of issuers, so do it explicitly)
    iss = claims.get("iss", "")
    if iss not in _ISSUERS:
        raise TokenError("Token issued by an untrusted authority")

    return claims
