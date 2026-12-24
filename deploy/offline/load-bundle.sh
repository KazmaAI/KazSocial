#!/bin/sh
# Load an offline bundle on a machine with no internet access: check every checksum, then load the
# images. Then follow deploy/compose/docker-compose.yml as usual.
set -eu

bundle="${1:?bundle archive}"
target="${2:-./kazsocial-offline}"
mkdir -p "$target"
tar -C "$target" -xf "$bundle"
(cd "$target" && sha256sum --check --quiet SHA256SUMS)
docker load --input "$target/images.tar"
echo "loaded: $(tr '\n' ' ' < "$target/images.txt")"
