# CareCenter PostgreSQL Data

## Sources

- [National Health and Nutrition Examination Survey (NHANES)](https://www.cdc.gov/nchs/nhanes/)
  — National Center for Health Statistics
- [Harmonized NHANES 1988–2018 dataset](https://www.kaggle.com/datasets/nguyenvy/nhanes-19882018)
  — Nguyen et al.
- [Harmonized NHANES publication](https://pubmed.ncbi.nlm.nih.gov/36798185/)

The compressed SQL dump [carecenter.sql.gz](carecenter.sql.gz) contains the
loaded PostgreSQL snapshot. The raw Kaggle CSVs can be retrieved with the
script below. They are stored under `data/raw/` and kept outside Git.
Kaggle serves its current dataset version.

## Restore a database snapshot

The dump restores the public schema, survey records, and database routines.
Run the commands from the repository root. Use `psql` 18 with PostgreSQL 17
or newer and choose a new, empty database.

### Hosted PostgreSQL

Export `DATABASE_URL` in your terminal using the direct connection string for
the empty hosted database.

```bash
gzip -dc database/carecenter.sql.gz |
  psql "$DATABASE_URL" -X -v ON_ERROR_STOP=1 --single-transaction -f -
pip install -r requirements.txt
python -m scripts.check_counts
```

### Local PostgreSQL

These commands connect to the local server explicitly and prompt for the
local `postgres` password. Choose another database name if
`carecenter_restore_test` already exists.

```bash
createdb -h localhost -p 5432 -U postgres -W carecenter_restore_test &&
  gzip -dc database/carecenter.sql.gz |
  psql -h localhost -p 5432 -U postgres -W -d carecenter_restore_test \
    -X -v ON_ERROR_STOP=1 --single-transaction -f -
```

If you already have a working local connection you can use its
saved credentials. Decompress the dump first.

```bash
gzip -dc database/carecenter.sql.gz > /tmp/carecenter.sql
```

1. Create a new empty database with your local connection.
2. Right click that database and choose **Tools → Execute script**. Select
   `/tmp/carecenter.sql` and click **Start**. Use the PostgreSQL 18 client
   if DBeaver asks for a local client.
3. Open a SQL editor connected to the restored database and run the checks below.

```sql
SELECT COUNT(*) AS participants FROM public.participant;
SELECT COUNT(*) AS survey_cycles FROM public.survey_cycle;
```

## Rebuild from Raw Source

From the project root, install the Python requirements and set
`DATABASE_URL` to the intended database. The bulk load replaces the survey
tables.

```bash
pip install -r requirements.txt
python -m scripts.fetch_dataset
psql "$DATABASE_URL" -X -v ON_ERROR_STOP=1 -f database/create.sql
python -m scripts.run_pipeline --full
python -m scripts.check_counts
```

The ETL normalizes `SEQN_new`, stages the selected fields, and converts wide
chemical and weight records into rows. It runs `database/load.sql` to populate
the 14 normalized survey relations with constraints in place. Missing source
values are retained as `NULL` where permitted.

## Load the Small CSV Sample

Use a separate empty database. The synthetic CSVs in `database/sample/` let
you test keys, joins, and data changes.

```bash
psql "$DATABASE_URL" -X -v ON_ERROR_STOP=1 -f database/create.sql
psql "$DATABASE_URL" -X -f database/sample/load_sample.sql
psql "$DATABASE_URL" -X -f database/validation/project_queries.sql
psql "$DATABASE_URL" -X -f database/validation/project_transaction.sql
```

On a disposable restored full dataset, run
`database/benchmark/run_index_benchmark.sql` to capture plans before and after
the three candidate indexes. The script rolls back the index changes.
