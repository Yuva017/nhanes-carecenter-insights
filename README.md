# CareCenter Insights

Relational database for the NHANES 1988-2018 health and nutrition survey:
Python ETL into PostgreSQL, SQL analytics, and a live dashboard powered by FastAPI on Render.

## Architecture (layered)

```text
data/raw/*.csv            NHANES source CSVs (Kaggle) in local
        |
        v
src/jobs/       extract -> transform -> load (pandas + SQLAlchemy)
        |
        v
PostgreSQL (14 relations) schema in database/create.sql, bulk load in database/load.sql
        |
        v
src/api.py                  PostgreSQL aggregates over /api/charts/{dataset}
        |
        v
public/                     Chart.js dashboard (Render or GitHub Pages)
```

## Layers

1. **Extract** (`src/jobs/extract.py`): reads each NHANES CSV module into pandas DataFrames.
2. **Transform** (`src/jobs/transform.py`): harmonizes identifiers (SEQN_new), pivots wide
   chemical/weight columns into long records, maps dictionary codes, preserves NULLs.
3. **Load** (`src/jobs/load.py`): stages raw rows, then executes `database/load.sql` to populate
   the 14 final relations with keys and constraints enforced.
4. **Database** (`database/create.sql`): 14 relations in BCNF with PK/FK rules (RESTRICT on reference tables, CASCADE on participant children).
5. **Analytics** (`src/analytics/export.py`): runs analytics queries against
   PostgreSQL and exports JSON files into `public/data/`.
6. **Presentation** (`public/index.html`, `public/scripts/dashboard.js`,
   `public/styles/`): interactive Chart.js dashboard with separate behavior and
   stylesheets.

## Quick start

Use the [database restore guide](database/README.md#restore-a-database-snapshot)
to load the included SQL dump into local or hosted PostgreSQL.

To build the database from the source CSVs then start with the setup below.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set `DATABASE_URL` in `.env` before running the import.

```bash
export DATABASE_URL="$(sed -n 's/^DATABASE_URL=//p' .env)"
python -m scripts.fetch_dataset
psql "$DATABASE_URL" -f database/create.sql
python -m scripts.run_pipeline
python -m scripts.check_counts
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```

The default pipeline configuration reads up to 25 rows per source module
for a quick sample. To load the whole records for all 11 supported
survey periods, run:

```bash
python -m scripts.run_pipeline --full
python -m scripts.check_counts
```

## SQL layout and Python entry points

- `database/create.sql` creates the application tables. The Python ETL in
  `src/jobs/load.py` executes `database/load.sql` after staging the source data.
- `database/sql/dashboard/` contains one query per dashboard export and loaded by
  `python -m src.analytics.export`.
- `database/sql/participants/` contains participant lookups, CRUD examples,
  and participant routines. `database/sql/medications/` contains the validated
  medication insert operation and its trigger.
- `database/indexes.sql` contains candidate application indexes.
- `database/validation/` groups SQL checks by schema, query, transaction,
  normalization, concurrency, and performance operations. The
  `run_validation.sql` entry point checks the existing survey schema from one
  PostgreSQL session.

## SQL verification

Run the project schema examples against a disposable database with the CareCenter
schema and data loaded:

```bash
psql "$DATABASE_URL" -X -f database/validation/project_queries.sql
psql "$DATABASE_URL" -X -f database/validation/project_transaction.sql
psql "$DATABASE_URL" -X -f database/benchmark/run_index_benchmark.sql
```

See [database/README.md](database/README.md) for the sample data and full import
instructions. The transaction example deliberately causes PostgreSQL errors to
demonstrate rollback. The benchmark creates and drops its own indexes.

## Live dashboard and database operations

Run the web backend against your loaded CareCenter PostgreSQL database:

```bash
python -m uvicorn src.api:app --host 0.0.0.0 --port "${PORT:-8000}"
```

The dashboard requests `GET /api/charts/{dataset}`. The Render backend
runs the corresponding SQL under `database/sql/dashboard/` against
PostgreSQL and sends the results as JSON. Chart values describe the loaded
records. On Render and during local development the
dashboard uses the same origin as the API.

The collapsible **SQL activity** pane groups server captured statements by
dashboard request. It includes failed statements and rollbacks from the
medication review. Entries are kept in the current page
and bound parameter values are excluded. The dashboard requests the trace
with `?include_sql=true` regular API responses keep their existing shape.

Use `python -m src.analytics.export` to create optional JSON snapshots.
The live dashboard does not read the exported files.

Open **Database validation** from the dashboard header to run checks on the
loaded CareCenter tables. The medication check rolls back its test writes.
The index comparison measures the same queries with index scans disabled and
with normal planner settings.

The **Participant CRUD** buttons commit changes to the sample
`CARE_DEMO_CRUD` row in `public.participant` and its demographic profile.
In Prisma Studio, open the `public` schema and filter by that participant ID.
Use **Delete participant** and **Verify cascade** to verify.

## GitHub Actions

Add `DATABASE_URL` as a repository Actions secret. Add `KAGGLE_API_TOKEN` too
if Kaggle requires authentication to download the dataset.

Both workflows are to be manually triggered from the Actions tab:

1. **Load NHANES database** downloads the Kaggle CSV files and loads all 11
   survey periods into PostgreSQL. The loader replaces the normalized table contents, so use the intended database URL.
2. **Refresh dashboard data** runs the aggregate queries, validates the JSON
   files, and deploys the updated `public/` directory to GitHub Pages.

## License

MIT for the code. NHANES data belongs to its original providers (NCHS / Kaggle).
