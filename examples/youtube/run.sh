#!/usr/bin/env bash
# Run 1: the module check alone.
set -uo pipefail
cd "$(dirname "$0")/../.."
timeout 400 python -m kazsocial.testing youtube.network
