# Minimal simulation package example

The `demo/` subdirectory contains a fictional simulation resource. The ready-to-install [practice ZIP](../../resources/README.md) contains the same case.
The registry includes one small authored training scenario and its bundled
patient dossier. The dossier is fictional and intended for interface and
workflow checks. It is not a clinical case or a competence assessment.

The required entrypoint is `scenarios/scenario_registry.jsonl`; each non-empty
line is a JSON object with a non-empty `scenario_id`. Case, persona, or
language assets stay beside the registry using JSON, JSONL, YAML, Markdown, or
text. A registry-only entry can be catalogued, but it cannot open a patient
dossier until its case bundle is installed.

To practise packaging, start at the repository root with the application environment active and use a fresh workspace.

```bash
OUT="$(mktemp -d)"
theraskill-agent simulation pack \
  --source examples/simulation/demo \
  --output "$OUT/demo-simulation.zip" \
  --id demo-simulation-v1 \
  --license CC0-1.0
theraskill-agent simulation install --archive "$OUT/demo-simulation.zip"
theraskill-agent simulation list
```

This package is independent of knowledge JSONL and indexes. To add searchable
knowledge, create and install a separate package with `knowledge pack` and
`knowledge install`.
