# AGENTS.md — Earth Deep Time

## Project intent
Build a scientific 3D web explorer for Earth evolution from present to 250 Ma after present, with independent future tectonic scenarios, published climate data reuse, L2 scenario-based terrain, and provenance-first explanations for non-specialist studio reviewers.

## Non-negotiable scientific constraints
- Never fabricate scientific data, model outputs, citations, or coverage.
- Historical GPlates/EarthByte reconstructions are not future forecasts.
- Future trajectories must be explicit scenario data with documented assumptions.
- Missing climate data must remain unavailable; do not silently interpolate or substitute modern climate.
- Distinguish observed baseline, historical reconstruction, published simulation, scenario-based reconstruction, assumption-based data, and unavailable data.
- Every scientific layer must expose provenance and units.
- Do not claim L2 terrain is full geodynamic simulation.

## Engineering constraints
- Prefer a modular monolith.
- Frontend: React + TypeScript + Three.js.
- Backend: Python + FastAPI.
- Science/data processing: Python, pyGPlates where appropriate, Xarray, Rasterio, GeoPandas.
- Keep raw data immutable and out of Git.
- Keep processing reproducible and versioned.
- Test CRS, longitude wrapping, raster orientation, units, NoData, scenario isolation, and missing-data behavior.
- Do not add a database or microservices without a documented requirement.

## Agent workflow
1. Inspect repository and runtime before changing files.
2. Read `IMPLEMENTATION_SPEC.md`.
3. Work on Phase 0 only unless explicitly authorized to continue.
4. Before large downloads or compute-heavy operations, report estimated size, license, and resource needs.
5. Record major architectural/scientific decisions as ADRs.
6. Do not claim a task passed without running its test or clearly marking it unverified.
7. At the end of each phase, summarize changed files, commands run, test results, data provenance, and unresolved blockers.

## Phase 0 first task
Audit candidate data sources and create `docs/data-audit-report.md`. Demonstrate a modern globe using real ETOPO data if feasible. Inspect Way et al. OSF NetCDF files and report exact variables/units/coverage. Do not invent intermediate future snapshots.
