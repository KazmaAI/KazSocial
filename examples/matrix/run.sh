#!/usr/bin/env bash
# The module check, the module's tests, then the whole runtime to an approved reply.
set -u
failed=0
echo "=== module check"
python -m kazsocial.testing matrix.network || { echo "module check: exit $?"; failed=1; }
echo "=== module tests"
python -m pytest examples/matrix -q || failed=1
echo "=== end to end"
docker run -d --name matrix-e2e -p 127.0.0.1:5432:5432 -e POSTGRES_PASSWORD=local-only pgvector/pgvector:pg18 >/dev/null
for _ in $(seq 60); do docker exec matrix-e2e pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1 && break; sleep 1; done
docker exec matrix-e2e createdb -U postgres kazsocial
echo "host=127.0.0.1 port=5432 dbname=kazsocial user=postgres password=local-only" > "${RUNNER_TEMP:-/tmp}/owner.dsn"
timeout 600 python -u examples/matrix/e2e.py "${RUNNER_TEMP:-/tmp}/owner.dsn" || failed=1
docker rm -f matrix-e2e >/dev/null
exit $failed
