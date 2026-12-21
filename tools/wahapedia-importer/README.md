# Wahapedia HTML source parser (II.6A)

This is a **standalone extraction tool**, not a WordPress importer. It reads the Legiones Astartes datasheets HTML export and (optionally) the companion `datasheets-tooltips.html` export, then writes a reviewable JSON document. It does not write to the WordPress database, create records, infer missing rules, or overwrite source text.

## Requirements

- Python 3.9+
- `beautifulsoup4` (`python -m pip install -r requirements.txt`)

## Run

```bash
python parse.py \
  --datasheets /path/to/data.txt \
  --tooltips /path/to/datasheets-tooltips.html \
  --out /path/to/legiones-astartes-extracted.json
```

`--tooltips` is optional while the companion file is unavailable. The output will explicitly report that omission.

## Output

- `datasheets`: source ID, name, role, points, composition text, model profiles, labelled sections, weapon profile tables, options, complete flattened source text and parser warnings.
- `tooltips`: explicit `tooltip_content` blocks, including their source IDs, full text descriptions and linked rule references.
- `source`: input filenames and SHA-256 hashes, to identify exactly which exports produced the JSON.
- `summary` and `warnings`: extraction counts and issues requiring review.

The parser intentionally preserves source strings and does not convert options into executable army-builder rules. The companion tooltip export currently uses `span#tooltip_content…` payloads; the parser extracts these directly. Some source layouts may need additional selectors as more datasheets are reviewed. A parser warning means “review this record”, not “the source is wrong”. Duplicate names are retained; slugs are provisional and must be disambiguated during normalisation (II.6B).

## Data-use note

This tool is for parsing source files supplied by the operator. Confirm the source's applicable terms and permissions before importing or redistributing extracted game content. Retain attribution and provenance in downstream records.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Extraction audit (II.6A)

After generating the extraction JSON, run the structural audit:

```bash
python audit.py --input /path/to/legiones-astartes-extracted.json \\
  --out /path/to/legiones-astartes-audit.json
```

The audit reports model-profile types, weapon-table and weapon-item counts, battlefield-role coverage, duplicate names/slugs/source IDs, and unresolved tooltip references. Duplicate tooltip names are not automatically errors: generic labels can legitimately recur, so the source tooltip ID remains the stable identity. The audit is structural and does not certify rules or points accuracy.

Vehicle and emplacement profile tables are parsed separately from infantry/model characteristic tables. Their armour and hull-point fields are retained under distinct keys rather than being forced into infantry characteristics.

### Baseline audit of the supplied exports

The audit run against the supplied Legiones Astartes exports found:

- 330 datasheets, each with at least one parsed profile.
- 469 profile entries: 428 infantry/model profiles and 41 vehicle profiles.
- 166 recognised weapon profile tables (67 ranged, 99 melee), containing 187 parsed weapon items.
- 891 tooltip payloads and 863 distinct numeric tooltip references from datasheets, with no unresolved numeric tooltip references.
- No duplicate datasheet names, datasheet slugs, datasheet anchor IDs, or tooltip source IDs.
- Seven repeated tooltip-name groups. These are retained because the source uses generic labels (including Ranged Weapon, Melee Weapon and Filter); source IDs remain unique.

The generated report is retained at `reports/legiones-astartes-audit.json`. The weapon-item count is the number of rows recognised by the current table parser, not a claim that every weapon mention across all datasheets is a standalone weapon record. Review of non-standard weapon layouts remains a normalisation-stage concern.


### Weapon profile grouping (II.6A follow-up)

Weapon table rows retain both the parent weapon name and the named profile/mode.
For example, a weapon with `- Alpha-12` and `- Epsilon-415` firing profiles is
represented as one parent weapon with two distinguishable profile entries.
`source_row_name` is retained for traceability. This is an extraction structure
only; it does not infer upgrade choices or model availability.


### Wargear and option relationship extraction (II.6A follow-up)

The parser now preserves each WARGEAR list item and each OPTIONS block/list item
as separate source records. Every entry retains its original flattened text,
source position, and any linked tooltip IDs. This gives the next normalisation
pass a reliable evidence trail for default equipment and upgrade wording without
pretending that prose has already become validated selection logic.

On the supplied export this found 1,228 WARGEAR entries across all 330
datasheets, plus 249 OPTIONS blocks containing 1,650 list entries across 249
datasheets. 1,223 WARGEAR entries and 1,514 option entries contain tooltip
references; the combined 480 distinct referenced tooltip IDs all resolve in the
supplied tooltip export. Common repeated default entries include Frag grenades
(195), Krak grenades (195), and Bolt pistol (153). Repetition is expected and
should not be deduplicated across datasheets: availability and meaning are
contextual to the datasheet/model.

Important limitation: the source text often combines several choices,
conditions, quantities, replacement clauses, and point costs in a single list
item, while other choices span multiple adjacent list items. The parser keeps
these verbatim and does not yet infer model-level ownership, mandatory versus
optional status, replacement groups, list references, or eligibility rules.
Those relationships require a separate reviewed normalisation pass.

### Model-level equipment mapping audit

The parser also derives a conservative `model_scope` annotation for each WARGEAR
and OPTIONS list entry. It matches exact model-profile labels found in the same
datasheet (ignoring the parenthesised base-size suffix). Entries with an explicit
model-name match are marked `model_specific` and include
`matched_model_profiles`. All other entries are marked
`not_explicitly_model_scoped`.

This is deliberately not a claim that unmatched equipment is shared by every
model, nor that it is automatically assigned to a particular model. Wording such
as “Any Model”, “one Veteran for every five Models”, or unit-wide default
wargear remains available in the original source text for a later rules-aware
interpretation. Where one profile label contains another (for example, “Veteran
Sergeant” and “Veteran”), the most specific matching label is retained.
