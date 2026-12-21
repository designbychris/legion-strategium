#!/usr/bin/env python3
"""Produce a structural quality audit for a parser JSON export."""
from __future__ import annotations
import argparse, collections, json
from pathlib import Path
from typing import Any


def duplicates(values: list[str]) -> dict[str, int]:
    counts = collections.Counter(v for v in values if v)
    return dict(sorted((k, n) for k, n in counts.items() if n > 1))


def build_audit(data: dict[str, Any]) -> dict[str, Any]:
    datasheets = data.get("datasheets", [])
    tooltips = data.get("tooltips", [])
    profiles = [p for d in datasheets for p in d.get("model_profiles", [])]
    weapon_tables = [w for d in datasheets for w in d.get("weapon_profiles", [])]
    tooltip_ids = {t.get("source_id") for t in tooltips}
    # Datasheet markup references tooltip IDs using #tooltip_contentNNNNN.
    referenced_ids = {
        str(ref).lstrip("#")
        for d in datasheets
        for ref in d.get("tooltip_references", [])
        if __import__("re").fullmatch(r"tooltip_content\d+", str(ref).lstrip("#"))
    }
    missing_refs = sorted(referenced_ids - tooltip_ids)
    role_counts = collections.Counter(d.get("battlefield_role") or "(missing)" for d in datasheets)
    weapon_kind_counts = collections.Counter(w.get("kind", "unknown") for w in weapon_tables)
    profile_type_counts = collections.Counter(p.get("profile_type", "infantry") for p in profiles)
    option_entries = [e for d in datasheets for b in d.get("option_blocks", []) for e in b.get("entries", [])]
    option_roles = collections.Counter(e.get("normalised", {}).get("entry_role", "not_normalised") for e in option_entries)
    equipment_lists = data.get("equipment_lists", [])
    equipment_identities = data.get("equipment_identities", [])
    list_ids = {item.get("source_id") for item in equipment_lists}
    referenced_list_ids = {ref.get("source_id") for d in datasheets for ref in d.get("equipment_list_references", [])}
    identity_review = data.get("equipment_identity_review", {})
    identity_review_summary = identity_review.get("summary", {})
    datasheet_warnings = [
        {"name": d.get("name", ""), "source_id": d.get("source_id", ""), "warnings": d.get("warnings", [])}
        for d in datasheets if d.get("warnings")
    ]
    return {
        "audit_version": "1.0.0",
        "source": data.get("source", {}),
        "counts": {
            "datasheets": len(datasheets),
            "datasheets_with_profiles": sum(bool(d.get("model_profiles")) for d in datasheets),
            "model_profile_entries": len(profiles),
            "profile_types": dict(sorted(profile_type_counts.items())),
            "weapon_profile_tables": len(weapon_tables),
            "weapon_items": sum(len(w.get("items", [])) for w in weapon_tables),
            "weapon_table_types": dict(sorted(weapon_kind_counts.items())),
            "tooltips": len(tooltips),
            "datasheet_tooltip_references": len(referenced_ids),
            "unresolved_tooltip_references": len(missing_refs),
            "option_entries": len(option_entries),
            "option_entry_roles": dict(sorted(option_roles.items())),
            "option_entries_with_costs": sum(bool(e.get("normalised", {}).get("cost")) for e in option_entries),
            "equipment_lists": len(equipment_lists),
            "equipment_list_entries": sum(len(item.get("entries", [])) for item in equipment_lists),
            "datasheets_referencing_equipment_lists": sum(bool(d.get("equipment_list_references")) for d in datasheets),
            "resolved_equipment_list_references": len(referenced_list_ids),
            "unresolved_equipment_list_references": len(referenced_list_ids - list_ids),
            "canonical_equipment_identities": len(equipment_identities),
            "equipment_appearances": sum(x.get("appearance_count", 0) for x in equipment_identities),
            "identities_with_multiple_appearances": sum(x.get("appearance_count", 0) > 1 for x in equipment_identities),
            "identities_with_multiple_source_types": sum(len(x.get("source_types", [])) > 1 for x in equipment_identities),
            "identities_with_multiple_profiles": sum(len(x.get("profiles", [])) > 1 for x in equipment_identities),
            "identity_review_items": identity_review_summary.get("total_review_items", 0),
            "identity_profile_conflicts": identity_review_summary.get("profile_conflicts", 0),
            "identity_tooltip_conflicts": identity_review_summary.get("tooltip_identity_conflicts", 0),
            "identity_cross_kind_collisions": identity_review_summary.get("cross_kind_name_collisions", 0),
            "identity_cost_conflicts": identity_review_summary.get("equipment_list_cost_conflicts", 0),
        },
        "duplicates": {
            "datasheet_names": duplicates([d.get("name", "") for d in datasheets]),
            "datasheet_slugs": duplicates([d.get("slug", "") for d in datasheets]),
            "datasheet_source_ids": duplicates([d.get("source_id", "") for d in datasheets]),
            "tooltip_names": duplicates([t.get("name", "") for t in tooltips]),
            "tooltip_slugs": duplicates([t.get("slug", "") for t in tooltips]),
            "tooltip_source_ids": duplicates([t.get("source_id", "") for t in tooltips]),
        },
        "battlefield_roles": dict(sorted(role_counts.items())),
        "equipment_identity_review": identity_review,
        "missing_tooltip_references": missing_refs,
        "datasheet_warnings": datasheet_warnings,
        "review_notes": [
            "Repeated tooltip names can be legitimate when the source reuses generic labels such as Ranged Weapon or Filter; retain source IDs as identity.",
            "Unresolved tooltip references should be reviewed before normalisation; they are not silently discarded.",
            "The extraction audit checks structure and references, not the correctness of game rules or points values.",
            "Option roles, choice groups, operations, quantities and costs are conservative text-derived hints; original source wording remains authoritative.",
            "Equipment-list references are resolved only through exact source tooltip IDs. List costs and footnotes are preserved as source evidence, not validated army-builder rules.",
            "Canonical equipment identities use conservative exact label normalisation; ranged and melee weapon names remain separate, and all source appearances are retained for review.",
            "Identity conflict findings are review flags, not automatic merge/split decisions. Different list costs can be context-dependent; profile conflicts compare the same named mode only.",

        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True, type=Path, help="JSON produced by parse.py")
    ap.add_argument("--out", required=True, type=Path, help="Audit JSON output")
    args = ap.parse_args()
    if not args.input.is_file(): ap.error(f"input file not found: {args.input}")
    audit = build_audit(json.loads(args.input.read_text(encoding="utf-8")))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(audit["counts"], indent=2))
    print(f"Duplicate groups: {sum(len(v) for v in audit['duplicates'].values())}")
    print(f"Datasheet warnings: {len(audit['datasheet_warnings'])}")
    print(f"Wrote {args.out}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
