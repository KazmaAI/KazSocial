#!/usr/bin/env bash
# Run 1: the module check alone.
set -uo pipefail
export PYTHONIOENCODING=utf-8
timeout 600 python -m kazsocial.testing igdm.network
status=$?
echo "module-check exit: $status"
exit $status
