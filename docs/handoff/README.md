# Earth Deep Time — Agent Handoff

This bundle is a planning and implementation handoff for an agent CLI with code execution.

## Files
- `AGENTS.md`: mandatory agent behavior and scientific constraints.
- `IMPLEMENTATION_SPEC.md`: full product, science, data, architecture, API, workflow, and acceptance specification.
- `schemas/scenario.schema.json`: starter schema for future scenario metadata.
- `schemas/snapshot.schema.json`: starter schema for time-indexed Earth snapshots.
- `templates/dataset-manifest.yaml`: provenance manifest template.
- `templates/adr-template.md`: architecture decision record template.

## Recommended first command
Ask the agent to inspect the repository and execute **Phase 0 only** from `IMPLEMENTATION_SPEC.md`.

Do not ask it to generate fabricated 0–250 Ma data or to build the full application before the data audit is complete.
