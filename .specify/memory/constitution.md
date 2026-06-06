<!--
SYNC IMPACT REPORT
==================
Version change: [NEW] → 1.0.0
Modified principles: N/A (initial ratification)
Added sections:
  - I. Code Quality
  - II. Testing Standards
  - III. User Experience Consistency
  - IV. Performance Requirements
  - Technology Stack & Constraints
  - Development Workflow
  - Governance
Removed sections: N/A (template placeholders replaced)
Templates requiring updates:
  - .specify/templates/plan-template.md ✅ aligns with constitution gates
  - .specify/templates/spec-template.md ✅ user stories + acceptance scenarios present
  - .specify/templates/tasks-template.md ✅ phases align with workflow
Deferred TODOs: none
-->

# GPS Bus Rio de Janeiro Constitution

## Core Principles

### I. Code Quality (NON-NEGOTIABLE)

All production code MUST be clean, explicit, and maintainable by any team member without prior context.

- Functions MUST have a single, well-defined responsibility. Any function exceeding ~30 lines warrants decomposition.
- Type hints MUST be used on all public function signatures (Python 3.10+ union syntax preferred).
- No dead code, commented-out blocks, or speculative stubs may be committed to main.
- Magic numbers and raw SQL strings MUST be extracted into named constants or parameterized queries.
- Imports MUST be organized: stdlib → third-party → local, with no circular dependencies.

**Rationale**: A geospatial pipeline ingesting 55M records will be revisited, extended, and debugged
under time pressure. Readable code reduces incident response time and onboarding friction.

### II. Testing Standards (NON-NEGOTIABLE)

Tests MUST verify real behavior, not mocked behavior.

- Integration tests MUST run against the actual PostgreSQL + PostGIS database (Docker Compose stack).
  Mocking the database adapter is forbidden for pipeline logic tests.
- Every ingest path MUST have at least one integration test covering the full
  staging → `bus_tracking` flow, including geometry construction via `ST_SetSRID`.
- Unit tests are reserved for pure, side-effect-free logic (parsing, validation, coordinate
  normalization). They MUST NOT require a running database.
- Tests MUST be deterministic: no time-dependent assertions unless a fixed timestamp fixture is used.
- The test suite MUST pass from a clean `docker compose up` + `pytest` with no manual steps.
- Performance regression tests MUST assert bulk insert throughput stays above the established baseline
  (see Performance Requirements below).

**Rationale**: Mock-based tests pass while real migrations fail silently. Integration tests against
the live PostGIS stack are the authoritative signal of pipeline correctness.

### III. User Experience Consistency

All user-facing interfaces (CLI, logs, error output) MUST follow a consistent, predictable contract.

- The ingestion pipeline MUST emit structured log lines to stdout using the format:
  `[LEVEL] [component] message` (e.g., `[INFO] [processor] 12340 rows loaded`).
- Errors MUST be written to stderr; normal output to stdout. Scripts relying on this pipeline
  MUST capture errors without polluting data streams.
- Progress feedback MUST be provided for any operation expected to take longer than 5 seconds
  (e.g., batch counter, percentage, or elapsed time).
- Exit codes MUST be meaningful: `0` = success, `1` = data/validation error, `2` = infrastructure
  error (DB unreachable, Docker not running). No silent failures allowed.
- CLI argument names MUST use lowercase kebab-case (`--input-dir`, not `--inputDir` or `--input_dir`).

**Rationale**: The pipeline runs unattended in batch. Consistent exit codes and structured logs allow
monitoring scripts and cron jobs to react correctly to failures without manual inspection.

### IV. Performance Requirements

The pipeline MUST meet quantitative throughput and latency targets at all times.

- Bulk inserts MUST use PostgreSQL `COPY` via a staging table with no indexes, constraints, or triggers.
  Direct `INSERT VALUES` per-row is forbidden for pipeline loads.
- The staging → `bus_tracking` transfer step MUST construct PostGIS geometry in the same SQL
  statement (`ST_SetSRID(ST_MakePoint(lon, lat), 4326)`), avoiding post-hoc geometry updates.
- Partitioning strategy: `bus_tracking` MUST remain range-partitioned by month. Adding a partition
  MUST be a DDL-only operation with no data migration.
- Baseline throughput target: ≥ 500 000 rows/minute on the reference Docker host (4 vCPU, 8 GB RAM).
  Any change to the ingest path MUST be benchmarked and MUST NOT regress below this threshold.
- Spatial queries over `bus_tracking` MUST use the `geom` GIST index. Full-table geometry scans on
  production data are forbidden in application code.

**Rationale**: The 55M-record dataset requires throughput guarantees to remain usable within academic
and operational time constraints. Performance is a first-class correctness criterion for this project.

## Technology Stack & Constraints

- **Runtime**: Python 3.10+ (uv for dependency management)
- **Database**: PostgreSQL 16 + PostGIS 3.4 (Docker Compose, image `postgis/postgis:16-3.4`)
- **Containerization**: Docker Compose v2 — all services MUST be definable in `docker-compose.yml`
  at the project root. No Kubernetes or Swarm orchestration.
- **Geospatial SRID**: WGS 84 (`EPSG:4326`) is the canonical CRS for all stored geometries.
  Any coordinate transformation MUST be explicit and documented.
- **Data source**: Rio de Janeiro municipal open GPS dataset (JSON files in `dataset/`). Pipeline
  code MUST tolerate malformed or partially corrupt JSON without aborting the entire batch —
  invalid records are logged to stderr and skipped.
- **No ORM**: Database interactions MUST use raw SQL (psycopg2 or equivalent). ORMs are forbidden
  in the pipeline hot path.

## Development Workflow

- All work MUST be done on a feature branch derived from `main`.
- No direct commits to `main`. All merges require at least one passing test run (pytest + lint).
- Database schema changes MUST be expressed as versioned SQL migration files in `migrations/`.
  Ad-hoc `ALTER TABLE` executed by hand in production is forbidden.
- Before merging, the author MUST run `docker compose up -d && pytest` locally and confirm green.
- Benchmark results from any performance-impacting change MUST be attached to the PR description.
- Any new dependency MUST be justified in the PR description (purpose + license).

## Governance

This constitution supersedes all prior informal practices. Amendments follow these rules:

1. **MAJOR bump** (e.g., 1.x.x → 2.0.0): removal of a principle, redefinition that reverses
   existing rules, or removal of a mandatory constraint. Requires explicit rationale and a
   migration plan for existing code.
2. **MINOR bump** (e.g., 1.0.x → 1.1.0): addition of a new principle, new mandatory section,
   or material expansion of existing guidance.
3. **PATCH bump** (e.g., 1.0.0 → 1.0.1): clarifications, wording, typo fixes, non-semantic
   refinements.

All PRs touching production pipeline code MUST include a "Constitution Check" section confirming
compliance with Principles I–IV. Complexity that appears to violate a principle MUST be justified
in the PR description with a reference to the specific principle and a rationale for the exception.

The `CLAUDE.md` file at the project root references this constitution for runtime development guidance.

**Version**: 1.0.0 | **Ratified**: 2026-06-05 | **Last Amended**: 2026-06-05
