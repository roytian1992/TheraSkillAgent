# Knowledge Indexes and Simulation Resources

## Knowledge path

A knowledge JSONL file or knowledge package is source material. **Build searchable version** in the workbench turns that source into a candidate Index using keyword retrieval or BGE-M3 hybrid retrieval. The candidate then needs verification, behavior comparison, and activation. Build never replaces the active version automatically.

The `Index` shown by the home-page readiness check is therefore the searchable knowledge index. It is neither the raw knowledge file nor a simulation package.

## Simulation path

Simulation has two related capabilities.

1. The Simulation Console can construct one patient/training scenario or generate a batch of scenarios from course goals. Generated drafts receive quality checks and human review before they can become a course or be used for training.
2. A curated scenario package can be installed as an independent simulation resource. It contains `scenarios/scenario_registry.jsonl` plus patient, case, and other scenario assets. Installing it does not create a knowledge Index or replace the knowledge library.

## Meaning in this audit

This audit used an isolated `HERMES_HOME` without a pre-installed general knowledge Index or simulation scenario package, so readiness reported both resources as unavailable. That only describes the test directory. It does not mean that Build or scenario generation is missing. The RC3 Support Assistant resource was configured separately through `THERASKILL_V8_DIR`, so Support Assistant could still operate independently.

