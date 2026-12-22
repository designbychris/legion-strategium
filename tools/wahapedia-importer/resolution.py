#!/usr/bin/env python3
"""Apply an explicit, provenance-preserving equipment identity resolution manifest.

The resolver never changes equipment IDs or source canonical names. Accepted
labels are exposed separately as resolved_name for downstream review/export.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from typing import Any

VERSION = "1.0.0"
ACCEPT = "accept_source_supported_name"
HOLD_DECISIONS = {"hold_missing_tooltip_anchor", "hold_missing_equipment_name"}


class ResolutionError(ValueError):
    """Raised when a resolution manifest is inconsistent with its source queue."""


def apply_resolutions(queue: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    queue_records = queue.get("records", [])
    by_id = {str(r.get("equipment_id", "")): r for r in queue_records}
    if "" in by_id or len(by_id) != len(queue_records):
        raise ResolutionError("Curation queue contains a blank or duplicate equipment_id")

    decisions: dict[str, dict[str, Any]] = {}
    for decision in manifest.get("records", []):
        equipment_id = str(decision.get("equipment_id", ""))
        if not equipment_id or equipment_id not in by_id:
            raise ResolutionError(f"Resolution references unknown equipment_id: {equipment_id!r}")
        if equipment_id in decisions:
            raise ResolutionError(f"Duplicate resolution for equipment_id: {equipment_id}")
        kind = decision.get("decision")
        if kind not in ({ACCEPT} | HOLD_DECISIONS):
            raise ResolutionError(f"Unsupported decision for {equipment_id}: {kind!r}")
        source = by_id[equipment_id]
        if kind == ACCEPT:
            name = str(decision.get("resolved_name", "")).strip()
            candidate_names = {str(x.get("name", "")).strip() for x in source.get("source_name_candidates", [])}
            if not name or name not in candidate_names:
                raise ResolutionError(f"Accepted name is not an exact source candidate for {equipment_id}")
            if not any(str(x.get("description", "")).casefold().startswith(name.casefold())
                       for x in source.get("source_tooltip_evidence", [])):
                raise ResolutionError(f"Accepted name lacks matching tooltip-title evidence for {equipment_id}")
        else:
            if str(decision.get("resolved_name", "")).strip():
                raise ResolutionError(f"Held decision must not supply a resolved_name for {equipment_id}")
        decisions[equipment_id] = decision

    records = []
    counts = {"accepted_source_supported_name": 0, "held_missing_tooltip_anchor": 0,
              "held_missing_equipment_name": 0, "unchanged_outside_manifest": 0}
    for source in queue_records:
        equipment_id = str(source["equipment_id"])
        decision = decisions.get(equipment_id)
        if decision is None:
            status = "unchanged_outside_manifest"
            resolved_name = source.get("canonical_name", "")
            reason = "No explicit resolution decision is recorded; retain the provisional source identity."
            evidence = {}
            counts[status] += 1
        elif decision["decision"] == ACCEPT:
            status = "accepted_source_supported_name"
            resolved_name = decision["resolved_name"].strip()
            reason = decision.get("reason", "")
            evidence = decision.get("evidence", {})
            counts[status] += 1
        elif decision["decision"] == "hold_missing_tooltip_anchor":
            status = "held_missing_tooltip_anchor"
            resolved_name = ""
            reason = decision.get("reason", "")
            evidence = decision.get("evidence", {})
            counts[status] += 1
        else:
            status = "held_missing_equipment_name"
            resolved_name = ""
            reason = decision.get("reason", "")
            evidence = decision.get("evidence", {})
            counts[status] += 1
        records.append({
            **source,
            "resolution_status": status,
            "resolved_name": resolved_name,
            "resolution_reason": reason,
            "resolution_evidence": evidence,
        })

    return {
        "resolution_version": VERSION,
        "status": "resolved_review_catalogue_not_database_import",
        "source_curation_version": queue.get("curation_version", ""),
        "manifest_version": manifest.get("manifest_version", ""),
        "summary": {"catalogue_records": len(records), "manifest_decisions": len(decisions), **counts},
        "records": records,
        "resolution_policy": manifest.get("policy", []),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    for path in (args.queue, args.manifest):
        if not path.is_file():
            parser.error(f"input file not found: {path}")
    result = apply_resolutions(json.loads(args.queue.read_text(encoding="utf-8")),
                               json.loads(args.manifest.read_text(encoding="utf-8")))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
