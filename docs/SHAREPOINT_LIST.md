# Creating the SharePoint list(s) by hand

Use this if you'd rather create the list in the SharePoint UI than run
`scripts/create_lists.py` (e.g. if app-only list creation is restricted in your tenant).
Create these on the **same site as the Skills Matrix**
(`https://intuitaconsulting.sharepoint.com/sites/SkillsMatrix`).

The internal column names must match exactly — the backend reads/writes these names. In
the SharePoint UI the *display name* is what you type; SharePoint derives the internal
name from it. To be safe, **create each column with the display name shown, with no
spaces**, so the internal name matches (e.g. type `RoleTitle`, not `Role Title`). You can
rename the display name afterwards if you want it prettier — the internal name won't
change.

---

## List 1 — `CareerHistory` (required)

**Site contents → New → List → Blank list.** Name it **CareerHistory**.

It comes with a `Title` column you can ignore (or hide). Add these columns:

| Column (type it exactly) | Column type | Notes |
|--------------------------|-------------|-------|
| `PersonId`       | Single line of text | identity slug (e.g. `drew-butchart`) |
| `PersonName`     | Single line of text | display name |
| `RoleTitle`      | Single line of text | e.g. "Principal Consultant" |
| `Organisation`   | Single line of text | employer / client — the tie to Industry Experience |
| `Industry`       | Single line of text | aligns to IndustryExperience.Industry |
| `EngagementType` | Choice | choices: Permanent; Contract; Client engagement; Secondment; Education; Other |
| `WithinIntuita`  | Yes/No (boolean) | FSP engagement vs prior employer |
| `StartDate`      | Single line of text | "YYYY-MM" (kept as text) |
| `EndDate`        | Single line of text | "YYYY-MM" or blank when current |
| `IsCurrent`      | Yes/No (boolean) | |
| `Summary`        | Multiple lines of text | plain text |
| `SkillsUsed`     | Multiple lines of text | plain text |
| `Source`         | Choice | choices: curated; app |
| `IsActive`       | Yes/No (boolean) | default **Yes** — soft-delete flag |
| `UpdatedAt`      | Date and time | include time |

Tips:
- For the two Yes/No columns, set a **default** (`IsActive` → Yes). The app sets these
  explicitly on write, but a sensible default avoids surprises if you ever add a row by hand.
- "Multiple lines of text" → choose **Plain text**, not Enhanced rich text.

---

## List 2 — `CareerProfile` (optional)

Only needed if you want the editable headline + professional summary on the CV view. Skip
it and the app still works (the summary just won't save).

**New → List → Blank list.** Name it **CareerProfile**. Add:

| Column | Column type | Notes |
|--------|-------------|-------|
| `PersonId`   | Single line of text | one row per person |
| `PersonName` | Single line of text | |
| `Headline`   | Single line of text | short headline |
| `Summary`    | Multiple lines of text | plain text |
| `UpdatedAt`  | Date and time | include time |

---

## After creating them

Run the connection test to confirm the app can see everything:

```bash
cd scripts
python test_connection.py
```

You should get ticks for `People`, `IndustryExperience`, `Certifications` (read
dependencies) and a tick for `CareerHistory` (now that it exists). Then run the app
(`docs/SETUP.md` Stage 3).
