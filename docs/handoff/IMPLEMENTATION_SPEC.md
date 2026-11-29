# Earth Deep Time — Agent CLI Implementation Handoff

**Document version:** 1.0  
**Project status:** Planning / pre-implementation  
**Product scope:** 0–250 million years after present (Ma)  
**Primary objective:** Scientific visualization first  
**Delivery:** Standalone web application  
**Rendering:** Interactive 3D globe  
**Scenario strategy:** Multiple independent future tectonic scenarios  
**Climate strategy:** Reuse published climate simulations before attempting new GCM runs  
**Terrain target:** L2 — scenario-based terrain with tectonic feature objects

---

## 0. Instructions to the coding agent

You are working on a scientific visualization project, not a deterministic prediction engine.

### Mandatory working rules

1. **Do not invent scientific data.** Never fabricate plate trajectories, elevation rasters, climate fields, model outputs, citations, or dataset coverage.
2. **Do not imply that historical plate reconstructions are future forecasts.** Existing GPlates/EarthByte reconstructions are primarily historical. Future trajectories must be represented as explicitly documented scenarios.
3. **Do not fill missing future climate snapshots with fabricated interpolation.** If data are absent, return an explicit `data_unavailable` status while still allowing supported geology layers to render.
4. **Separate source data, processed data, derived scenario data, and web assets.**
5. **Every displayed scientific layer must expose provenance:** source, version, processing method, assumptions, and data status.
6. **Do not download very large datasets or run expensive climate simulations without first reporting expected size, license, variables, and compute requirements.**
7. **Build a small vertical slice first.** The first milestone is a modern globe rendered from real elevation data, not the full product.
8. **Use modular-monolith architecture.** Do not introduce microservices for the MVP.
9. **Keep scientific processing offline/batch-oriented.** The browser should primarily render preprocessed assets.
10. **Write tests for coordinate conventions, NoData handling, units, scenario isolation, and unavailable-data behavior.**

### First response expected from the agent

Before coding, inspect the repository and environment, then produce:
- a concise implementation plan;
- a dataset acquisition plan with estimated sizes and licensing notes;
- a list of unresolved scientific assumptions;
- a proposed first vertical slice;
- any blockers.

Do not silently make major scientific assumptions. Record decisions in `docs/decisions/` as ADRs.

---

## 1. Product definition

Build a browser-based 3D Earth deep-time explorer for a studio team. The application must serve both non-specialist reviewers and technical maintainers.

### User-facing workspaces

1. **Evolution Explorer**
   - Interactive 3D globe: rotate, zoom, inspect.
   - Time slider from 0 to 250 Ma.
   - Scenario switcher (initially Amasia and Aurica).
   - Independent geology and climate layer controls.
   - Place lookup by present-day coordinates.
   - Clear indication when a layer has no data at the selected time.

2. **Scientific Explanation / Review**
   - Plain-language explanation, technical explanation, and source-level details.
   - Scenario assumptions and uncertainty notes.
   - Review comments attached to scenario version, time, and layer.
   - Distinguish scientific questions from creative/worldbuilding proposals.

3. **Data and Model Registry**
   - Dataset manifests and provenance.
   - Scenario definitions and versions.
   - Processing pipeline records.
   - Model/data status and validation results.

### Intended audiences

| Audience | Need |
|---|---|
| Studio reviewer | Understand the displayed future Earth without specialist vocabulary |
| Worldbuilding designer | Explore geographic and climatic constraints |
| Scientific reviewer | Inspect assumptions, data provenance, and limitations |
| Maintainer | Add scenarios and datasets without rewriting the renderer |

---

## 2. Scientific scope and epistemic rules

### Time range

0–250 Ma after present. Ma means million years after present.

Suggested sampling schedule (a product/data-management choice, not a claim of scientific predictability):
- 0–10 Ma: 1 Ma intervals where supported;
- 10–50 Ma: 5 Ma intervals where supported;
- 50–100 Ma: 10 Ma intervals where supported;
- 100–250 Ma: 10–25 Ma intervals where supported.

Do not create snapshots merely to satisfy this schedule. The timeline must distinguish:
- available source/model snapshots;
- scenario-defined milestones;
- unavailable intervals.

### Scenario strategy

Initial scenario identifiers:
- `amasia_v1`
- `aurica_v1`

These are alternative hypothetical futures, not mutually confirmed predictions. The system must not assume complete trajectories exist from 0 to 250 Ma. Store only documented/source-supported milestones and explicitly authored scenario assumptions.

Future scenario data must be separate from historical reconstruction datasets. Historical GPlates models may be used for historical reconstruction validation and software workflow tests, not silently extrapolated as future predictions.

### Terrain target: L2

Represent terrain as a set of separable components:
- continental base/elevation;
- collision-related mountain belts;
- subduction-related mountain belts;
- remnant/eroded orogen objects;
- mid-ocean ridges;
- trenches;
- bathymetry and seafloor-age/thermal subsidence assumptions;
- sea-level and land/sea mask assumptions.

Mountain belts should be explicit, parameterized geological objects rather than arbitrary noise textures. Each object should carry:
- identifier;
- geometry;
- formation interval;
- optional erosion/decay interval;
- tectonic origin;
- height and width parameters;
- provenance or scenario assumption.

L2 is a scenario-based terrain representation. Do not claim full geodynamic simulation.

### Climate strategy

Reuse published climate simulation outputs first. Initial priority is the Way et al. (2021) study of future supercontinent climates (Amasia/Aurica, ROCKE-3D). Inspect the OSF files and paper metadata before implementing data readers.

Climate fields to support when actually present:
- near-surface air temperature;
- precipitation;
- surface temperature;
- snow/ice cover;
- climate classification derived from appropriate monthly/seasonal temperature and precipitation data.

Do not assume every variable exists in every file. Inspect NetCDF metadata and units. Do not equate a derived Köppen-Geiger classification with a raw GCM output.

A published endpoint climate simulation is not a continuous climate time series. For unsupported times, report `data_unavailable`; do not copy modern climate zones onto future continents.

---

## 3. Dataset acquisition register

Treat these as candidate sources to verify, not as permission to download everything automatically.

| Dataset | Candidate source | Intended use | Important caveat |
|---|---|---|---|
| GPlates 2.5 GeoData | EarthByte / GPlates data portal | Historical rotations, static polygons, continent polygons, topology and reconstruction workflow validation | Primarily historical reconstructions; not a future forecast |
| ETOPO 2022 | NOAA NCEI, DOI `10.25921/fd45-gt74` | Modern land elevation and bathymetry baseline | Not future topography; inspect product version and resolution |
| Natural Earth | Natural Earth physical vectors | Lightweight land/coastline/ocean reference | Cartographic base, not tectonic truth |
| Way et al. (2021) | OSF project `4yxnk`, DOI `10.17605/OSF.IO/4YXNK`; paper DOI `10.1029/2021GC009983` | Published future-supercontinent climate experiments and scripts | Check exact files, variables, experiments, licenses, and coverage |
| Beck et al. (2023) Köppen-Geiger | Scientific Data paper DOI `10.1038/s41597-023-02549-6` and associated data | Modern climate classification baseline | Modern climatology, not future climate |
| ERA5 | Copernicus Climate Data Store | Optional modern atmospheric reference | Reanalysis, not a future forecast |
| GPlates seafloor age / ridge data | EarthByte | Optional tectonic and bathymetric context | Verify temporal coverage and license |

### Acquisition protocol

For each dataset:
1. Verify official landing page and DOI.
2. Record license and redistribution conditions.
3. Inspect archive size before download.
4. List archive contents.
5. Inspect coordinate reference system, coordinate ranges, dimensions, units, NoData/fill values, temporal coverage, and variables.
6. Record SHA-256 checksum.
7. Preserve original files read-only.
8. Create a machine-readable manifest.
9. Do not repackage/re-distribute data unless the license permits it.

The agent should produce `docs/data-audit-report.md` before relying on any source.

### Candidate source links

- GPlates / EarthByte: https://www.earthbyte.org/
- GPlates documentation: https://www.gplates.org/
- NOAA ETOPO: https://www.ncei.noaa.gov/products/etopo-global-relief-model
- Natural Earth: https://www.naturalearthdata.com/
- Way et al. OSF: https://osf.io/4yxnk/
- ERA5: https://cds.climate.copernicus.eu/
- Köppen-Geiger paper: https://doi.org/10.1038/s41597-023-02549-6

---

## 4. Coordinate and data conventions

Use and document one canonical convention throughout the application:

- Geographic CRS: WGS84 / EPSG:4326.
- Longitude convention in application APIs: -180 to +180 degrees.
- Latitude: -90 to +90 degrees.
- Elevation: metres, positive upward relative to the dataset's documented vertical reference.
- Temperature: preserve source units in storage; normalize API output to Celsius only when conversion is explicit and tested.
- Precipitation: preserve source units; API metadata must state units and temporal aggregation.
- Globe rendering: convert geographic coordinates to Earth-centred coordinates in a single tested utility.
- Raster orientation, pixel-centre convention, longitude wrapping, and NoData behavior must be tested.

Do not assume all NetCDF datasets use identical longitude conventions or latitude ordering.

---

## 5. Data processing pipeline

Use offline, reproducible Python pipelines.

### Pipeline A: source ingestion
- Fetch or import approved source archives.
- Store under `datasets/raw/`.
- Compute checksums.
- Write source manifests.
- Never mutate raw files.

### Pipeline B: validation and normalization
- Inspect CRS, dimensions, coordinate ranges, units, fill values, and temporal metadata.
- Normalize longitude conventions.
- Normalize raster orientation.
- Validate global coverage and seam behavior.
- Record transformations.

### Pipeline C: geology
- Use pyGPlates for supported historical reconstruction and geometry operations.
- Keep future scenario geometry in explicit scenario datasets/configuration.
- Generate continental polygons, plate boundaries, land/sea masks, and tectonic feature objects for each supported milestone.
- Do not extrapolate historical rotations into the future without an explicitly documented model and review.

### Pipeline D: L2 terrain
- Build terrain from documented components and assumptions.
- Keep mountain belts, trenches, ridges, bathymetry, and sea-level assumptions separate.
- Generate elevation fields only after the assumptions are explicit.
- Mark scenario-generated terrain as `scenario_based` or `assumption_based`.

### Pipeline E: climate
- Inspect Way et al. NetCDF files and scripts.
- Map only variables that actually exist.
- Preserve experiment identity (e.g. CTRL/PD/MTNS if present and confirmed).
- Reproject/resample only with recorded methods.
- Derive climate classifications only when required input variables and temporal statistics are available.
- Never fill missing future snapshots with modern climate data or invented interpolation.

### Pipeline F: web asset generation
- Generate low-resolution global preview textures.
- Generate appropriate GPU-ready textures for terrain and climate.
- Generate simplified GeoJSON/TopoJSON for vector overlays.
- Include metadata sidecars and provenance IDs.
- Use tiled/high-resolution assets only when necessary.

### Pipeline G: validation
- Modern baseline comparison against source datasets.
- Historical reconstruction sanity checks.
- Climate variable/unit sanity checks.
- Scenario isolation checks.
- Missing-data behavior checks.
- Visual seam/pole/orientation checks.

---

## 6. Application architecture

Use a modular monolith.

### Frontend
- React + TypeScript.
- Three.js for custom globe rendering.
- Timeline and scenario controls.
- Layer manager.
- Plain-language and technical explanation panels.
- Review UI.

### Backend
- Python + FastAPI.
- Scenario registry.
- Timeline/snapshot service.
- Geology service.
- Climate service.
- Layer metadata service.
- Provenance service.
- Review service.

### Scientific processing
- Python.
- pyGPlates (where compatible with the environment and license).
- Xarray.
- Rasterio.
- GeoPandas.
- NumPy/SciPy.

### Storage
- NetCDF / GeoTIFF for scientific rasters.
- GeoJSON / TopoJSON for vectors.
- Zarr only where chunked multidimensional access is beneficial.
- JSON/YAML manifests for metadata and scenarios.
- Git for code/configuration; do not commit large scientific source data.

Do not introduce a database until persistence requirements for reviews or user accounts justify it. The MVP may use versioned JSON fixtures for scenario metadata and review prototypes.

---

## 7. Proposed repository layout

```text
earth-deep-time/
├── AGENTS.md
├── README.md
├── apps/
│   ├── web/
│   │   └── src/
│   │       ├── components/{globe,timeline,layers,scenario,review}/
│   │       ├── pages/
│   │       ├── hooks/
│   │       ├── services/
│   │       └── types/
│   └── api/
│       └── app/
│           ├── api/
│           ├── services/
│           ├── models/
│           ├── repositories/
│           └── main.py
├── science/
│   ├── ingestion/
│   ├── geology/
│   ├── terrain/
│   ├── climate/
│   ├── reprojection/
│   ├── validation/
│   └── pipelines/
├── datasets/
│   ├── raw/          # ignored by Git
│   ├── processed/    # ignored or externally versioned
│   ├── derived/      # ignored or externally versioned
│   ├── web/          # ignored or externally versioned
│   └── manifests/
├── scenarios/
│   ├── amasia/
│   ├── aurica/
│   └── common/
├── schemas/
├── docs/
│   ├── science/
│   ├── architecture/
│   ├── glossary/
│   ├── review/
│   ├── decisions/
│   └── data-audit-report.md
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── data_quality/
│   └── scientific_validation/
└── docker/
```

---

## 8. API contract (MVP)

Base path: `/api/v1`

| Endpoint | Method | Purpose |
|---|---|---|
| `/scenarios` | GET | List scenarios |
| `/scenarios/{id}` | GET | Scenario metadata |
| `/timeline?scenario_id=...` | GET | Available time points and statuses |
| `/snapshot?scenario_id=...&time_ma=...` | GET | Snapshot metadata and asset references |
| `/layers` | GET | Layer definitions |
| `/climate?scenario_id=...&time_ma=...&variable=...&experiment=...` | GET | Climate asset metadata/data reference |
| `/locations/query` | POST | Query fixed coordinate or follow a tectonic block |
| `/provenance/{provenance_id}` | GET | Source and processing history |
| `/reviews` | GET/POST | Review records (may be deferred beyond MVP) |

### Snapshot behavior

A snapshot response must include:
- snapshot ID;
- scenario ID and version;
- time in Ma after present;
- per-layer status;
- asset URLs/paths where available;
- provenance references;
- assumptions;
- warnings.

Use explicit statuses such as:
- `observed_baseline`
- `historical_reconstruction`
- `published_simulation`
- `scenario_based`
- `assumption_based`
- `data_unavailable`

Do not use a generic `confidence: high/medium/low` as a substitute for provenance and data status.

### Missing data behavior

If climate is unavailable for a requested time:
- return a clear unavailable status;
- do not silently substitute another time;
- do not apply modern climate classification to the future surface;
- keep supported geology layers available.

---

## 9. Non-specialist explanation design

Each important result should have three explanation levels:

1. **Plain language:** What is shown? What does it mean?
2. **Design implications:** What geographic/climatic consequences might matter for worldbuilding?
3. **Scientific details:** Source, method, variables, assumptions, uncertainty, and limitations.

Use consistent layer status labels:
- Observational baseline
- Published simulation
- Scenario reconstruction
- Unavailable / unknown

Avoid presenting these as a single confidence score. Data resolution, model fidelity, scenario plausibility, and uncertainty are distinct concepts.

The review system should bind a comment to:
- scenario ID and version;
- time;
- layer or feature;
- optional provenance ID;
- reviewer and timestamp;
- review type (approve/question/modify/reject);
- comment text.

---

## 10. MVP acceptance criteria

The MVP is accepted only when all applicable criteria pass:

1. A 3D globe renders and supports rotate/zoom.
2. Modern land elevation and bathymetry are loaded from a real source dataset.
3. Timeline supports 0, 50, 100, 150, 200, and 250 Ma navigation.
4. Amasia and Aurica can be selected independently.
5. Scenario data are not mixed across branches.
6. Geology layers can be independently toggled.
7. Climate layers display only where published data exist.
8. Missing climate data are explicitly identified.
9. Every scientific layer exposes source and processing provenance.
10. Non-specialists can access plain-language explanations.
11. Coordinate query returns location/data coverage status.
12. Adding a new scenario does not require rewriting globe rendering.
13. Tests cover CRS, longitude wrapping, raster orientation, units, NoData, and missing-data behavior.
14. Performance is measured on a documented target machine; aim for 60 FPS and accept 30 FPS as the minimum target on the agreed baseline hardware.
15. The application does not label scenario-based future outputs as deterministic predictions.

### Explicitly out of MVP

- Running a full ROCKE-3D climate simulation.
- Full mantle convection/geodynamic simulation.
- Dynamic ice-sheet simulation.
- Precise future sea-level prediction.
- Dynamic global vegetation/ecosystem simulation.
- Real-time collaborative editing.
- Full authentication/authorization system.

---

## 11. Suggested delivery sequence

### Phase 0 — Scientific data spike (3–5 working days, subject to data size and access)
1. Inspect repository and runtime.
2. Audit ETOPO 2022 download and generate a modern elevation preview.
3. Inspect GPlates GeoData and run one historical reconstruction test.
4. Inspect Way et al. OSF files, NetCDF dimensions, variables, units, experiments, and licenses.
5. Identify actual Amasia/Aurica climate and terrain coverage.
6. Define a first EarthSnapshot fixture and render a modern globe plus one available future endpoint.
7. Produce a data audit report and blockers list.

**Phase 0 gate:** Do not claim the full 0–250 Ma scenario chain is available. Proceed only after documenting what exists and what must be authored.

### Phase 1 — 3D globe MVP
- Modern globe from real elevation/bathymetry.
- Rotate/zoom.
- Timeline shell and scenario selector.
- Layer controls.
- Explicit unavailable states.

### Phase 2 — geology and scenarios
- Historical reconstruction validation.
- Scenario registry.
- Amasia/Aurica milestone snapshots.
- L2 tectonic feature objects and terrain assets.

### Phase 3 — climate
- Published climate endpoint integration.
- Variable metadata and unit validation.
- Climate visualization and experiment selector.

### Phase 4 — review and provenance
- Explanation levels.
- Provenance inspector.
- Review comments bound to scenario/time/layer.
- MVP acceptance report.

---

## 12. Definition of done for every feature

A feature is not done merely because it renders.

It must have:
- implementation;
- automated test or documented manual test;
- source/provenance where scientific data are involved;
- error and missing-data behavior;
- user-facing explanation where needed;
- documentation;
- no unsupported scientific claims.

---

## 13. Immediate agent task

Start with **Phase 0 only**.

Do not build the complete product yet. First inspect the available environment, verify the candidate datasets and licenses, produce the data audit report, and demonstrate one real-data modern globe plus one scientifically sourced future climate endpoint if the source files support it.

At the end, report:
1. What was successfully downloaded/read.
2. Exact dataset versions, file sizes, variables, units, coordinate conventions, and licenses.
3. What future times and scenarios are actually covered.
4. What remains unavailable and must be modeled or authored.
5. A proposed next implementation step with blockers and estimated effort.
