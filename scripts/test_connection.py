#!/usr/bin/env python3
"""
test_connection.py — fast pre-flight check before creating the Career list(s).

Run this right after filling in your .env. It:
  1. confirms all required config is present
  2. acquires an app-only Graph token (proves CLIENT_ID/SECRET/TENANT_ID + consent)
  3. resolves the SharePoint site (proves SP_HOSTNAME/SP_SITE_PATH + Sites permission)
  4. checks the lists this app DEPENDS ON already exist (People, IndustryExperience,
     Certifications — owned by the Skills Matrix), and whether the new CareerHistory /
     CareerProfile lists have been created yet.

If every step shows a tick, create_lists.py will work.

Usage:
  cd scripts
  python test_connection.py
"""
import os, sys
from env_loader import load_env

load_env()

REQUIRED = ["TENANT_ID", "CLIENT_ID", "CLIENT_SECRET", "SP_HOSTNAME", "SP_SITE_PATH"]
DEPENDS_ON = ["People", "IndustryExperience", "Certifications"]   # read by this app
CREATES = ["CareerHistory", "CareerProfile"]                      # this app's own lists

def fail(msg):
    print(f"  ✗ {msg}")
    sys.exit(1)

def main():
    print("Internal CV — connection test\n")

    print("1. Checking configuration...")
    missing = [k for k in REQUIRED if not os.environ.get(k)]
    if missing:
        fail(f"missing: {', '.join(missing)}  (set them in .env or export them)")
    print(f"  ✓ TENANT_ID    = {os.environ['TENANT_ID']}")
    print(f"  ✓ CLIENT_ID    = {os.environ['CLIENT_ID']}")
    secret = os.environ["CLIENT_SECRET"]
    print(f"  ✓ CLIENT_SECRET= {'*' * 6}{secret[-4:] if len(secret) > 4 else ''}  (len {len(secret)})")
    print(f"  ✓ SP_HOSTNAME  = {os.environ['SP_HOSTNAME']}")
    print(f"  ✓ SP_SITE_PATH = {os.environ['SP_SITE_PATH']}")

    print("\n2. Acquiring app-only Graph token...")
    try:
        from graph_client import get_app_token, Graph
        token = get_app_token()
        print(f"  ✓ token acquired ({len(token)} chars)")
    except Exception as e:
        fail(f"token failed — check CLIENT_ID/SECRET/TENANT_ID and that admin consent "
             f"was granted.\n     detail: {e}")

    g = Graph(token)

    print("\n3. Resolving SharePoint site...")
    try:
        site_id = g.get_site_id(os.environ["SP_HOSTNAME"], os.environ["SP_SITE_PATH"])
        print(f"  ✓ site resolved\n    {site_id}")
    except Exception as e:
        fail(f"could not resolve site — check SP_HOSTNAME/SP_SITE_PATH, that the site "
             f"exists, and that the app has Sites permission.\n     detail: {e}")

    print("\n4. Reading lists on the site...")
    try:
        data = g.get(f"/sites/{site_id}/lists?$select=displayName")
        names = {l["displayName"] for l in data.get("value", [])}
    except Exception as e:
        fail(f"could not read lists.\n     detail: {e}")

    print("  Lists this app reads (should already exist on the Skills Matrix site):")
    missing_dep = [n for n in DEPENDS_ON if n not in names]
    for n in DEPENDS_ON:
        print(f"    {'✓' if n in names else '✗'} {n}")
    if missing_dep:
        print(f"  ! Missing dependency list(s): {', '.join(missing_dep)}.")
        print("    Point SP_SITE_PATH at the SAME site as the Skills Matrix app.")

    print("  This app's own list(s):")
    for n in CREATES:
        state = "already exists — create_lists.py will skip" if n in names else "not created yet — run create_lists.py"
        print(f"    {'✓' if n in names else '·'} {n}  ({state})")

    if missing_dep:
        sys.exit("\n✗ Fix the missing dependency lists before continuing.")
    print("\n✓ All checks passed. Next: python create_lists.py")


if __name__ == "__main__":
    main()
