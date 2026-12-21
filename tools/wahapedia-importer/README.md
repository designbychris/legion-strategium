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
