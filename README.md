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


### Conservative option-choice normalisation (II.6A follow-up)

Each OPTIONS list entry now retains its original `text`, `source_index`, and
`tooltip_references`, with an additional `normalised` object containing
conservative structural hints:

- `entry_role`: `instruction`, `alternative`, or `unattached_entry`.
- `choice_group`: a local group identifier when an instruction explicitly
  introduces a following list of alternatives.
- `operation_hint`: `exchange`, `select`, `required_selection`, or
  `unspecified`; this is a text-pattern hint, not validated game logic.
- `cost`: a parsed numeric point value or zero for `Free`, while preserving the
  exact cost wording and whether it says `each`.
- `quantity_phrase`: the matching quantity wording, retained verbatim.
- `source_text_preserved`: confirms the source text remains available.

Against the supplied export, this pass identified 549 instruction entries,
662 entries under explicitly introduced choice groups, and 1,177 entries with
a recognisable point-cost phrase. The remaining entries stay unattached rather
than being forced into a choice group. These are extraction hints only: they
do not validate replacement compatibility, model eligibility, choice limits,
list contents, or army legality. Always use the original source wording when
reviewing or implementing a rule.

### Equipment list resolution (v0.6.0)

Tooltip payloads containing explicit `ul.dsDash.Pts` lists are now extracted as
shared equipment-list definitions. Each definition retains its source tooltip
ID, title, source URL fragment, ordered item names, listed points costs,
per-item cost wording, item tooltip references, numbered footnote markers and
verbatim restriction-note text. Datasheets also receive
`equipment_list_references`, linking only to tooltip IDs that were actually
recognised as equipment lists.

This is a source-resolution layer, not a rules engine: faction/trait notes,
model eligibility, replacement semantics and choice limits are preserved but
not evaluated. Source IDs remain the stable identity; names/slugs are labels.

## Import readiness audit (II.7.1)

The WordPress admin menu now includes **Strategium → Import Readiness**. This is
an administrator-only, read-only inventory of the nine plugin tables, the
installed schema version, each edition/release, and per-release counts for
factions, units, detachments, rules, wargear, armies and battles. A release is
marked protected when it is published or has army/battle dependencies.

This report does not delete, migrate, clone, publish, or otherwise modify data.
It is intended to be run on the live WordPress installation to inspect the
actual database before planning cleanup or importing the curated catalogue.
The repository ZIP alone cannot reveal live database row counts or confirm the
contents of the site's 2026 release; those are reported by the admin screen.

The agreed import policy is to preserve the existing published 2026 ruleset as
historical data and stage future Horus Heresy source imports into a fresh draft
release. No data cleanup is part of II.7.1.


## II.7.2 — Conservative release classification

The WordPress Import Readiness report now assigns an advisory classification to each
release using only its lifecycle status and recorded army/battle dependencies:

- `historical_published`: published releases; always preserved.
- `referenced_history`: non-published releases referenced by one or more armies or battles; preserved.
- `unreferenced_draft`: draft with no army/battle references; review only.
- `unreferenced_retired`: retired release with no army/battle references; review only.
- `manual_review`: unknown or insufficient status evidence.

No classification is a deletion instruction. `cleanup_candidate` remains false for
all outcomes. Release-level counts cannot prove that individual records are test data
or duplicates; those require a separate record-level provenance/content review.


## Import readiness: individual record audit

The administrator Import Readiness report includes a read-only record-level inventory
for factions, units, detachments, rules and wargear. It preserves record IDs,
release IDs, slugs, titles and basic data-presence evidence. Published or
army-referenced releases remain protected. Matching type/slug values across
different releases are flagged for review as possible release lineage, not
automatically treated as duplicates. No record is marked as a cleanup candidate,
and this report never modifies database records.


### Release Trash and recovery (II.7.8)

Eligible unused draft and retired releases can be moved to the Releases > Trash tab. Trash retains the release and all catalogue rows; restoring returns the release to its previous draft or retired status. Published releases, releases referenced by saved armies or battles, and the active import target are protected. Permanent deletion is available only from Trash, requires typing the exact release version, and removes the release-scoped catalogue records in a database transaction.
