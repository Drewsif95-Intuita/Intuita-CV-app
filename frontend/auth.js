// auth.js — MSAL browser sign-in + API helper.
// Fill CLIENT_ID and TENANT_ID from your Entra app registration (see docs/SETUP.md).
// The SCOPE is the custom API scope you expose on that app registration.

let MSAL_CONFIG = null;

// Scope: the backend validates a token issued for itself, then calls Graph app-only.
// Expose an API scope like  api://<client-id>/access_as_user  on the app registration.
let API_SCOPE = window.__CONFIG__?.apiScope || "api://REPLACE_WITH_CLIENT_ID/access_as_user";

let msalInstance = null;
let account = null;
let redirectAccessToken = null;

async function loadAuthConfig() {
  const fallback = window.__CONFIG__ || {};
  let runtime = {};
  try {
    const res = await fetch("/api/config", { cache: "no-store" });
    if (res.ok) runtime = await res.json();
  } catch {
    runtime = {};
  }
  const runtimeValues = Object.fromEntries(
    Object.entries(runtime).filter(([, value]) => value)
  );
  const cfg = { ...fallback, ...runtimeValues };
  const clientId = cfg.clientId || "REPLACE_WITH_CLIENT_ID";
  const tenantId = cfg.tenantId || "REPLACE_WITH_TENANT_ID";
  API_SCOPE = cfg.apiScope || `api://${clientId}/access_as_user`;
  MSAL_CONFIG = {
    auth: {
      clientId,
      authority: `https://login.microsoftonline.com/${tenantId}`,
      redirectUri: window.location.origin,
    },
    cache: { cacheLocation: "sessionStorage" },
  };
}

async function initAuth() {
  await loadAuthConfig();
  msalInstance = new msal.PublicClientApplication(MSAL_CONFIG);
  await msalInstance.initialize();
  const resp = await msalInstance.handleRedirectPromise();
  if (resp?.account) {
    account = resp.account;
    redirectAccessToken = resp.accessToken || null;
    msalInstance.setActiveAccount(account);
  }
  else {
    const accts = msalInstance.getAllAccounts();
    if (accts.length) {
      account = accts[0];
      msalInstance.setActiveAccount(account);
    }
  }
  return account;
}

async function signIn() {
  await msalInstance.loginRedirect({ scopes: [API_SCOPE] });
}

function signOut() {
  msalInstance.logoutRedirect({ account });
}

async function getToken() {
  if (redirectAccessToken) {
    const token = redirectAccessToken;
    redirectAccessToken = null;
    return token;
  }
  if (!account) {
    account = msalInstance.getActiveAccount() || msalInstance.getAllAccounts()[0] || null;
    if (account) msalInstance.setActiveAccount(account);
  }
  if (!account) throw new Error("Not signed in");
  try {
    const r = await msalInstance.acquireTokenSilent({ scopes: [API_SCOPE], account });
    if (!r?.accessToken) throw new Error("No access token returned");
    return r.accessToken;
  } catch (e) {
    // Redirect-based token acquisition navigates away and completes on the next load.
    await msalInstance.acquireTokenRedirect({ scopes: [API_SCOPE], account });
    throw new Error("Redirecting to refresh sign-in");
  }
}

// Thin fetch wrapper that attaches the bearer token and parses errors loudly.
async function api(path, { method = "GET", body } = {}) {
  const token = await getToken();
  const res = await fetch(`/api${path}`, {
    method,
    headers: { "Authorization": `Bearer ${token}`, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let detail;
    try { detail = await res.json(); } catch { detail = { message: res.statusText }; }
    const message = detail.message
      || (typeof detail.detail === "string" ? detail.detail : detail.detail?.message)
      || `Request failed (${res.status})`;
    const err = new Error(message);
    err.status = res.status; err.detail = detail;
    throw err;
  }
  return res.status === 204 ? null : res.json();
}

window.Auth = { initAuth, signIn, signOut, getToken, api };
