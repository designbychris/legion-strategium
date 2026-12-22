#!/usr/bin/env python3
"""Create a conservative human-curation queue from the provisional Armoury catalogue.

This tool proposes review dispositions only. It never deletes, merges, renames,
or promotes source identities into WordPress records.
"""
from __future__ import annotations
import argparse, json, re
from pathlib import Path
from typing import Any

VERSION = "0.1.0"

RULE_LIKE_START = re.compile(
    r"^(?:a|an|the|this|that|when|if|while|any|each)\s+(?:model|unit|wargear|weapon|player|friendly|enemy|successful|controlling|opposing)\b",
    re.I,
)


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip(" \t\r\n.;:")


def appearance_name_candidates(record: dict[str, Any]) -> list[dict[str, str]]:
    """Collect short equipment labels explicitly present in source appearance text."""
    found: dict[str, dict[str, str]] = {}
    for appearance in record.get("source_appearances", []):
        raw_source_text = str(appearance.get("source_text", ""))
        source_text = clean(raw_source_text)
        if not source_text:
            continue
        # Only promote a whole short source label. Do not extract nouns from
        # sentences or rewrite source wording into an assumed equipment name.
        if len(source_text) > 90 or re.search(r"[.!?]\s*$", raw_source_text) or RULE_LIKE_START.search(raw_source_text):
            continue
        key = re.sub(r"[^a-z0-9]+", " ", source_text.casefold()).strip()
        if not key or key in {"none", "n a", "not applicable"}:
            continue
        found.setdefault(key, {"name": source_text, "source_type": str(appearance.get("source_type", "")),
                               "datasheet": str(appearance.get("datasheet", ""))})
    return [found[k] for k in sorted(found)]


def curate_catalogue(catalogue: dict[str, Any]) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    counts: dict[str, int] = {
        "likely_equipment_label_mismatch": 0,
        "likely_rule_or_effect_text": 0,
        "missing_source_name": 0,
        "weapon_profile_evidence_present": 0,
        "weapon_profile_evidence_missing": 0,
        "manual_identity_review": 0,
    }
    for source in catalogue.get("records", []):
        raw_name = str(source.get("canonical_name", ""))
        name = clean(raw_name)
        candidates = appearance_name_candidates(source)
        flags = list(source.get("review_flags", []))
        sentence_like = bool(len(name) > 90 or re.search(r"[.!?]\s*$", raw_name) or RULE_LIKE_START.search(raw_name))
        mismatch = bool(sentence_like and candidates)
        if mismatch:
            counts["likely_equipment_label_mismatch"] += 1
        if sentence_like:
            counts["likely_rule_or_effect_text"] += 1
        if not candidates and (not name or name.casefold() == "none"):
            counts["missing_source_name"] += 1
        if source.get("kind") in {"ranged", "melee"}:
            if source.get("weapon_profiles"):
                counts["weapon_profile_evidence_present"] += 1
            else:
                counts["weapon_profile_evidence_missing"] += 1
        # A proposal is not an automatic correction. Keep source identity and
        # all provenance unchanged, while making a candidate label visible.
        if mismatch:
            disposition = "review_equipment_name_from_source_appearance"
            proposed_name = candidates[0]["name"] if len(candidates) == 1 else ""
        elif sentence_like:
            disposition = "review_rule_or_effect_not_equipment"
            proposed_name = ""
        elif not name or name.casefold() == "none":
            disposition = "unresolved_missing_equipment_name"
            proposed_name = ""
        elif sentence_like:
            disposition = "review_rule_or_effect_not_equipment"
            proposed_name = ""
        elif "no_tooltip_identity_anchor" in flags:
            disposition = "review_missing_tooltip_anchor"
            proposed_name = name
        elif "weapon_identity_without_profile" in flags:
            disposition = "review_weapon_profile_link"
            proposed_name = name
        elif "multiple_source_name_variants" in flags:
            disposition = "review_name_variants"
            proposed_name = name
        else:
            disposition = "retain_provisional_equipment_identity"
            proposed_name = name
        if disposition != "retain_provisional_equipment_identity":
            counts["manual_identity_review"] += 1
        records.append({
            "equipment_id": source.get("equipment_id", ""),
            "canonical_name": source.get("canonical_name", ""),
            "kind": source.get("kind", "equipment"),
            "proposed_disposition": disposition,
            "proposed_name": proposed_name,
            "source_name_candidates": candidates,
            "source_review_flags": flags,
            "source_appearances": source.get("source_appearances", []),
            "source_tooltip_evidence": source.get("source_tooltip_evidence", []),
            "weapon_profiles": source.get("weapon_profiles", []),
            "equipment_list_contexts": source.get("equipment_list_contexts", []),
            "datasheet_contexts": source.get("datasheet_contexts", []),
        })
    records.sort(key=lambda x: (x["proposed_disposition"], x["kind"], x["canonical_name"].casefold(), x["equipment_id"]))
    return {
        "curation_version": VERSION,
        "status": "human_review_queue_not_database_import",
        "source_catalogue_version": catalogue.get("catalogue_version", ""),
        "source": catalogue.get("source", {}),
        "summary": {
            "catalogue_records": len(records),
            "records_by_disposition": {key: sum(r["proposed_disposition"] == key for r in records)
                                       for key in sorted({r["proposed_disposition"] for r in records})},
            **counts,
        },
        "records": records,
        "curation_policy": [
            "No identity is automatically deleted, merged, split, or promoted.",
            "Proposed names come only from complete short source appearance labels.",
            "Sentence-like tooltip titles are flagged as possible rule/effect descriptions, not silently discarded.",
            "Weapon profile evidence is taken from matched source profile rows, including unnamed/default profiles.",
            "Source appearances, tooltip evidence, profile data, and list contexts remain attached for human review.",
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    if not args.input.is_file(): ap.error(f"input file not found: {args.input}")
    result = curate_catalogue(json.loads(args.input.read_text(encoding="utf-8")))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
    print(f"Wrote {args.out}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
