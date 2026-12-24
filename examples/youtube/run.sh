#!/usr/bin/env bash
# The module check, the module's tests, then the runtime end to end. Made-up data only.
set -uo pipefail
cd "$(dirname "$0")/../.."
failed=0

echo "=== module check ==="
timeout 300 python -m kazsocial.testing youtube.network 2>&1 | grep -v 'cursor could not be read'
status=${PIPESTATUS[0]}
echo "module check exit $status"
[ "$status" = 0 ] || failed=1

echo "=== module tests ==="
timeout 100 python -m pytest -q examples/youtube/tests || failed=1

echo "=== end to end ==="
docker run -d --name youtube-pg -p 127.0.0.1:5432:5432 -e POSTGRES_PASSWORD=local-only \
  pgvector/pgvector:pg18 >/dev/null
for _ in $(seq 60); do
  docker exec youtube-pg psql -h 127.0.0.1 -U postgres -c 'select 1' >/dev/null 2>&1 && break
  sleep 1
done
docker exec youtube-pg createdb -h 127.0.0.1 -U postgres kazsocial
echo "host=127.0.0.1 port=5432 dbname=kazsocial user=postgres password=local-only" > /tmp/owner.dsn
timeout 400 python -u examples/youtube/tests/e2e.py /tmp/owner.dsn || failed=1
docker rm -f youtube-pg >/dev/null
exit $failed
