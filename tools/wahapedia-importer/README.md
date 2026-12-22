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

### Equipment-list extraction and resolution (II.6A follow-up)

Tooltip payloads that contain named `ul.dsDash.Pts` lists are now extracted as
structured `equipment_lists`. Each list retains its tooltip source ID, name,
ordered entries, original entry text, item tooltip references, point-cost
wording and superscript footnote markers. Footnote prose is retained alongside
the list as source text; faction/trait restrictions are not converted into
validated eligibility logic.

Datasheet references are connected to equipment lists only when their explicit
`data-tooltip-content` ID exactly matches a parsed equipment-list tooltip ID.
No fuzzy name matching or inferred prose references are used. Each datasheet
receives an `equipment_list_references` array, and the top-level output includes
a deduplicated `equipment_lists` collection. The audit reports list counts,
entry counts, datasheet coverage and unresolved list IDs.

On the supplied exports, the parser identifies 10 named equipment lists with
99 entries. 181 datasheets explicitly reference one or more of those lists;
all 10 distinct list IDs referenced by datasheets resolve. This is a source
structure result, not proof that every list is universally available: costs,
footnotes and restrictions remain contextual and require later rule review.

## Equipment identity audit

The parser now emits `equipment_identities`, a conservative cross-reference layer
for equipment appearances found in datasheet WARGEAR, OPTIONS, named equipment
lists and weapon profile tables. Each identity has a deterministic `equipment_id`,
canonical display name, source appearances, tooltip IDs, datasheet names and
weapon profile names. Source appearances are never discarded.

Identity matching normalises case, whitespace and punctuation only. Ranged and
melee weapon labels remain separate. A generic equipment appearance with an exact
matching label is attached to a weapon identity only when that label resolves to
one weapon kind; if both ranged and melee forms exist, the generic appearance is
kept separate rather than guessed. Weapon firing modes remain profile names under
their parent weapon and are not treated as independent equipment identities.

These IDs are importer/audit identifiers, not yet WordPress database IDs. They
must be reviewed before being used as permanent Armoury records or enforcing
army-building eligibility. The original source wording and tooltip references
remain authoritative.

### Armoury catalogue preparation (II.6A follow-up)

`catalogue.py` builds a review-first catalogue from the parser JSON. It combines
provisional canonical identities with source appearances, tooltip evidence,
weapon profile rows, datasheet contexts and named equipment-list contexts.
Records with sentence-like/long identity labels, missing tooltip anchors,
weapon identities without profiles, or multiple source-name variants are
flagged for human review. The script never merges, splits, or discards an
identity automatically.

```bash
python catalogue.py \
  --input /path/to/legiones-astartes-extracted.json \
  --out /path/to/legiones-astartes-equipment-catalogue-review.json
```

The output explicitly declares `status: review_dataset_not_database_import`.
List costs remain contextual source evidence, not universal equipment prices.
The catalogue is not a WordPress import payload and does not change database
records or enforce army-building rules.

Run all importer tests with:

```bash
python -m unittest discover -s tests -v
```

### Armoury catalogue curation queue (II.6A follow-up)

`curation.py` creates a separate human-review queue from the provisional
catalogue. It highlights likely tooltip-title/equipment-label mismatches by
comparing sentence-like tooltip titles with short, complete labels preserved in
source appearances. It also separates likely rule/effect descriptions, missing
names, missing tooltip anchors and other review cases.

```bash
python curation.py \\
  --input /path/to/legiones-astartes-equipment-catalogue-review.json \\
  --out /path/to/legiones-astartes-equipment-curation-queue.json
```

The proposed name is only a review suggestion; the canonical identity is never
overwritten. Full source appearances, tooltip evidence, weapon profiles and list
contexts remain attached. No identity is automatically deleted, merged, split,
or promoted to WordPress. The catalogue's weapon-profile checks use the
assembled profile rows, so unnamed/default profiles count as real profile
evidence instead of being incorrectly flagged as missing.

Against the supplied exports, the corrected catalogue now contains 231
provisional identities: 217 without current catalogue-level flags and 14
requiring explicit review. The profile check attaches 166 weapon-profile
records and no longer mistakes unnamed/default weapon profiles for missing
profiles. The separate curation queue proposes 12 source-label candidates,
flags one missing tooltip anchor, and leaves one `None` identity unresolved.
These are review dispositions, not confirmed corrections; the 217 retained
records remain provisional and are not certified for database import.

## Equipment identity resolution manifest

The curation queue is intentionally separate from identity resolution. Reviewed
name decisions are stored in
`reports/equipment-identity-resolutions.json`; applying that manifest produces a
resolved review dataset without changing source IDs or original canonical names.

Run the resolver with:

```bash
python resolution.py \
  --queue reports/legiones-astartes-equipment-curation-queue.json \
  --manifest reports/equipment-identity-resolutions.json \
  --out reports/legiones-astartes-equipment-resolved-catalogue.json
```

Accepted labels require both an exact source-appearance candidate and tooltip
body evidence whose opening title matches that label. The original canonical
name and equipment ID remain intact; the accepted label is written separately
to `resolved_name`. Held decisions remain unresolved and cannot supply a name.
This output is a review artefact, not a WordPress/database import payload.

Run the importer tests with:

```bash
python -m unittest discover -s tests -v
```

## Schema mapping preview (II.7.7)

`mapping.py` creates a read-only, provenance-preserving preview of how the
extracted datasheets and resolved equipment identities fit the current
WordPress catalogue schema. It does not connect to WordPress or write records.

```bash
python mapping.py \
  --input reports/legiones-astartes-audit.json \
  --resolved reports/legiones-astartes-equipment-resolved-catalogue.json \
  --out reports/legiones-astartes-mapping-preview.json
```

Datasheets are proposed as `ls_units` records and equipment identities as
`ls_wargear` records. The common `release_id` remains null because it must be
provided by the separately validated active draft target. Unit `faction_id`
remains unresolved until an explicit source-faction-to-Strategium-faction
crosswalk exists. The preview does not guess faction relationships, promote
tooltip prose into rules, or turn option wording and points into executable
army-builder logic. Equipment identities are marked review-ready only when
the resolution manifest explicitly accepted a source-supported name; other
identities remain blocked for review.

This is a mapping review artefact, not an import payload. Factions,
detachments, rules and relationship resolution remain outstanding.
