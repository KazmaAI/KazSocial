#!/usr/bin/env bash
# The module check, the module's tests, then the whole runtime with the made-up Instagram.
set -uo pipefail
export PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1
failed=0
timeout 420 python -m kazsocial.testing igdm.network
status=$?
echo "module-check exit: $status"; [ $status -eq 0 ] || failed=1

timeout 120 python -m pytest -q examples/instagram 2>&1 | tail -40
status=${PIPESTATUS[0]}
echo "pytest exit: $status"; [ $status -eq 0 ] || failed=1

docker run -d --name igdm-e2e -p 127.0.0.1:5432:5432 -e POSTGRES_PASSWORD=local-only \
    pgvector/pgvector:pg18 >/dev/null
for _ in $(seq 60); do
    docker exec igdm-e2e pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1 && break
    sleep 1
done
docker exec igdm-e2e createdb -U postgres igdm_test
dsn=$(mktemp)
echo "host=127.0.0.1 port=5432 dbname=igdm_test user=postgres password=local-only" > "$dsn"
timeout 450 python examples/instagram/e2e.py "$dsn" > e2e.log 2>&1
status=$?
echo "----- e2e: warnings and errors (first 150 lines)"
grep -v -e '^PASS' -e '^FAIL' e2e.log | grep -i -E 'error|warn|refus|Traceback|raise|File "' | head -150
echo "----- e2e: results"
sed -n '/^SUMMARY/,$p' e2e.log
grep -q '^SUMMARY' e2e.log || tail -60 e2e.log
echo "e2e exit: $status"; [ $status -eq 0 ] || failed=1
docker rm -f igdm-e2e >/dev/null
exit $failed
