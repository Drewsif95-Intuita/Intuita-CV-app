# Data Model & Design Decisions — Internal CV

How the Career app's data is shaped and why. Pairs with `scripts/schema.py` (the
authoritative field definitions) and `docs/SETUP.md` (the runbook).

## The principle: no new architecture

A CV is just another **companion list** in the Skills Matrix family (Industry /
Certifications / Clearance): long, one row per item, soft-delete via `IsActive`, `Source`
provenance, `UpdatedAt`, keyed on `PersonId`. So this app reuses the proven infra
verbatim — `graph_runtime.py`, `token_validation.py`, `env_loader.py` — and the same
identity/visibility model in `backend/main.py`. It adds one new list and a handful of
endpoints; nothing else is new.

## Lists

This app **reads** three lists that already live on the Skills Matrix site:
- `People` — identity resolution + visibility scope (self / lead / slt).
- `IndustryExperience` — powers the company linkage and the CV view's industry coverage.
- `Certifications` — the CV view's certifications section.

It **writes** its own:

### CareerHistory (core, new)
One row per person per position/engagement. Add and edit are supported; **remove is soft**
— it sets `IsActive = False` and keeps the row, so removal looks immediate while history
is preserved. App-written rows carry `Source = app`.

Dates (`StartDate`, `EndDate`) are stored as **text** in `YYYY-MM`, the same decision made
for `Certifications.DateAchieved`: tolerant of partial/odd values, still sorts lexically
for reverse-chronological ordering, and pairs with an `IsCurrent` flag for the "Present"
case. Derive typed dates in Power BI if you need date maths.

### CareerProfile (optional, new)
One row per person holding a CV `Headline` + `Summary`. Split out as its own tiny list so
the per-person summary doesn't distort the per-row CareerHistory shape, and so it's easy
to drop if unwanted. The app degrades gracefully if the list doesn't exist.

## The linkage to the skills matrix

`IndustryExperience` already holds, per person, rows of `(Industry, Companies)` — and
`Companies` is slash/comma/semicolon delimited in the source (e.g. `Barclays/Barclaycard`,
`MWH Treatment/Anglian Water`). The CV doesn't duplicate that:

1. **Suggestions.** `GET /api/industry/companies` parses a person's active
   `IndustryExperience.Companies` into distinct `{company, industry}` pairs. The
   Add-experience form's **Organisation** field is a datalist of those companies.
2. **Auto-fill.** Choosing a known company carries its `Industry` into the CV row, so a
   position is anchored to an industry the person already declared.
3. **Write-back (opt-in, not silent).** Typing an organisation that isn't in Industry
   Experience yet reveals a checkbox to add it there too on save. That write reuses the
   `POST /api/industry` endpoint (self-only, `Source = app`) — mirroring the Skills
   Matrix's own industry endpoint. It's explicit so a typo can't quietly seed the
   industry list.

## Identity, visibility, safe writes

Identical to the Skills Matrix (the code is copied, not reimplemented):
- Identity is matched from the verified sign-in token: email, then email local-part, then
  name slug. Users never touch SharePoint; the app holds app-only access and filters every
  read to the user's scope.
- `self` sees/edits only their own CV; `lead` additionally sees their team (read-only);
  `slt` sees everyone (read-only). A `data steward` can manage anyone's CV via
  `/api/admin/people/{id}/career`.
- Companion removes are soft; the Graph layer surfaces 412 (concurrent edit) as a clear
  "reload and retry" rather than overwriting.

## Accepted risks

| Risk | Nature | Mitigation in place |
|------|--------|--------------------|
| Self-reported CV enters reporting unverified | Trusted-on-submit, like Certifications | `Source` distinguishes app vs curated; soft-delete retains history |
| CV ↔ Industry can drift | Two lists describe overlapping facts | Org suggestions + auto-fill align them at entry; opt-in write-back closes the gap; never written silently |
| Free-text `Organisation` | A client name can be typed many ways | Suggestions nudge toward the existing spelling; a later reconciliation pass can normalise |
| Text dates | No strict validation | Tolerant by design (matches Certifications); derive typed dates in Power BI |
| Cross-app writes to shared lists | The opt-in write-back writes to `IndustryExperience`, owned by the Skills Matrix | Same site + same Graph perms; self-only; `Source = app` marks provenance |
| Shared Entra app | One registration serves both apps | Simpler for internal use; switch to a dedicated registration if you want independent secrets/audit |
