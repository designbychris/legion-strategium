#!/usr/bin/env python3
"""Extract a reviewable, loss-minimising JSON dataset from Wahapedia HTML exports.

This is a source parser only: it does not write to WordPress or create LS records.
Requires Python 3.9+ and beautifulsoup4.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any
from bs4 import BeautifulSoup, Tag

VERSION = "0.6.0"
SOURCE_URL = "https://wahapedia.ru/heresy3/factions/legiones-astartes/"
PROFILE_KEYS = ["movement", "weapon_skill", "ballistic_skill", "strength", "toughness", "wounds", "initiative", "attacks", "leadership", "cool", "willpower", "intelligence", "save", "invulnerable_save"]
PROFILE_LABELS = {"M":"movement", "WS":"weapon_skill", "BS":"ballistic_skill", "S":"strength", "T":"toughness", "W":"wounds", "I":"initiative", "A":"attacks", "LD":"leadership", "CL":"cool", "WP":"willpower", "IN":"intelligence", "SAV":"save", "INV":"invulnerable_save"}

def clean(node: Any) -> str:
    if node is None: return ""
    if isinstance(node, str): return re.sub(r"\s+", " ", node).strip()
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()

def slugify(value: str) -> str:
    value = value.casefold().replace("’", "").replace("'", "")
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "unnamed"

def cells(row: Tag) -> list[str]:
    return [clean(c) for c in row.find_all(["th", "td"], recursive=False)]

def parse_profiles(table: Tag) -> list[dict[str, Any]]:
    rows = [cells(r) for r in table.find_all("tr")]
    rows = [r for r in rows if r]
    header = None
    for row in rows:
        if "M" in row and "WS" in row and "BS" in row:
            header = row
            break
    if not header:
        # Vehicle and emplacement profiles use a different characteristic set.
        vehicle_header = next((r for r in rows if all(k in r for k in ("M", "BS", "Front", "Side", "Rear", "HP"))), None)
        if not vehicle_header:
            return []
        keys = ["movement" if x == "M" else "ballistic_skill" if x == "BS" else
                "front_armour" if x == "Front" else "side_armour" if x == "Side" else
                "rear_armour" if x == "Rear" else "hull_points" if x == "HP" else None
                for x in vehicle_header]
        profiles = []
        data_rows = rows[rows.index(vehicle_header)+1:]
        i = 0
        while i < len(data_rows):
            row = data_rows[i]
            if not row:
                i += 1
                continue
            name = row[0]
            if len(row) == 1 and i + 1 < len(data_rows) and data_rows[i+1][0] == name:
                values = data_rows[i+1][1:]
                i += 2
            else:
                values = row[1:]
                i += 1
            stats = {k: v for k, v in zip(keys, values) if k and v}
            if name and stats:
                profiles.append({"name": name, "characteristics": stats, "profile_type": "vehicle"})
        return profiles
    # The source splits the four mental characteristics into a preceding header/data row.
    keys = [PROFILE_LABELS.get(x.upper()) for x in header if x]
    profiles = []
    data_rows = rows[rows.index(header)+1:]
    i = 0
    while i < len(data_rows):
        row = data_rows[i]
        if not row: i += 1; continue
        name = row[0]
        values = row[1:]
        # The first source row can carry LD/CL/WP/IN for the same model; merge it
        # with the following row, which carries M through INV.
        if len(values) <= 4 and i + 1 < len(data_rows) and data_rows[i+1][0] == name:
            first_values = values
            second_values = data_rows[i+1][1:]
            stat_keys = [PROFILE_LABELS[k] for k in ("LD", "CL", "WP", "IN")]
            stats = {k:v for k,v in zip(stat_keys, first_values) if v}
            stats.update({k:v for k,v in zip(keys, second_values) if k and v})
            i += 2
        else:
            stats = {k:v for k,v in zip(keys, values) if k and v}
            i += 1
        if name:
            profiles.append({"name": name, "characteristics": stats})
    return profiles

def parse_weapon_table(table: Tag) -> dict[str, Any] | None:
    """Parse weapon tables, retaining parent names and named firing modes."""
    rows = [cells(r) for r in table.find_all("tr")]
    rows = [r for r in rows if r]
    if len(rows) < 3:
        return None
    kind = rows[0][0].strip()
    if kind not in ("Ranged Weapon", "Melee Weapon"):
        return None
    headers = rows[1]
    items: list[dict[str, Any]] = []
    parent_label = ""
    pending_mode = ""
    last_label = ""
    for row in rows[2:]:
        if len(row) == 1:
            label = row[0].strip()
            if not label:
                continue
            if label == last_label:
                continue
            last_label = label
            if label.startswith("- "):
                pending_mode = label[2:].strip()
            else:
                parent_label = label
                pending_mode = ""
            continue
        if len(row) < 2:
            continue
        profile_name = row[0].strip()
        if not profile_name:
            continue
        if profile_name.startswith("- "):
            mode_name = profile_name[2:].strip()
            weapon_name = parent_label or mode_name
        else:
            mode_name = pending_mode or (profile_name if parent_label and parent_label != profile_name else "")
            weapon_name = parent_label if mode_name else profile_name
        profile = {
            h.casefold().replace(" ", "_"): v
            for h, v in zip(headers[1:], row[1:]) if h and v
        }
        items.append({"name": weapon_name, "profile_name": mode_name,
                      "profile": profile, "source_row_name": profile_name})
        pending_mode = ""
        last_label = ""
        if not mode_name:
            parent_label = ""
    return {"kind": "ranged" if kind == "Ranged Weapon" else "melee",
            "headers": headers[1:], "items": items}

def parse_source_list_items(container: Tag | None) -> list[dict[str, Any]]:
    """Preserve list entries and tooltip links without interpreting game rules."""
    if container is None:
        return []
    entries: list[dict[str, Any]] = []
    for index, item in enumerate(container.select("li"), start=1):
        text = clean(item)
        if not text:
            continue
        refs = sorted({str(el.get("data-tooltip-content", "")).strip().lstrip("#")
                       for el in item.select("[data-tooltip-content]")
                       if str(el.get("data-tooltip-content", "")).strip()})
        entries.append({"source_index": index, "text": text, "tooltip_references": refs})
    return entries



def normalise_option_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add conservative structural hints to source option-list entries.

    Original wording and tooltip references remain authoritative. These hints
    organise obvious parent instructions and their listed alternatives; they do
    not attempt to evaluate army-building legality.
    """
    result: list[dict[str, Any]] = []
    active_group: int | None = None
    next_group = 0
    for entry in entries:
        text = entry.get("text", "").strip()
        lower = text.casefold()
        starts_instruction = bool(re.match(
            r"^(this model|this [\w’'-]+|any of this model|each of this model|one of this model|up to \w+|this unit|any model|each model|one model|the unit)",
            lower))
        cost_match = re.search(r"\b(Free|\+?\d[\d,]*\s+Points?)(\s+each)?\b", text, re.I)
        cost = None
        if cost_match:
            raw_cost = cost_match.group(1)
            cost = {"source_text": cost_match.group(0),
                    "value": 0 if raw_cost.casefold() == "free" else int(re.sub(r"[^0-9]", "", raw_cost)),
                    "unit": "points", "per_item": bool(cost_match.group(2))}
        if starts_instruction:
            next_group += 1
            active_group = next_group if text.rstrip().endswith((':', ';')) or re.search(r"\b(one of the following|following|one item from|one of each)\b", lower) else None
            role = "instruction"
        elif active_group is not None:
            role = "alternative"
        else:
            role = "unattached_entry"
        if re.search(r"\bexchange(?:d)?\b", lower):
            operation = "exchange"
        elif re.search(r"\bselected for it|selected for its|selected for this model|selected for this unit|selected\b", lower):
            operation = "select"
        elif re.search(r"\bmust have\b", lower):
            operation = "required_selection"
        else:
            operation = "unspecified"
        quantity = None
        quantity_match = re.search(r"\b(any|each|one|two|up to \w+|one of each|both|one pair|one item)\b", text, re.I)
        if quantity_match:
            quantity = quantity_match.group(0)
        result.append({**entry, "normalised": {
            "entry_role": role, "choice_group": active_group if role == "alternative" else None,
            "operation_hint": operation, "cost": cost,
            "quantity_phrase": quantity, "source_text_preserved": True
        }})
        # A new instruction without an explicit following list closes the prior group.
        if starts_instruction and active_group is None:
            continue
    return result


def parse_datasheet(node: Tag, index: int) -> dict[str, Any]:
    title = clean(node.select_one(".dsH2Header")) or f"Unnamed datasheet {index}"
    points_text = clean(node.select_one(".dsH2Last"))
    match = re.search(r"(\d[\d,]*)\s*Points?", points_text, re.I)
    role_node = node.select_one(".detSlot[title]")
    composition_node = node.select_one(".dsHeader")
    composition = clean(composition_node)
    composition = re.sub(r"^UNIT COMPOSITION:\s*", "", composition, flags=re.I)
    sections: dict[str, list[str]] = {}
    wargear_entries: list[dict[str, Any]] = []
    headers = node.select(".dsHeader")
    for h in headers:
        label = clean(h).rstrip(":").upper()
        if label not in {"WARGEAR", "TRAITS", "SPECIAL RULES", "TYPE", "OPTIONS"}:
            continue
        # The actual section content is the immediate following sibling. Do not
        # walk onward: the datasheet's shared tooltip/description container can
        # follow OPTIONS and contains unrelated content for the whole card.
        content_node = h.find_next_sibling()
        if content_node:
            txt = clean(content_node)
            if txt:
                sections.setdefault(label.casefold().replace(" ", "_"), []).append(txt)
            if label == "WARGEAR":
                wargear_entries.extend(parse_source_list_items(content_node))
    profile_tables = node.select("table.wTable.dsProfile")
    model_profiles = [p for table in profile_tables for p in parse_profiles(table)]
    weapon_tables = [w for t in node.select("table.wTable:not(.dsProfile)") if (w := parse_weapon_table(t))]
    options_nodes = node.select(".Columns2.dsProfile")
    options = [clean(x) for x in options_nodes if clean(x)]
    option_blocks = [{"source_index": i, "text": clean(block),
                      "entries": normalise_option_entries(parse_source_list_items(block))}
                     for i, block in enumerate(options_nodes, start=1) if clean(block)]
    tooltip_references = sorted({str(el.get("data-tooltip-content", "")).lstrip("#") for el in node.select("[data-tooltip-content]") if str(el.get("data-tooltip-content", "")).strip()})
    source_anchor = node.find_previous_sibling("a", id=True)
    source_id = str(source_anchor.get("id", "") if source_anchor else "")
    return {
        "source_id": source_id,
        "faction_source_id": str(node.get("data-f", "")),
        "slug": slugify(title), "name": title,
        "subtitle": clean(node.select_one(".dsAddName")),
        "battlefield_role": clean(role_node.get("title")) if role_node else "",
        "points": int(match.group(1).replace(",", "")) if match else None,
        "points_source_text": points_text,
        "composition_source_text": composition,
        "model_profiles": model_profiles,
        "profile_table_count": len(profile_tables),
        "tooltip_references": tooltip_references,
        "sections": {k: list(dict.fromkeys(v)) for k,v in sections.items()},
        "wargear_entries": wargear_entries,
        "weapon_profiles": weapon_tables,
        "options": options,
        "option_blocks": option_blocks,
        "source_text": clean(node),
        "warnings": (["base_points_not_parsed"] if not match else []) + (["no_model_profile_table_found"] if not profile_tables else []) + (["profile_tables_unparsed"] if profile_tables and not model_profiles else [])
    }

def parse_equipment_list(box: Tag) -> dict[str, Any] | None:
    """Extract a named equipment list from the source tooltip markup.

    Keep each list item, its tooltip identity, cost wording and footnote
    markers. Footnote prose is retained verbatim and is not converted into
    executable eligibility rules.
    """
    title_node = box.select_one(".tooltip_header")
    title = clean(title_node) if title_node else ""
    lists = box.select("ul.dsDash.Pts")
    if not title or not lists:
        return None

    entries: list[dict[str, Any]] = []
    for index, li in enumerate((li for ul in lists for li in ul.find_all("li", recursive=False)), start=1):
        item_node = li.find("span", recursive=False) or li
        linked = item_node.select_one("[data-tooltip-content]")
        name = clean(linked) if linked else clean(item_node)
        name = re.sub(r"^[-–—]\s*", "", name).strip()
        cost_node = li.find("div", recursive=False)
        cost_text = clean(cost_node)
        cost_match = re.search(r"(Free|\+?\s*[\d,]+\s*points?)(?:\s+(each))?", cost_text, re.I)
        cost = None
        if cost_match:
            raw = cost_match.group(1)
            cost = {"source_text": cost_match.group(0),
                    "value": 0 if raw.casefold() == "free" else int(re.sub(r"[^0-9]", "", raw)),
                    "unit": "points", "per_item": bool(cost_match.group(2))}
        footnote_markers = [clean(sup) for sup in li.find_all("sup") if clean(sup)]
        refs = sorted({str(el.get("data-tooltip-content", "")).strip().lstrip("#")
                       for el in li.select("[data-tooltip-content]")
                       if str(el.get("data-tooltip-content", "")).strip()})
        entries.append({"source_index": index, "name": name, "source_text": clean(li),
                        "cost": cost, "tooltip_references": refs,
                        "footnote_markers": footnote_markers})

    if not entries:
        return None

    # Footnotes follow the list markup as superscript-led text. Preserve the
    # complete tail text; structured marker-to-text matching is conservative.
    footnotes: list[dict[str, str]] = []
    for sup in box.find_all("sup"):
        marker = clean(sup)
        if not marker:
            continue
        chunks = []
        for sibling in sup.next_siblings:
            if isinstance(sibling, Tag) and sibling.name == "sup":
                break
            value = clean(sibling)
            if value:
                chunks.append(value)
        if chunks:
            footnotes.append({"marker": marker, "text": " ".join(chunks)})

    return {"name": title, "slug": slugify(title), "source_id": str(box.get("id", "")),
            "entries": entries, "footnotes": footnotes,
            "source_text": clean(box), "source_type": "tooltip_equipment_list"}


def parse_tooltips(html: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Extract the explicit tooltip payloads used by Wahapedia's datasheet UI.

    The companion export stores each payload in a span whose id starts with
    ``tooltip_content``. Some payloads contain only a short label/table, while
    others contain long rule text, links and nested formatting. Keep the full
    flattened description and separately preserve linked references.
    """
    soup = BeautifulSoup(html, "html.parser")
    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for box in soup.select('[id^="tooltip_content"]'):
        tooltip_id = str(box.get("id", "")).strip()
        if not tooltip_id or tooltip_id in seen_ids:
            continue
        seen_ids.add(tooltip_id)
        heading = box.select_one(".tooltip_header")
        title = clean(heading) if heading else ""
        # Some compact tooltips have no header; use the first meaningful bold
        # label, then the linked anchor fragment as a final fallback.
        if not title:
            first_bold = box.find(["b", "strong"])
            title = clean(first_bold) if first_bold else ""
        links = []
        for anchor in box.find_all("a", href=True):
            href = str(anchor.get("href", "")).strip()
            label = clean(anchor)
            if href:
                links.append({"text": label, "href": href})
        description = clean(box)
        if not title:
            title = tooltip_id
        equipment_list = parse_equipment_list(box)
        records.append({
            "source_id": tooltip_id,
            "name": title,
            "slug": slugify(title),
            "description": description,
            "links": links,
            "source_type": "tooltip_content",
            "equipment_list": equipment_list,
        })
    warnings = []
    if not records:
        warnings.append("no_tooltip_content_blocks_found_check_source_markup")
    return records, warnings


def equipment_identity_key(name: str, kind: str = "equipment") -> str:
    """Return a conservative identity key; preserve model/weapon mode variants separately."""
    normal = re.sub(r"[^a-z0-9]+", " ", name.casefold()).strip()
    normal = re.sub(r"\s+", " ", normal)
    return f"{kind.casefold()}::{normal}" if normal else ""


def build_equipment_identities(datasheets: list[dict[str, Any]], tooltips: list[dict[str, Any]]) -> dict[str, Any]:
    """Build canonical equipment identities from explicit source appearances.

    Exact tooltip references are retained as provenance. Name-based grouping is
    deliberately limited to exact, case/spacing/punctuation-normalised labels;
    weapon modes remain profile data under their parent weapon identity.
    """
    tooltip_by_id = {str(t.get("source_id")): t for t in tooltips if t.get("source_id")}
    candidates: list[dict[str, Any]] = []

    def add(name: str, source_type: str, source_id: str = "", datasheet: str = "",
            kind: str = "equipment", profile_name: str = "", source_text: str = "",
            profile: dict[str, Any] | None = None) -> None:
        name = re.sub(r"\s+", " ", name or "").strip()
        key = equipment_identity_key(name, kind)
        if not key:
            return
        candidates.append({"key": key, "name": name, "kind": kind,
                           "source_type": source_type, "source_id": source_id,
                           "datasheet": datasheet, "profile_name": profile_name,
                           "source_text": source_text, "profile": profile or {}})

    # List entries and datasheet equipment references provide the strongest
    # equipment-specific labels in the supplied source.
    for d in datasheets:
        ds_name = d.get("name", "")
        for entry in d.get("wargear_entries", []):
            refs = entry.get("tooltip_references", [])
            if refs:
                for ref in refs:
                    tip = tooltip_by_id.get(str(ref).lstrip("#"))
                    if tip and not tip.get("equipment_list") and tip.get("name", "").casefold() not in {"ranged weapon", "melee weapon"}:
                        add(tip.get("name", ""), "datasheet_wargear", str(ref), ds_name, source_text=entry.get("text", ""))
            else:
                add(entry.get("text", ""), "datasheet_wargear", datasheet=ds_name, source_text=entry.get("text", ""))
        for block in d.get("option_blocks", []):
            for entry in block.get("entries", []):
                refs = entry.get("tooltip_references", [])
                if refs:
                    for ref in refs:
                        tip = tooltip_by_id.get(str(ref).lstrip("#"))
                        if tip and not tip.get("equipment_list") and tip.get("name", "").casefold() not in {"ranged weapon", "melee weapon"}:
                            add(tip.get("name", ""), "datasheet_option", str(ref), ds_name, source_text=entry.get("text", ""))
        for table in d.get("weapon_profiles", []):
            for item in table.get("items", []):
                add(item.get("name", ""), "weapon_profile", datasheet=ds_name,
                    kind=table.get("kind", "weapon"), profile_name=item.get("profile_name", ""),
                    source_text=item.get("source_row_name", ""), profile=item.get("profile", {}))

    for equipment_list in []:
        pass
    # The list records are attached to tooltip records; exact child tooltip IDs
    # connect these appearances to the same canonical name where available.
    for tip in tooltips:
        listing = tip.get("equipment_list")
        if not listing:
            continue
        for entry in listing.get("entries", []):
            refs = entry.get("tooltip_references", [])
            if refs:
                for ref in refs:
                    child = tooltip_by_id.get(str(ref).lstrip("#"))
                    if child and not child.get("equipment_list") and child.get("name", "").casefold() not in {"ranged weapon", "melee weapon"}:
                        add(child.get("name", entry.get("name", "")), "equipment_list_entry", str(ref),
                            kind="equipment", source_text=entry.get("source_text", ""))
            else:
                add(entry.get("name", ""), "equipment_list_entry", datasheet="",
                    source_text=entry.get("source_text", ""))

    # Where a generic equipment appearance has the exact same label as one
    # weapon kind, attach it to that identity. If the label exists as both a
    # ranged and melee weapon, keep the generic appearance separate rather
    # than guessing which one it means.
    specific_kinds: dict[str, set[str]] = {}
    for candidate in candidates:
        if candidate["kind"] in {"ranged", "melee"}:
            label_key = re.sub(r"[^a-z0-9]+", " ", candidate["name"].casefold()).strip()
            specific_kinds.setdefault(label_key, set()).add(candidate["kind"])
    for candidate in candidates:
        if candidate["kind"] == "equipment":
            label_key = re.sub(r"[^a-z0-9]+", " ", candidate["name"].casefold()).strip()
            kinds = specific_kinds.get(label_key, set())
            if len(kinds) == 1:
                candidate["kind"] = next(iter(kinds))
                candidate["key"] = equipment_identity_key(candidate["name"], candidate["kind"])

    grouped: dict[str, list[dict[str, Any]]] = {}
    for candidate in candidates:
        grouped.setdefault(candidate["key"], []).append(candidate)

    identities: list[dict[str, Any]] = []
    for key in sorted(grouped):
        appearances = grouped[key]
        display_names = sorted({a["name"] for a in appearances}, key=lambda x: (x.casefold(), x))
        name = display_names[0]
        # Stable ID derives from the conservative key, not input order.
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]
        identities.append({
            "equipment_id": f"eq-{slugify(name)[:48]}-{digest}",
            "canonical_name": name, "identity_key": key, "kind": appearances[0]["kind"],
            "aliases": display_names,
            "appearance_count": len(appearances),
            "source_types": sorted({a["source_type"] for a in appearances}),
            "datasheets": sorted({a["datasheet"] for a in appearances if a["datasheet"]}),
            "source_tooltip_ids": sorted({a["source_id"] for a in appearances if a["source_id"]}),
            "profiles": sorted({a["profile_name"] for a in appearances if a["profile_name"]}),
            "appearances": appearances,
        })
    return {"identities": identities, "summary": {
        "canonical_equipment_identities": len(identities),
        "equipment_appearances": len(candidates),
        "identities_with_multiple_appearances": sum(x["appearance_count"] > 1 for x in identities),
        "identities_with_multiple_source_types": sum(len(x["source_types"]) > 1 for x in identities),
        "identities_with_multiple_profiles": sum(len(x["profiles"]) > 1 for x in identities),
    }}


def review_equipment_identities(datasheets: list[dict[str, Any]],
                               tooltips: list[dict[str, Any]],
                               identities: list[dict[str, Any]]) -> dict[str, Any]:
    """Identify identity collisions and conflicting source evidence without auto-merging."""
    profile_conflicts: list[dict[str, Any]] = []
    for identity in identities:
        appearances = identity.get("appearances", [])
        profiles_by_mode: dict[str, dict[str, list[dict[str, Any]]]] = {}
        for appearance in appearances:
            if appearance.get("source_type") != "weapon_profile":
                continue
            mode = appearance.get("profile_name") or "(unnamed/default)"
            signature = json.dumps(appearance.get("profile", {}), sort_keys=True, ensure_ascii=False)
            profiles_by_mode.setdefault(mode, {}).setdefault(signature, []).append(appearance)
        for mode, variants in profiles_by_mode.items():
            if len(variants) > 1:
                profile_conflicts.append({
                    "equipment_id": identity["equipment_id"],
                    "canonical_name": identity["canonical_name"],
                    "kind": identity["kind"], "profile_name": mode,
                    "variants": [{"profile": json.loads(signature),
                                  "datasheets": sorted({a.get("datasheet", "") for a in rows if a.get("datasheet")}),
                                  "source_rows": sorted({a.get("source_text", "") for a in rows if a.get("source_text")})}
                                 for signature, rows in sorted(variants.items())],
                    "severity": "review",
                })

    # A tooltip ID resolving to multiple identities indicates a bad or ambiguous
    # identity link, even if the display labels happen to be similar.
    tooltip_to_identities: dict[str, set[str]] = {}
    for identity in identities:
        for tooltip_id in identity.get("source_tooltip_ids", []):
            tooltip_to_identities.setdefault(str(tooltip_id), set()).add(identity["equipment_id"])
    tooltip_identity_conflicts = [
        {"tooltip_id": tooltip_id, "equipment_ids": sorted(ids), "severity": "high"}
        for tooltip_id, ids in sorted(tooltip_to_identities.items()) if len(ids) > 1
    ]

    # Same normalised display name in distinct kinds is intentionally not merged,
    # but should be visible to a reviewer (e.g. ranged vs melee).
    names_by_normal: dict[str, dict[str, list[str]]] = {}
    for identity in identities:
        normal = re.sub(r"[^a-z0-9]+", " ", identity.get("canonical_name", "").casefold()).strip()
        names_by_normal.setdefault(normal, {}).setdefault(identity.get("kind", "equipment"), []).append(identity["equipment_id"])
    cross_kind_collisions = [
        {"normalised_name": normal, "kinds": {kind: sorted(ids) for kind, ids in sorted(kinds.items())},
         "severity": "review"}
        for normal, kinds in sorted(names_by_normal.items()) if normal and len(kinds) > 1
    ]

    # Compare list costs only when the same explicit child tooltip ID is used.
    costs_by_tooltip: dict[str, dict[tuple[int, str, bool], list[dict[str, Any]]]] = {}
    for tooltip in tooltips:
        listing = tooltip.get("equipment_list") or {}
        for entry in listing.get("entries", []):
            cost = entry.get("cost")
            if not cost:
                continue
            for tooltip_id in entry.get("tooltip_references", []):
                key = (cost.get("value"), cost.get("unit", "points"), bool(cost.get("per_item")))
                costs_by_tooltip.setdefault(str(tooltip_id).lstrip("#"), {}).setdefault(key, []).append({
                    "list_name": listing.get("name", ""),
                    "entry_name": entry.get("name", ""),
                    "cost_source_text": cost.get("source_text", ""),
                })
    cost_conflicts = []
    for tooltip_id, variants in sorted(costs_by_tooltip.items()):
        if len(variants) > 1:
            cost_conflicts.append({
                "tooltip_id": tooltip_id,
                "variants": [{"value": key[0], "unit": key[1], "per_item": key[2], "appearances": rows}
                             for key, rows in sorted(variants.items(), key=lambda x: str(x[0]))],
                "severity": "review",
            })

    return {
        "summary": {
            "profile_conflicts": len(profile_conflicts),
            "tooltip_identity_conflicts": len(tooltip_identity_conflicts),
            "cross_kind_name_collisions": len(cross_kind_collisions),
            "equipment_list_cost_conflicts": len(cost_conflicts),
            "total_review_items": len(profile_conflicts) + len(tooltip_identity_conflicts) +
                                  len(cross_kind_collisions) + len(cost_conflicts),
        },
        "profile_conflicts": profile_conflicts,
        "tooltip_identity_conflicts": tooltip_identity_conflicts,
        "cross_kind_name_collisions": cross_kind_collisions,
        "equipment_list_cost_conflicts": cost_conflicts,
    }

def parse_files(datasheet_path: Path, tooltip_path: Path | None) -> dict[str, Any]:
    raw = datasheet_path.read_bytes()
    soup = BeautifulSoup(raw, "html.parser")
    nodes = soup.select("div.datasheet")
    datasheets = [parse_datasheet(n, i+1) for i,n in enumerate(nodes)]
    warnings = []
    if not nodes: warnings.append("no_datasheet_blocks_found")
    duplicate_slugs = sorted({d["slug"] for d in datasheets if sum(x["slug"] == d["slug"] for x in datasheets) > 1})
    if duplicate_slugs: warnings.append("duplicate_datasheet_slugs_require_disambiguation")
    tooltips: list[dict[str, Any]] = []
    if tooltip_path:
        t_raw = tooltip_path.read_bytes()
        tooltips, tw = parse_tooltips(t_raw.decode("utf-8", errors="replace"))
        warnings.extend(tw)
        tooltip_hash = hashlib.sha256(t_raw).hexdigest()
    else:
        warnings.append("tooltip_source_not_supplied")
        tooltip_hash = None

    # Resolve only explicit tooltip-ID references to parsed equipment-list
    # payloads. Never infer a list from a similar name or prose mention.
    lists_by_id = {t["source_id"]: t["equipment_list"] for t in tooltips
                   if t.get("equipment_list") and t.get("source_id")}
    for datasheet in datasheets:
        refs = [str(ref).lstrip("#") for ref in datasheet.get("tooltip_references", [])]
        datasheet["equipment_list_references"] = [
            {"source_id": ref, "name": lists_by_id[ref]["name"], "slug": lists_by_id[ref]["slug"]}
            for ref in refs if ref in lists_by_id
        ]
    resolved_list_refs = sorted({ref["source_id"] for d in datasheets
                                 for ref in d.get("equipment_list_references", [])})
    equipment_lists = [t["equipment_list"] for t in tooltips if t.get("equipment_list")]
    equipment_identity_index = build_equipment_identities(datasheets, tooltips)
    identity_review = review_equipment_identities(
        datasheets, tooltips, equipment_identity_index["identities"])
    return {
        "schema_version": "1.0.0", "parser_version": VERSION,
        "source": {"datasheets_url": SOURCE_URL, "datasheets_file": datasheet_path.name,
                   "datasheets_sha256": hashlib.sha256(raw).hexdigest(),
                   "tooltips_file": tooltip_path.name if tooltip_path else None,
                   "tooltips_sha256": tooltip_hash,
                   "note": "Extracted source material for review; not an official or endorsed export."},
        "summary": {"datasheets": len(datasheets), "datasheets_with_profiles": sum(bool(d["model_profiles"]) for d in datasheets),
                    "weapon_tables": sum(len(d["weapon_profiles"]) for d in datasheets), "tooltips": len(tooltips),
                    "datasheets_with_warnings": sum(bool(d["warnings"]) for d in datasheets),
                    "wargear_entries": sum(len(d["wargear_entries"]) for d in datasheets),
                    "datasheets_with_wargear_entries": sum(bool(d["wargear_entries"]) for d in datasheets),
                    "option_blocks": sum(len(d["option_blocks"]) for d in datasheets),
                    "option_entries": sum(len(b["entries"]) for d in datasheets for b in d["option_blocks"]),
                    "datasheets_with_option_blocks": sum(bool(d["option_blocks"]) for d in datasheets),
                    "normalised_option_instructions": sum(1 for d in datasheets for b in d["option_blocks"] for e in b["entries"] if e.get("normalised", {}).get("entry_role") == "instruction"),
                    "normalised_option_alternatives": sum(1 for d in datasheets for b in d["option_blocks"] for e in b["entries"] if e.get("normalised", {}).get("entry_role") == "alternative"),
                    "option_entries_with_costs": sum(1 for d in datasheets for b in d["option_blocks"] for e in b["entries"] if e.get("normalised", {}).get("cost")),
                    "equipment_lists": len(equipment_lists),
                    "equipment_list_entries": sum(len(x["entries"]) for x in equipment_lists),
                    "datasheets_referencing_equipment_lists": sum(bool(d.get("equipment_list_references")) for d in datasheets),
                    "resolved_equipment_list_references": len(resolved_list_refs),
                    **equipment_identity_index["summary"]},
        "equipment_lists": equipment_lists,
        "equipment_identities": equipment_identity_index["identities"],
        "equipment_identity_summary": equipment_identity_index["summary"],
        "equipment_identity_review": identity_review,
        "warnings": warnings, "datasheets": datasheets, "tooltips": tooltips
    }

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--datasheets", required=True, type=Path, help="Path to datasheets HTML/TXT export")
    ap.add_argument("--tooltips", type=Path, help="Path to datasheets-tooltips.html (optional)")
    ap.add_argument("--out", required=True, type=Path, help="Output JSON path")
    args = ap.parse_args()
    if not args.datasheets.is_file(): ap.error(f"datasheets file not found: {args.datasheets}")
    if args.tooltips and not args.tooltips.is_file(): ap.error(f"tooltips file not found: {args.tooltips}")
    result = parse_files(args.datasheets, args.tooltips)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
    print(f"Warnings: {len(result['warnings'])} global; {result['summary']['datasheets_with_warnings']} datasheets")
    print(f"Wrote {args.out}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
