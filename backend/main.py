"""
backend/main.py — Internal CV / Career API.

Built on the SAME model as the Skills Matrix API:
  - App-only Graph auth (the app calls Graph as ITSELF; users never touch SharePoint).
  - Each request carries the user's verified sign-in token; the backend resolves them
    in the EXISTING `People` list, computes a VISIBILITY SCOPE (self / lead / slt), and
    filters every read to it.
  - Writes are identity-bound (self only). A data steward can manage others.
  - Companion rows use SOFT DELETE (IsActive=false) and carry Source + UpdatedAt.

This app runs against the SAME SharePoint site as the Skills Matrix so it can:
  - resolve identity from the shared `People` list,
  - read `IndustryExperience` (to power the company linkage + the CV view),
  - read `Certifications` (for the CV view),
and it WRITES to a new list, `CareerHistory` (plus an optional `CareerProfile`).

Env vars: TENANT_ID, CLIENT_ID, CLIENT_SECRET, SP_HOSTNAME, SP_SITE_PATH
"""
import os, re, time, datetime as dt
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from graph_runtime import GraphRuntime, GraphError, ConcurrencyError

app = FastAPI(title="Internal CV API")
HOST = os.environ.get("SP_HOSTNAME", "")
SITE_PATH = os.environ.get("SP_SITE_PATH", "")
_G = GraphRuntime()

ENGAGEMENT_TYPES = ["Permanent", "Contract", "Client engagement", "Secondment", "Education", "Other"]


# ----------------------------------------------------------------- site/list ids
_SITE = {"id": None}
def site_id():
    if _SITE["id"] is None:
        _SITE["id"] = _G.get(f"/sites/{HOST}:{SITE_PATH}")["id"]
    return _SITE["id"]

_LISTS = {}
def list_id(name):
    if name not in _LISTS:
        data = _G.get(f"/sites/{site_id()}/lists?$filter=displayName eq '{name}'")
        vals = data.get("value", [])
        if not vals:
            raise HTTPException(500, f"List {name} not found — was it created? (run scripts/create_lists.py)")
        _LISTS[name] = vals[0]["id"]
    return _LISTS[name]

def sp_items(list_name, filt=None):
    url = f"/sites/{site_id()}/lists/{list_id(list_name)}/items?$top=200&$expand=fields"
    if filt:
        url += f"&$filter={filt}"
    return _G.paged(url)

def sp_add(list_name, fields):
    return _G.post(f"/sites/{site_id()}/lists/{list_id(list_name)}/items", json={"fields": fields})

def sp_patch(list_name, item_id, fields):
    return _G.patch(f"/sites/{site_id()}/lists/{list_id(list_name)}/items/{item_id}/fields", json=fields)

def sp_get(list_name, item_id):
    return _G.get(f"/sites/{site_id()}/lists/{list_id(list_name)}/items/{item_id}?$expand=fields")


# ----------------------------------------------------------------- People cache (shared list)
_PEOPLE = {"by_email": {}, "by_slug": {}, "rows": [], "loaded": False, "loaded_at": 0}
PEOPLE_CACHE_SECONDS = 300

def truthy(value):
    if value is True:
        return True
    if value is None:
        return False
    return str(value).strip().lower() in ("true", "1", "yes", "y")

def slugify(name): return re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")

def odata_value(value): return str(value or "").replace("'", "''")

def now_iso(): return dt.datetime.now(dt.timezone.utc).isoformat()

def load_people(force=False):
    if _PEOPLE["loaded"] and not force and time.time() - _PEOPLE["loaded_at"] < PEOPLE_CACHE_SECONDS:
        return
    rows = []
    for it in sp_items("People"):
        f = it["fields"]
        rows.append({
            "name": f.get("CanonicalName"),
            "slug": f.get("NameSlug") or slugify(f.get("CanonicalName", "")),
            "email": (f.get("Email") or "").lower() or None,
            "emailLocal": (f.get("EmailLocal") or "").lower() or None,
            "team": f.get("Team"),
            "businessArea": f.get("BusinessArea") or f.get("Team"),
            "company": f.get("Company"),
            "contractor": f.get("Contractor"),
            "location": f.get("Location"),
            "role": f.get("Role", "self"),
            "leadsTeam": f.get("LeadsTeam"),
            "include": bool(f.get("Include", True)),
            "isDataSteward": truthy(f.get("IsDataSteward", False)),
        })
    _PEOPLE["rows"] = rows
    _PEOPLE["by_email"] = {r["email"]: r for r in rows if r["email"]}
    _PEOPLE["by_slug"] = {r["slug"]: r for r in rows if r["slug"]}
    _PEOPLE["loaded"] = True
    _PEOPLE["loaded_at"] = time.time()


def resolve_person(claims):
    """Match the signed-in identity to a People row: email, then local-part, then slug."""
    load_people()
    email = (claims.get("preferred_username") or claims.get("upn") or claims.get("email") or "").lower()
    name = claims.get("name") or ""
    if email and email in _PEOPLE["by_email"]:
        return _PEOPLE["by_email"][email]
    if email:
        local = email.split("@")[0]
        for r in _PEOPLE["rows"]:
            if r["emailLocal"] and r["emailLocal"] == local:
                return r
    if name and slugify(name) in _PEOPLE["by_slug"]:
        return _PEOPLE["by_slug"][slugify(name)]
    return None


def visibility_scope(person):
    """Return (mode, predicate) for whose PersonIds this user may READ."""
    role = person["role"]; me = person["slug"]
    if role == "slt":
        return "all", (lambda pid, team=None: True)
    if role == "lead" and person.get("leadsTeam"):
        team = person["leadsTeam"]
        members = {r["slug"] for r in _PEOPLE["rows"] if r["team"] == team}
        members.add(me)
        return "team", (lambda pid, t=None: pid in members)
    return "self", (lambda pid, t=None: pid == me)


# ----------------------------------------------------------------- identity dep
from token_validation import validate as validate_token, TokenError

async def current_user(authorization: str = Header(None)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token")
    try:
        claims = validate_token(authorization.split(" ", 1)[1])
    except TokenError as e:
        raise HTTPException(401, str(e))
    except Exception:
        raise HTTPException(401, "Invalid token")
    person = resolve_person(claims)
    if not person:
        raise HTTPException(404, "We couldn't find your record")
    mode, pred = visibility_scope(person)
    return {"name": person["name"], "email": person["email"], "person_id": person["slug"],
            "role": person["role"], "team": person.get("team"), "businessArea": person.get("businessArea"),
            "company": person.get("company"), "contractor": person.get("contractor"),
            "location": person.get("location"), "isDataSteward": person.get("isDataSteward", False),
            "leadsTeam": person.get("leadsTeam"), "scope_mode": mode, "_can_see": pred}


def require_can_see(user, person_id):
    if not user["_can_see"](person_id):
        raise HTTPException(403, "Outside your visibility scope")

def person_by_id(person_id):
    load_people()
    person = _PEOPLE["by_slug"].get(person_id)
    if not person:
        raise HTTPException(404, "Person not found")
    return person

def require_data_steward(user):
    if not user.get("isDataSteward"):
        raise HTTPException(403, "Data steward access required")


# ----------------------------------------------------------------- shared row helpers
def _active(list_name, pid):
    return [{"id": it["id"], **it["fields"]}
            for it in sp_items(list_name, filt=f"fields/PersonId eq '{pid}' and fields/IsActive eq 1")]

def _own_or_403(list_name, item_id, user):
    it = sp_get(list_name, item_id)
    if it["fields"].get("PersonId") != user["person_id"]:
        raise HTTPException(403, "You can only modify your own records")
    return it

def _item_for_person_or_404(list_name, item_id, person_id):
    it = sp_get(list_name, item_id)
    if it["fields"].get("PersonId") != person_id:
        raise HTTPException(404, "Record not found for that person")
    return it


# ----------------------------------------------------------------- models
class CareerRow(BaseModel):
    roleTitle: str
    organisation: str
    industry: str | None = None
    engagementType: str | None = None
    withinIntuita: bool = False
    startDate: str | None = None     # "YYYY-MM" — text (source dates inconsistent)
    endDate: str | None = None
    isCurrent: bool = False
    summary: str | None = None
    skillsUsed: str | None = None

class IndustryRow(BaseModel):
    industry: str; companies: str | None = None; years: float | None = None
    projects: int | None = None; withinIntuita: bool = False

class ProfileRow(BaseModel):
    headline: str | None = None
    summary: str | None = None


# ----------------------------------------------------------------- field builders
def _career_fields(row, person, source=None, include_nulls=False):
    role = (row.roleTitle or "").strip()
    org = (row.organisation or "").strip()
    if not role or not org:
        raise HTTPException(400, "Role title and organisation are required")
    fields = {
        "RoleTitle": role,
        "Organisation": org,
        "Industry": (row.industry or "").strip(),
        "EngagementType": (row.engagementType or "").strip(),
        "WithinIntuita": row.withinIntuita,
        "StartDate": (row.startDate or "").strip(),
        "EndDate": "" if row.isCurrent else (row.endDate or "").strip(),
        "IsCurrent": row.isCurrent,
        "Summary": row.summary or "",
        "SkillsUsed": row.skillsUsed or "",
        "UpdatedAt": now_iso(),
    }
    if source:
        fields.update({"PersonId": person["slug"], "PersonName": person["name"],
                       "Source": source, "IsActive": True})
    if include_nulls:
        return fields
    return {k: v for k, v in fields.items() if v is not None}


def _industry_fields(row, person, source=None, include_nulls=False):
    industry = (row.industry or "").strip()
    if not industry:
        raise HTTPException(400, "Industry is required")
    fields = {
        "Industry": industry,
        "Companies": row.companies or "",
        "Years": row.years,
        "Projects": row.projects,
        "WithinIntuita": row.withinIntuita,
        "UpdatedAt": now_iso(),
    }
    if source:
        fields.update({"PersonId": person["slug"], "PersonName": person["name"],
                       "Source": source, "IsActive": True})
    if include_nulls:
        return fields
    return {k: v for k, v in fields.items() if v is not None}


def _known_companies(pid):
    """The linkage to the skills matrix: distinct {company, industry} pairs parsed from
    this person's active IndustryExperience rows (Companies is slash/comma/semicolon
    delimited in the source, e.g. 'Barclays/Barclaycard')."""
    out, seen = [], set()
    for r in _active("IndustryExperience", pid):
        for co in re.split(r"[/,;]", r.get("Companies") or ""):
            co = co.strip()
            if not co:
                continue
            key = co.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append({"company": co, "industry": r.get("Industry")})
    out.sort(key=lambda c: c["company"].lower())
    return out


# ----------------------------------------------------------------- identity / config
@app.get("/api/me")
def me(user=Depends(current_user)):
    pid = user["person_id"]
    return {"name": user["name"], "team": user["team"], "personId": pid,
            "role": user["role"], "scopeMode": user["scope_mode"], "leadsTeam": user["leadsTeam"],
            "businessArea": user.get("businessArea"), "company": user.get("company"),
            "contractor": user.get("contractor"), "location": user.get("location"),
            "isDataSteward": user.get("isDataSteward", False),
            "positions": len(_active("CareerHistory", pid)),
            "industries": len(_active("IndustryExperience", pid)),
            "certifications": len(_active("Certifications", pid))}


@app.get("/api/config")
def config():
    client_id = os.environ.get("CLIENT_ID", "")
    tenant_id = os.environ.get("TENANT_ID", "")
    return {
        "clientId": client_id,
        "tenantId": tenant_id,
        "apiScope": os.environ.get("API_SCOPE") or (f"api://{client_id}/access_as_user" if client_id else ""),
    }


@app.get("/api/team")
def team(user=Depends(current_user)):
    if user["scope_mode"] == "self":
        return {"mode": "self", "people": []}
    load_people()
    out = [{"personId": r["slug"], "name": r["name"], "team": r["team"],
            "businessArea": r.get("businessArea"), "company": r.get("company"),
            "contractor": r.get("contractor"), "location": r.get("location"), "role": r["role"]}
           for r in _PEOPLE["rows"]
           if r["include"] and user["_can_see"](r["slug"]) and r["slug"] != user["person_id"]]
    out.sort(key=lambda p: p["name"])
    return {"mode": user["scope_mode"], "people": out}


# ----------------------------------------------------------------- career (self read/write)
@app.get("/api/career")
def get_career(personId: str | None = None, user=Depends(current_user)):
    pid = personId or user["person_id"]; require_can_see(user, pid)
    return _active("CareerHistory", pid)

@app.post("/api/career")
def add_career(row: CareerRow, user=Depends(current_user)):
    return sp_add("CareerHistory", _career_fields(row, person_by_id(user["person_id"]), source="app"))

@app.patch("/api/career/{item_id}")
def edit_career(item_id: str, row: CareerRow, user=Depends(current_user)):
    _own_or_403("CareerHistory", item_id, user)
    return sp_patch("CareerHistory", item_id,
                    _career_fields(row, person_by_id(user["person_id"]), include_nulls=True))

@app.delete("/api/career/{item_id}")
def del_career(item_id: str, user=Depends(current_user)):
    _own_or_403("CareerHistory", item_id, user)
    sp_patch("CareerHistory", item_id, {"IsActive": False, "UpdatedAt": now_iso()})
    return {"softDeleted": item_id}


# ----------------------------------------------------------------- industry (read + linkage + opt-in write-back)
@app.get("/api/industry")
def get_industry(personId: str | None = None, user=Depends(current_user)):
    pid = personId or user["person_id"]; require_can_see(user, pid)
    return _active("IndustryExperience", pid)

@app.get("/api/industry/companies")
def industry_companies(personId: str | None = None, user=Depends(current_user)):
    pid = personId or user["person_id"]; require_can_see(user, pid)
    return _known_companies(pid)

@app.post("/api/industry")
def add_industry(row: IndustryRow, user=Depends(current_user)):
    # Optional write-back so a company typed against a new industry stays in step with
    # the skills matrix. Self only; mirrors the Skills Matrix /api/industry endpoint.
    return sp_add("IndustryExperience", _industry_fields(row, person_by_id(user["person_id"]), source="app"))


# ----------------------------------------------------------------- certifications (read, for the CV view)
@app.get("/api/certifications")
def get_certs(personId: str | None = None, user=Depends(current_user)):
    pid = personId or user["person_id"]; require_can_see(user, pid)
    return _active("Certifications", pid)


# ----------------------------------------------------------------- profile headline/summary (optional list)
@app.get("/api/profile")
def get_profile(personId: str | None = None, user=Depends(current_user)):
    pid = personId or user["person_id"]; require_can_see(user, pid)
    try:
        rows = list(sp_items("CareerProfile", filt=f"fields/PersonId eq '{pid}'"))
    except HTTPException:
        return {"headline": "", "summary": ""}   # optional list not created — degrade gracefully
    if not rows:
        return {"headline": "", "summary": ""}
    f = rows[0]["fields"]
    return {"headline": f.get("Headline", ""), "summary": f.get("Summary", "")}

@app.put("/api/profile")
def put_profile(row: ProfileRow, user=Depends(current_user)):
    pid = user["person_id"]
    fields = {"PersonId": pid, "PersonName": user["name"],
              "Headline": (row.headline or "").strip(), "Summary": (row.summary or "").strip(),
              "UpdatedAt": now_iso()}
    existing = list(sp_items("CareerProfile", filt=f"fields/PersonId eq '{pid}'"))
    if existing:
        return sp_patch("CareerProfile", existing[0]["id"], fields)
    return sp_add("CareerProfile", fields)


# ----------------------------------------------------------------- data steward (manage others)
@app.get("/api/admin/people")
def admin_people(user=Depends(current_user)):
    require_data_steward(user); load_people()
    out = [{"personId": r["slug"], "name": r["name"], "team": r["team"],
            "businessArea": r.get("businessArea")} for r in _PEOPLE["rows"] if r["include"]]
    out.sort(key=lambda p: ((p.get("businessArea") or ""), (p.get("name") or "")))
    return out

@app.get("/api/admin/people/{person_id}/career")
def admin_person_career(person_id: str, user=Depends(current_user)):
    require_data_steward(user); person_by_id(person_id)
    return _active("CareerHistory", person_id)

@app.post("/api/admin/people/{person_id}/career")
def admin_add_person_career(person_id: str, row: CareerRow, user=Depends(current_user)):
    require_data_steward(user); target = person_by_id(person_id)
    return sp_add("CareerHistory", _career_fields(row, target, source="app"))

@app.patch("/api/admin/people/{person_id}/career/{item_id}")
def admin_edit_person_career(person_id: str, item_id: str, row: CareerRow, user=Depends(current_user)):
    require_data_steward(user); target = person_by_id(person_id)
    _item_for_person_or_404("CareerHistory", item_id, person_id)
    return sp_patch("CareerHistory", item_id, _career_fields(row, target, include_nulls=True))

@app.delete("/api/admin/people/{person_id}/career/{item_id}")
def admin_delete_person_career(person_id: str, item_id: str, user=Depends(current_user)):
    require_data_steward(user); person_by_id(person_id)
    _item_for_person_or_404("CareerHistory", item_id, person_id)
    sp_patch("CareerHistory", item_id, {"IsActive": False, "UpdatedAt": now_iso()})
    return {"softDeleted": item_id}


# ----------------------------------------------------------------- errors + static
@app.exception_handler(ConcurrencyError)
def _conc(_, exc): return JSONResponse(status_code=409, content={"message": str(exc)})
@app.exception_handler(PermissionError)
def _perm(_, exc): return JSONResponse(status_code=403, content={"message": str(exc)})

_static = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.isdir(_static):
    app.mount("/", StaticFiles(directory=_static, html=True), name="static")
