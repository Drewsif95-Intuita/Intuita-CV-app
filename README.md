# Internal CV — Self-Service Web App

An internal CV for each person: roles and client engagements, at FSP and before. Built on
the **same architecture as the Skills Matrix** and runs against the **same SharePoint
site**, so it resolves identity from `People`, links experience to the companies already
held in `IndustryExperience`, and writes its own new `CareerHistory` list.

## Architecture
- **Auth:** Entra ID sign-in (MSAL). The app connects to SharePoint **app-only**; users
  never touch the lists. The backend resolves the signed-in user → role/scope
  (self / lead / SLT) and filters every read. Writes are self-only.
- **Store:** SharePoint Lists via Microsoft Graph. New: `CareerHistory` (+ optional
  `CareerProfile`). Read: `People`, `IndustryExperience`, `Certifications`.
- **Backend:** Python / FastAPI (`backend/main.py`), serving the static SPA.
- **Frontend:** vanilla SPA — FSP-branded, a career **Timeline** and a print-ready
  **CV view**.
- **Reporting:** Power BI connects to `CareerHistory` natively.

## The company linkage
When you add experience, the **Organisation** field suggests the companies you've already
recorded in the skills matrix (parsed from `IndustryExperience.Companies`), and selecting
one carries its industry across. A brand-new organisation can optionally be written back
to Industry Experience so the two stay in step. See `docs/DATA_MODEL.md`.

## Layout
```
app.py                 Azure entrypoint (imports backend/main.py:app)
runtime.txt            python-3.11
requirements.txt       runtime deps (Oryx installs these on Azure)
backend/               FastAPI app + reused infra (graph_runtime, token_validation, env_loader)
frontend/              the SPA (index.html, app.js, app.css, auth.js, msal-browser.min.js)
scripts/               schema.py + create_lists.py + test_connection.py (one-time setup)
docs/                  SETUP.md (runbook), DATA_MODEL.md, SHAREPOINT_LIST.md (manual list)
```

## Get started
1. `docs/SETUP.md` — reuse the Skills Matrix Entra app, create the list, run, deploy to Azure.
2. `docs/SHAREPOINT_LIST.md` — if you'd rather create the list by hand.

## Quick local run
```bash
cp .env.example .env          # add CLIENT_SECRET; other values point at the Skills Matrix app/site
cd scripts && python -m pip install -r ../backend/requirements.txt
python test_connection.py && python create_lists.py
cd .. && python -m uvicorn app:app --host 127.0.0.1 --port 8001
# open http://localhost:8001
```
