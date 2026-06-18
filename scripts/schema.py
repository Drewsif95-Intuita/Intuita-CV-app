"""
SharePoint list schema for the Internal CV / Career app.

Same format as the Skills Matrix schema.py — consumed by scripts/create_lists.py,
which creates each list + columns via Microsoft Graph (idempotent: skips lists that
already exist).

This app creates TWO lists on the SAME SharePoint site as the Skills Matrix:

  1. CareerHistory  — the core new list. One row per person per position/engagement.
                      Soft-delete via IsActive. App writes here.
  2. CareerProfile  — OPTIONAL. One row per person holding a headline + professional
                      summary for the CV view. Remove it from LISTS below if you don't
                      want the editable summary; the app degrades gracefully without it.

It does NOT recreate People / IndustryExperience / Certifications — those already exist
on the Skills Matrix site and are read by this app.

Column type vocabulary (matches create_lists.py): text, note, number, boolean, dateTime, choice.
"""

# Each column: (internalName, displayName, type, extra)

LISTS = {
    # ------------------------------------------------------------------ 1 (core)
    "CareerHistory": {
        "description": "Internal CV. One row per person per position/engagement. Soft-delete via IsActive.",
        "columns": [
            ("PersonId",       "Person Id",       "text",     {}),
            ("PersonName",     "Person Name",     "text",     {}),
            ("RoleTitle",      "Role Title",      "text",     {}),
            ("Organisation",   "Organisation",    "text",     {}),   # the tie to IndustryExperience.Companies
            ("Industry",       "Industry",        "text",     {}),   # aligns to IndustryExperience.Industry
            ("EngagementType", "Engagement Type", "choice",   {"choices": ["Permanent", "Contract", "Client engagement", "Secondment", "Education", "Other"]}),
            ("WithinIntuita",  "Within Intuita",  "boolean",  {}),
            ("StartDate",      "Start Date",      "text",     {}),   # "YYYY-MM" as text (matches Certifications)
            ("EndDate",        "End Date",        "text",     {}),
            ("IsCurrent",      "Is Current",      "boolean",  {}),
            ("Summary",        "Summary",         "note",     {}),
            ("SkillsUsed",     "Skills Used",     "note",     {}),
            ("Source",         "Source",          "choice",   {"choices": ["curated", "app"]}),
            ("IsActive",       "Is Active",       "boolean",  {}),
            ("UpdatedAt",      "Updated At",      "dateTime", {}),
        ],
        "csv_map": {},
    },
    # ------------------------------------------------------------------ 2 (optional)
    "CareerProfile": {
        "description": "Optional. One row per person: CV headline + professional summary.",
        "columns": [
            ("PersonId",   "Person Id",   "text",     {"indexed": True}),
            ("PersonName", "Person Name", "text",     {}),
            ("Headline",   "Headline",    "text",     {}),
            ("Summary",    "Summary",     "note",     {}),
            ("UpdatedAt",  "Updated At",  "dateTime", {}),
        ],
        "csv_map": {},
    },
}

# No seed files — these lists start empty and are populated by people through the app.
SEED_FILES = {}
