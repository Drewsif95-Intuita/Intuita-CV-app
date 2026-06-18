#!/usr/bin/env python3
"""
create_lists.py — one-time: create the SharePoint lists with their columns.

Run AFTER you have:
  - created a SharePoint site (e.g. /sites/SkillsMatrix)
  - registered the Entra app and set the env vars (see docs/SETUP.md)
  - granted Sites.Manage.All (or Sites.ReadWrite.All) + admin consent

Usage:
  export TENANT_ID=... CLIENT_ID=... CLIENT_SECRET=...
  export SP_HOSTNAME=contoso.sharepoint.com SP_SITE_PATH=/sites/SkillsMatrix
  python create_lists.py

Idempotent: skips a list if it already exists.
"""
import os, sys
from graph_client import Graph, get_app_token
from schema import LISTS

# Map our type names -> Graph column definition fragments
def column_def(internal, display, ctype, extra):
    base = {"name": internal, "displayName": display}
    if extra.get("indexed"):
        base["indexed"] = True
    if ctype == "text":
        base["text"] = {}
    elif ctype == "note":
        base["text"] = {"allowMultipleLines": True, "textType": "plain"}
    elif ctype == "number":
        base["number"] = {"decimalPlaces": str(extra.get("decimalPlaces", 0))} \
            if "decimalPlaces" in extra else {}
    elif ctype == "boolean":
        base["boolean"] = {}
    elif ctype == "dateTime":
        base["dateTime"] = {"format": "dateTime"}
    elif ctype == "choice":
        base["choice"] = {"choices": extra["choices"], "displayAs": "dropDownMenu"}
    else:
        raise ValueError(f"unknown type {ctype}")
    return base


def main():
    token = get_app_token()
    g = Graph(token)
    site_id = g.get_site_id(os.environ["SP_HOSTNAME"], os.environ["SP_SITE_PATH"])
    print(f"Site resolved: {site_id}\n")

    for list_name, spec in LISTS.items():
        existing = g.list_exists(site_id, list_name)
        if existing:
            print(f"• {list_name:22} already exists ({existing}) — skipping")
            continue

        columns = [column_def(*c) for c in spec["columns"]]
        body = {
            "displayName": list_name,
            "description": spec["description"],
            "list": {"template": "genericList"},
            "columns": columns,
        }
        created = g.post(f"/sites/{site_id}/lists", json=body)
        print(f"✓ {list_name:22} created ({created['id']}) with {len(columns)} columns")

    print("\nAll lists ready. Next: run the app and sign in.")


if __name__ == "__main__":
    try:
        main()
    except KeyError as e:
        sys.exit(f"Missing env var: {e}. See docs/SETUP.md")
