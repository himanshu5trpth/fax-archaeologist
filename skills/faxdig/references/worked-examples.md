# Worked Examples — Fax Archaeologist (`/faxdig`)

## Example 1: Primary synthetic workflow (`clean_batch.json`)

```bash
python skills/faxdig/scripts/faxdig.py inspect --fixture fixtures/clean_batch.json --verbose
```

- Verifies tenant isolation and SHA-256 source record provenance.
- Builds typed KG nodes and role-labelled `QualifiedRelation` hyperedges.
- Returns explicit gate status (`draft` or `review`) with owner accountability.

## Example 2: JSON-LD dry-run export

```bash
python skills/faxdig/scripts/faxdig.py export --fixture fixtures/mixed_batch_quarantine.json --format jsonld --dry-run
```

- Emits local-context JSON-LD 1.1 (`@context` + `@graph`) validated against `ontology/shapes.ttl`.
