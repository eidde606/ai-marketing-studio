# Continuous integration

GitHub Actions runs independent `Backend` and `Frontend` jobs for pushes and
pull requests targeting `develop` or `main`. CI uses Python 3.14, Node.js 24,
and PostgreSQL 16; the repository does not currently declare runtime versions
in Python or Node package metadata. PostgreSQL tests use the repository's
disposable-cluster fixture and do not connect to a configured application
database. The workflow supplies no provider, billing, Supabase, or production
credentials and does not deploy.

## Run the checks locally

From the repository root, install the backend runtime and development tools:

```bash
python3 -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
```

Run backend lint, formatting, architecture, and closed-layer checks from
`backend`:

```bash
cd backend
ruff check .
ruff format --check .
../.venv/bin/python -B -m pytest \
  tests/test_architecture.py tests/test_closed_layers.py \
  -q -p no:cacheprovider
```

For PostgreSQL tests, install PostgreSQL binaries locally and set `PG_BIN_DIR`
to the matching `initdb`, `pg_ctl`, and `postgres` `bin` directory. The example
uses the PostgreSQL 15 path documented for Postgres.app; substitute the actual
local binary path if needed. Do not pass a database URL. The fixture creates a
fresh cluster under `/tmp`, listens only on its private Unix socket, and removes
only that cluster after each test.

Run the migration round-trip test and complete suite with inherited database
connection settings removed:

```bash
env -u DATABASE_URL -u PGHOST -u PGHOSTADDR -u PGPORT -u PGUSER \
  -u PGPASSWORD -u PGDATABASE -u PGOPTIONS -u PGSERVICE -u PGSERVICEFILE \
  RUN_ISOLATED_POSTGRES=1 \
  PG_BIN_DIR=/Applications/Postgres.app/Contents/Versions/15/bin \
  ../.venv/bin/python -B -m pytest \
    tests/test_tenant_foundation_postgres.py::test_migration_preserves_data_and_constraints \
    -q -p no:cacheprovider

env -u DATABASE_URL -u PGHOST -u PGHOSTADDR -u PGPORT -u PGUSER \
  -u PGPASSWORD -u PGDATABASE -u PGOPTIONS -u PGSERVICE -u PGSERVICEFILE \
  RUN_ISOLATED_POSTGRES=1 \
  PG_BIN_DIR=/Applications/Postgres.app/Contents/Versions/15/bin \
  ../.venv/bin/python -B -m pytest tests -q -p no:cacheprovider \
    --junitxml=/tmp/ams-backend-tests.xml

../.venv/bin/python -c '
from xml.etree import ElementTree
root = ElementTree.parse("/tmp/ams-backend-tests.xml").getroot()
cases = list(root.iter("testcase"))
skipped = [case.get("name", "<unnamed>") for case in cases if case.find("skipped") is not None]
if not cases or skipped:
    raise SystemExit(f"Expected test cases and zero skips; cases={len(cases)}, skipped={len(skipped)}")
print(f"Verified {len(cases)} backend test cases with zero skips.")
'
```

The PostgreSQL-specific tests must run with `RUN_ISOLATED_POSTGRES=1`; the JUnit
check makes any remaining opt-in skips fail the local CI-equivalent run.

Run frontend checks from `frontend`:

```bash
npm ci
npm run format:check
npm run lint -- --max-warnings=0
./node_modules/.bin/tsc --noEmit --incremental false
npm test -- --no-file-parallelism
npm run build
```

The workflow supplies non-production Supabase placeholders only to the frontend
unit-test step. They are not credentials. The Vitest setup blocks unstubbed
`fetch` calls; tests that need HTTP behavior must stub `fetch` explicitly.

## Branch protection

When configuring branch protection or a ruleset for `develop` and `main`, make
both `Backend` and `Frontend` required status checks. Configure those settings
in GitHub separately; this workflow does not modify repository settings.

## Workflow security

The workflow grants only `contents: read`, disables persisted checkout
credentials, pins the three GitHub-maintained actions to verified commit SHAs,
and cancels superseded runs for the same branch or pull request. PostgreSQL
tests run against a new local cluster with TCP disabled. No CI secrets or
deployment jobs are configured. GitHub-hosted execution is still required to
verify runner package availability and the hosted workflow itself.

## Production deployment hardening

The Netlify settings reviewed for AMS-003 show `main` as the production branch,
production deploys enabled through Git, CLI, MCP, and API methods, public deploy
logs, and approval required for untrusted pull-request deploys. These are
external settings; this repository does not change them.

Before production releases:

- Restrict production deploy permissions and methods to the minimum required;
  disable CLI, MCP, or API production deployment where they are not needed.
- Make deploy logs private where supported. Avoid printing environment values
  or credentials in build output, and rotate any credential exposed in logs.
- Protect `main` with pull-request review and require both `Backend` and
  `Frontend` GitHub Actions checks to pass before merging.
- Confirm production publishing is gated on those successful checks; the CI
  workflow validates changes but does not deploy. Keep production credentials
  out of preview contexts and retain approval for untrusted fork previews.
