r"""Attach (or detach) the L10 policy tags to the columns of g08_warehouse.

Terraform creates the taxonomy and the tags (infra/terraform/governance.tf);
this script puts them on table columns, because the tables belong to the L04
SQL, not to Terraform. It uses only `bq`, so it runs in google/cloud-sdk:slim
(PowerShell, from the repository root):

  docker run --rm `
    -v "$env:APPDATA/gcloud:/gcloud-ro:ro" -v "${PWD}/infra/policy_tags:/pt:ro" `
    -e PII_TAG="<terraform output -raw policy_tag_pii_identifier>" `
    -e FREE_TEXT_TAG="<terraform output -raw policy_tag_unclassified>" `
    --entrypoint bash google/cloud-sdk:slim `
    -c 'cp -r /gcloud-ro /tmp/gcloud && export CLOUDSDK_CONFIG=/tmp/gcloud && PY=$(find / -path /proc -prune -o -name python3 \( -type f -o -type l \) -print 2>/dev/null | grep /bin/ | head -1) && $PY /pt/apply_policy_tags.py apply'

Recent google/cloud-sdk:slim images have no python3 on the PATH (only the
interpreter bundled with the SDK), hence the `find`; the single quotes stop
PowerShell from reading $(...) itself.

`plan` (the default) prints what would change and changes nothing.
`remove` takes the tags off again (the rollback).

Why these columns: docs/governance.md, section 1. Every column of
g08_warehouse that holds a person's identifier or customer free text, in the
base tables AND in the L04 copies made from them: tagging `orders` but not
`orders_month` would leave the same buyer_id readable one table away.
"""

import json
import os
import subprocess
import sys
import tempfile

PROJECT = "data-engineering-i1"
DATASET = "g08_warehouse"

# table -> {column: env var holding the tag resource name}
COLUMNS = {
    "orders": {"buyer_id": "PII_TAG"},
    "orders_month": {"buyer_id": "PII_TAG"},
    "review": {"buyer_id": "PII_TAG", "r_desc": "FREE_TEXT_TAG", "title": "FREE_TEXT_TAG"},
    "review_by_rating": {"buyer_id": "PII_TAG", "r_desc": "FREE_TEXT_TAG", "title": "FREE_TEXT_TAG"},
}


def bq(*args: str) -> str:
    result = subprocess.run(["bq", "--project_id", PROJECT, *args], capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"bq {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout


def main() -> None:
    action = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if action not in {"plan", "apply", "remove"}:
        sys.exit("usage: apply_policy_tags.py [plan|apply|remove]")
    tags = {name: os.environ.get(name, "") for name in ("PII_TAG", "FREE_TEXT_TAG")}
    if action != "remove" and not all(tags.values()):
        sys.exit("PII_TAG and FREE_TEXT_TAG must be set (terraform output -raw ...)")

    for table, columns in COLUMNS.items():
        ref = f"{PROJECT}:{DATASET}.{table}"
        schema = json.loads(bq("show", "--schema", "--format=prettyjson", ref))
        changed = []
        for field in schema:
            if field["name"] not in columns:
                continue
            wanted = [] if action == "remove" else [tags[columns[field["name"]]]]
            current = field.get("policyTags", {}).get("names", [])
            if current != wanted:
                changed.append(f"{field['name']}: {current or '-'} -> {wanted or '-'}")
                if wanted:
                    field["policyTags"] = {"names": wanted}
                else:
                    # An empty list is how BigQuery removes a column's tag.
                    field["policyTags"] = {"names": []}
        missing = set(columns) - {f["name"] for f in schema}
        if missing:
            sys.exit(f"{ref}: column(s) not found: {', '.join(sorted(missing))}")
        print(f"{ref}: " + ("; ".join(changed) if changed else "nothing to change"))
        if changed and action != "plan":
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                json.dump(schema, f)
            bq("update", ref, f.name)
            print("  updated")


if __name__ == "__main__":
    main()
