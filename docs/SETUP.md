# Setup & Deploy — Internal CV (Azure Web App)

This app is built exactly like the Skills Matrix: an app-only FastAPI backend that
serves a static SPA, signs users in with Entra (MSAL), and reads/writes SharePoint via
Microsoft Graph. It runs against the **same SharePoint site** as the Skills Matrix so it
can resolve identity from `People` and read `IndustryExperience` / `Certifications`, and
it writes its own new list, **`CareerHistory`**.

Because it shares the site, the fastest path **reuses the Skills Matrix Entra app
registration** — that app already has the Graph permissions and admin consent. You only
need to (1) add a redirect URI, (2) create one new list, (3) deploy.

The stages:

1. Reuse (or register) the Entra app
2. Create the SharePoint list(s)
3. Run locally to verify
4. Deploy to Azure App Service

---

## Prerequisites

- The Skills Matrix is already set up (site + Entra app + `People`/`IndustryExperience`/`Certifications` lists). If not, do that first.
- Python 3.11+ locally.
- The [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) (`az`) signed in to the subscription, **or** Portal access. Node is not required — the frontend is static files.

---

## Stage 1 — Entra app (reuse the Skills Matrix one)

The Skills Matrix app registration already has what this app needs:
- **Application** Graph permission `Sites.ReadWrite.All` (+ admin consent) — runtime read/write.
- An exposed API scope `api://<client-id>/access_as_user` — what the SPA requests.
- **Application** `Sites.Manage.All` — only needed to *create* the list in Stage 2.

So the only change is to register where this new app will sign people back to:

1. **Entra admin centre → App registrations →** open the **Skills Matrix** app.
2. **Authentication → Single-page application → Add URI.** Add both:
   - `http://localhost:8001` for this CV app locally, if Skills Matrix is already using `8000`
   - your future production URL, e.g. `https://fsp-internal-cv.azurewebsites.net`
3. Save. Nothing else changes — same client id, tenant id, secret, and API scope.

The local redirect URI must match the browser origin exactly, including protocol, host
and port. Use `http://localhost:8001` in the browser, not `127.0.0.1`, unless you also
register the `127.0.0.1` URI.

> Prefer a separate registration? You can register a second app exactly as the Skills
> Matrix SETUP describes (same Graph permissions + `access_as_user` scope) and use its
> ids instead. Reuse is simpler for an internal tool; a separate app gives you
> independent secrets and a cleaner audit trail. Either works.

Put your config in `.env` (used by the scripts and for local runs):

```bash
cp .env.example .env
# fill in CLIENT_SECRET; the other values already point at the Skills Matrix app + site
```

---

## Stage 2 — Create the SharePoint list(s)

You said you can create the list yourself — there are two ways. **Either** is fine.

**Option A — script (recommended; same as Skills Matrix):**

```bash
cd scripts
python -m pip install -r ../backend/requirements.txt
python test_connection.py     # verifies config, token, site, and the lists it depends on
python create_lists.py        # creates CareerHistory (+ optional CareerProfile); idempotent
```

`test_connection.py` confirms `People`, `IndustryExperience` and `Certifications` are
present on the site (it reads them) and tells you whether `CareerHistory` exists yet.
`create_lists.py` skips anything already there, so it's safe to re-run.

**Option B — by hand in SharePoint:** follow `docs/SHAREPOINT_LIST.md` to create the
columns manually. Use this if app-only list creation is locked down in your tenant.

> `CareerProfile` is optional — it stores the one-line headline + professional summary
> shown on the CV view. If you skip it, the app still works; the summary just won't
> persist. Remove it from `scripts/schema.py` (and skip it in the manual guide) if you
> don't want it.

---

## Stage 3 — Run locally to verify

```bash
cd backend
python -m pip install -r requirements.txt
cd ..
python -m uvicorn app:app --host 127.0.0.1 --port 8001
```

Open `http://localhost:8001`, sign in with an account whose identity matches a row in
`People`, and you should see your CV workspace. Add a position; pick a company from the
suggestions (drawn from your Industry Experience) and watch the industry auto-fill.

---

## Stage 4 — Deploy to Azure App Service

Same model as the Skills Matrix: a Linux Python App Service, env vars as App Settings,
Oryx builds from `requirements.txt`, and the app serves its own frontend — one deploy
covers API + UI.

### 4a. Create the App Service (once)

**Azure CLI:**

```bash
RG=rg-fsp-internal-tools
PLAN=asp-fsp-tools
APP=fsp-internal-cv                 # becomes https://fsp-internal-cv.azurewebsites.net
LOCATION=uksouth

az group create -n $RG -l $LOCATION
az appservice plan create -g $RG -n $PLAN --is-linux --sku B1
az webapp create -g $RG -p $PLAN -n $APP --runtime "PYTHON:3.11"
```

(Portal equivalent: **Create → Web App**, Publish *Code*, Runtime *Python 3.11*, OS
*Linux*, an existing or new B1 plan.)

### 4b. Configure it

```bash
# App settings == the .env values. NEVER commit the secret; set it here.
az webapp config appsettings set -g $RG -n $APP --settings \
  TENANT_ID="2b2be886-35a1-46c4-80d7-dd71a5806f75" \
  CLIENT_ID="2a673f56-e920-4a05-b268-fda4ea36856c" \
  CLIENT_SECRET="<the secret value>" \
  SP_HOSTNAME="intuitaconsulting.sharepoint.com" \
  SP_SITE_PATH="/sites/SkillsMatrix" \
  SCM_DO_BUILD_DURING_DEPLOYMENT="true"

# Startup command: gunicorn (in the Azure Python image) running the ASGI app via the
# uvicorn worker. app.py exposes `app` from backend/main.py.
az webapp config set -g $RG -n $APP \
  --startup-file "gunicorn -w 2 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000 app:app"
```

(Portal: **Settings → Environment variables** for the App Settings; **Settings →
Configuration → Startup Command** for the gunicorn line.)

### 4c. Deploy the code (ZIP deploy)

From the project root (the folder with `app.py`):

```bash
zip -r ../internal-cv.zip . \
  -x '*.git*' -x '*__pycache__*' -x '.env' -x 'deploy/*' -x '.vscode/*'

az webapp deploy -g $RG -n $APP --type zip --src-path ../internal-cv.zip
```

Oryx sees `runtime.txt` + `requirements.txt`, builds the venv, and starts the app with
your startup command. (This is the same artifact pattern as the Skills Matrix `deploy/`
zips — bump the version query strings in `frontend/index.html` when you ship UI changes
so browsers don't serve stale `app.js`/`app.css`.)

### 4d. Point sign-in at the deployed URL

Back in the Entra app's **Authentication → SPA redirect URIs**, make sure
`https://<APP>.azurewebsites.net` is listed (Stage 1). Browse to it and sign in.

> **Hardening for production (optional):** restrict the App Service to your corporate
> network / Entra-only access; and, if you want this app to touch *only* the
> Skills Matrix site, switch the Entra app from `Sites.ReadWrite.All` to `Sites.Selected`
> and grant it on that one site.

---

## Power BI

`CareerHistory` is a SharePoint list like the others — connect natively (Get Data →
SharePoint Online List). Useful cuts: tenure by `Organisation`, the `WithinIntuita`
split (FSP delivery vs prior background), and relating to `IndustryExperience` on
`PersonId + Industry` to check declared industries have backing roles.
