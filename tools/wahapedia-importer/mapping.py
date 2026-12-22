#!/usr/bin/env python3
"""Build a read-only mapping preview from Wahapedia extraction to LS catalogue tables."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
from typing import Any

VERSION = "0.1.0"

def _hash(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def _record(table: str, source_type: str, source_id: str, slug: str, title: str,
            data: dict[str, Any], status: str, blockers: list[str]) -> dict[str, Any]:
    return {"target_table": f"ls_{table}", "source_type": source_type, "source_id": str(source_id),
            "target_fields": {"release_id": None, "slug": slug, "title": title, "data": data},
            "review_status": status, "blockers": blockers, "source_payload_sha256": _hash(data)}

def build_mapping_preview(source: dict[str, Any], resolved: dict[str, Any]) -> dict[str, Any]:
    """Map source structures to schema-shaped proposals; never write to a database."""
    records: list[dict[str, Any]] = []
    datasheets = source.get("datasheets", [])
    for ds in datasheets:
        source_id, slug, title = (str(ds.get(k, "") or "").strip() for k in ("source_id", "slug", "name"))
        blockers = []
        if not source_id: blockers.append("missing_source_datasheet_id")
        if not slug: blockers.append("missing_datasheet_slug")
        if not title: blockers.append("missing_datasheet_name")
        faction_source_id = ds.get("faction_source_id")
        blockers.append("missing_faction_source_id" if faction_source_id in (None, "") else "faction_crosswalk_not_defined")
        payload = {"source": {"provider": "wahapedia_html_export", "datasheet_id": source_id,
                              "faction_source_id": faction_source_id},
                   "subtitle": ds.get("subtitle", ""), "battlefield_role": ds.get("battlefield_role", ""),
                   "points": ds.get("points"), "points_source_text": ds.get("points_source_text", ""),
                   "composition_source_text": ds.get("composition_source_text", ""),
                   "model_profiles": ds.get("model_profiles", []), "weapon_profiles": ds.get("weapon_profiles", []),
                   "wargear_entries": ds.get("wargear_entries", []), "options": ds.get("options", []),
                   "option_blocks": ds.get("option_blocks", []),
                   "equipment_list_references": ds.get("equipment_list_references", []),
                   "tooltip_references": ds.get("tooltip_references", []), "sections": ds.get("sections", []),
                   "source_text": ds.get("source_text", ""), "source_warnings": ds.get("warnings", [])}
        records.append(_record("units", "datasheet", source_id, slug, title, payload,
                               "blocked" if blockers else "review_required", blockers))

    equipment = resolved.get("records", [])
    for item in equipment:
        source_id = str(item.get("equipment_id", "") or "").strip()
        name = str(item.get("resolved_name") or item.get("canonical_name") or "").strip()
        resolution_status = str(item.get("resolution_status", "unresolved"))
        blockers = []
        if not source_id: blockers.append("missing_equipment_identity")
        if not name: blockers.append("missing_equipment_name")
        if resolution_status != "accepted_source_supported_name":
            blockers.append("name_not_explicitly_accepted_by_resolution_manifest")
        payload = {"source": {"provider": "wahapedia_html_export", "equipment_id": source_id,
                              "resolution_status": resolution_status, "resolution_reason": item.get("resolution_reason", "")},
                   "kind": item.get("kind", "equipment"), "aliases": item.get("source_name_candidates", []),
                   "weapon_profiles": item.get("weapon_profiles", []), "source_appearances": item.get("source_appearances", []),
                   "source_tooltip_evidence": item.get("source_tooltip_evidence", []),
                   "equipment_list_contexts": item.get("equipment_list_contexts", []),
                   "datasheet_contexts": item.get("datasheet_contexts", []),
                   "resolution_evidence": item.get("resolution_evidence", [])}
        records.append(_record("wargear", "equipment_identity", source_id, source_id, name, payload,
                               "blocked" if blockers else "review_ready", blockers))

    summary = {"source_datasheets": len(datasheets), "unit_mapping_records": len(datasheets),
               "equipment_identities": len(equipment), "wargear_mapping_records": len(equipment),
               "review_ready": sum(r["review_status"] == "review_ready" for r in records),
               "review_required": sum(r["review_status"] == "review_required" for r in records),
               "blocked": sum(r["review_status"] == "blocked" for r in records),
               "faction_crosswalk_required": len(datasheets), "detachments_mapped": 0, "rules_mapped": 0}
    return {"mapping_version": VERSION, "status": "read_only_mapping_preview_not_import_payload",
            "source": source.get("source", {}), "source_status": source.get("status", "extraction_dataset"),
            "target_schema": {"tables": ["ls_units", "ls_wargear"],
                              "common_fields": ["release_id", "slug", "title", "data"],
                              "unit_extra_field": "faction_id", "database_ids_assigned": False},
            "summary": summary,
            "field_mapping": {"datasheet.source_id": "ls_units.data.source.datasheet_id",
                              "datasheet.slug": "ls_units.slug", "datasheet.name": "ls_units.title",
                              "datasheet source content and profiles": "ls_units.data",
                              "datasheet.faction_source_id": "requires explicit source-to-LS faction crosswalk; not mapped to faction_id",
                              "equipment_identity.equipment_id": "ls_wargear.slug (provisional source identity)",
                              "equipment_identity.resolved_name/canonical_name": "ls_wargear.title",
                              "equipment evidence and profiles": "ls_wargear.data",
                              "release_id": "must come from separately validated active draft target"},
            "records": records,
            "unmapped": {"factions": "No source faction-to-LS faction crosswalk is established.",
                         "detachments": "No explicit source detachment dataset is supplied to this mapping pass.",
                         "rules": "Tooltip text remains evidence; it is not promoted to rules without classification and review.",
                         "relationships": "Unit faction_id and catalogue foreign-key relationships remain unresolved."},
            "safety": ["Read-only mapping preview, not a WordPress import payload.",
                       "No database writes, release changes, or ID allocation occur.",
                       "No release_id or faction_id is guessed or assigned.",
                       "Source text and provenance are retained in each proposed data payload.",
                       "Only equipment names explicitly accepted by the resolution manifest are marked review_ready.",
                       "Points, options, and eligibility prose are not converted into executable army-builder rules."]}

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--resolved", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    for path in (args.input, args.resolved):
        if not path.is_file(): ap.error(f"input file not found: {path}")
    result = build_mapping_preview(json.loads(args.input.read_text(encoding="utf-8")),
                                   json.loads(args.resolved.read_text(encoding="utf-8")))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2)); print(f"Wrote {args.out}")
    return 0

if __name__ == "__main__": raise SystemExit(main())
