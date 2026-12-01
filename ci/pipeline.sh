#!/usr/bin/env bash
# Rebuilds the warehouse from tests/fixtures/raw the way the daily run does, one run at a time:
# load run 1, dbt build, load run 2, dbt build. The second build is the only thing that exercises
# the incremental branch of int_postings_seen and stg_board_runs; a single build of both runs at
# once takes the full-refresh path and would pass even if the incremental SQL were broken.
#
# Needs PGHOST/PGUSER/PGPASSWORD/PGDATABASE (psql and the dbt ci target read them) and
# DATABASE_URL (the loader). Locally, against a scratch database next to the dev one:
#   createdb -h localhost -U datatrace datatrace_ci
#   PGHOST=localhost PGUSER=datatrace PGPASSWORD=datatrace PGDATABASE=datatrace_ci \
#   DATABASE_URL=postgresql://datatrace:datatrace@localhost:5432/datatrace_ci ci/pipeline.sh
set -euo pipefail
cd "$(dirname "$0")/.."

psql -v ON_ERROR_STOP=1 -q -f infra/db_roles.sql
# On RDS api_reader has no password and logs in with an IAM token. The CI container has no IAM,
# so it gets a throwaway password here, and only here, so the API runs under its real grants.
psql -v ON_ERROR_STOP=1 -q -c "alter role api_reader password 'api_reader'"

# datatrace-load picks up every manifest under --src, so stage them one at a time
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
for manifest in $(find tests/fixtures/raw/_manifests -name '*.json' | sort); do
  day_dir="$stage/_manifests/$(basename "$(dirname "$manifest")")"
  mkdir -p "$day_dir"
  cp "$manifest" "$day_dir/"
  echo "--- load $manifest"
  uv run datatrace-load --src "$stage"
  echo "--- dbt build"
  (cd dbt && uv run dbt build --target ci --quiet)
done

uv run python ci/check_fixture.py snapshot > "$stage/before.json"
echo "--- dbt build again (must change nothing)"
(cd dbt && uv run dbt build --target ci --quiet)
uv run python ci/check_fixture.py check "$stage/before.json"
echo "--- dbt source freshness"
(cd dbt && uv run dbt source freshness --target ci --quiet)
