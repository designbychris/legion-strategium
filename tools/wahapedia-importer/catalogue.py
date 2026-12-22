#!/usr/bin/env python3
"""Prepare a provenance-rich, review-first Armoury catalogue from parser JSON."""
from __future__ import annotations
import argparse, hashlib, json, re
from pathlib import Path
from typing import Any

VERSION = "0.2.0"

def norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").casefold()).strip()

def build_catalogue(data: dict[str, Any]) -> dict[str, Any]:
    tooltips = {str(x.get("source_id")): x for x in data.get("tooltips", []) if x.get("source_id")}
    lists = data.get("equipment_lists", [])
    list_by_item_ref: dict[str, list[dict[str, str]]] = {}
    for listing in lists:
        for entry in listing.get("entries", []):
            for ref in entry.get("tooltip_references", []):
                list_by_item_ref.setdefault(str(ref).lstrip("#"), []).append({
                    "list_name": listing.get("name", ""),
                    "list_source_id": listing.get("source_id", ""),
                    "entry_name": entry.get("name", ""),
                    "entry_source_text": entry.get("source_text", ""),
                    "cost_source_text": (entry.get("cost") or {}).get("source_text", ""),
                })

    weapon_profiles: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for ds in data.get("datasheets", []):
        for table in ds.get("weapon_profiles", []):
            for item in table.get("items", []):
                key = (table.get("kind", "weapon"), norm(item.get("name", "")))
                weapon_profiles.setdefault(key, []).append({
                    "datasheet": ds.get("name", ""),
                    "profile_name": item.get("profile_name", ""),
                    "profile": item.get("profile", {}),
                    "source_row_name": item.get("source_row_name", ""),
                })

    records = []
    for identity in data.get("equipment_identities", []):
        name = identity.get("canonical_name", "")
        kind = identity.get("kind", "equipment")
        flags = []
        profiles = weapon_profiles.get((kind, norm(name)), []) if kind in {"ranged", "melee"} else []
        # Profile evidence must be evaluated from the assembled source rows,
        # not identity["profiles"] (which contains mode labels and is empty for
        # legitimate unnamed/default profiles).
        if len(name) > 90 or re.search(r"[.!?]$", name):
            flags.append("sentence_like_or_long_identity_name")
        if not identity.get("source_tooltip_ids") and not profiles:
            flags.append("no_tooltip_identity_anchor")
        if kind in {"ranged", "melee"} and not profiles:
            flags.append("weapon_identity_without_profile")
        if len(identity.get("aliases", [])) > 1:
            flags.append("multiple_source_name_variants")
        list_contexts = []
        for ref in identity.get("source_tooltip_ids", []):
            list_contexts.extend(list_by_item_ref.get(str(ref).lstrip("#"), []))
        # Deduplicate exact list-context records while preserving deterministic order.
        seen = set(); unique_lists = []
        for item in list_contexts:
            marker = (item["list_source_id"], item["entry_source_text"], item["cost_source_text"])
            if marker not in seen:
                seen.add(marker); unique_lists.append(item)
        tooltip_evidence = []
        for ref in identity.get("source_tooltip_ids", []):
            tip = tooltips.get(str(ref).lstrip("#"))
            if tip:
                tooltip_evidence.append({"source_id": ref, "name": tip.get("name", ""),
                                         "description": tip.get("description", "")})
        records.append({
            "equipment_id": identity.get("equipment_id", ""),
            "canonical_name": name,
            "kind": kind,
            "aliases": identity.get("aliases", []),
            "review_status": "needs_review" if flags else "review_ready",
            "review_flags": flags,
            "weapon_profiles": profiles,
            "source_appearances": identity.get("appearances", []),
            "source_tooltip_evidence": tooltip_evidence,
            "equipment_list_contexts": unique_lists,
            "datasheet_contexts": identity.get("datasheets", []),
            "source_types": identity.get("source_types", []),
        })
    records.sort(key=lambda x: (x["kind"], x["canonical_name"].casefold(), x["equipment_id"]))
    review_count = sum(x["review_status"] == "needs_review" for x in records)
    return {
        "catalogue_version": VERSION,
        "source": data.get("source", {}),
        "status": "review_dataset_not_database_import",
        "summary": {
            "catalogue_records": len(records),
            "review_ready_records": len(records) - review_count,
            "records_needing_review": review_count,
            "records_with_weapon_profiles": sum(bool(x["weapon_profiles"]) for x in records),
            "records_with_equipment_list_context": sum(bool(x["equipment_list_contexts"]) for x in records),
            "records_with_source_appearances": sum(bool(x["source_appearances"]) for x in records),
        },
        "records": records,
        "review_notes": [
            "This is a review dataset, not a WordPress/database import payload.",
            "Canonical identities remain provisional; source appearances and tooltip evidence are retained.",
            "Equipment-list costs are contextual source evidence and must not be treated as universal prices.",
            "Review flags identify records needing human inspection; they do not automatically split or merge identities.",
            "Original source text is retained wherever the parser provides it.",
        ],
    }

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    if not args.input.is_file(): ap.error(f"input file not found: {args.input}")
    result = build_catalogue(json.loads(args.input.read_text(encoding="utf-8")))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
    print(f"Wrote {args.out}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
