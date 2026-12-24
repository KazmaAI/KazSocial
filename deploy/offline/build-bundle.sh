#!/bin/sh
# Build an offline install bundle: every image the install needs, its SBOMs and checksums, in one
# archive. Nothing is downloaded on the target machine. Run on a connected build machine:
#
#   deploy/offline/build-bundle.sh kazsocial:0.1.0 out/kazsocial-offline-0.1.0.tar
#
# Load it on the target with deploy/offline/load-bundle.sh; `python -m kazsocial.config.deployment`
# checks the bundle (check_offline_bundle) before the install starts.
set -eu

image="${1:?image tag, such as kazsocial:0.1.0}"
out="${2:?output archive path}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

images="$image ${POSTGRES_IMAGE:-pgvector/pgvector:pg17} ${CLAMAV_IMAGE:-clamav/clamav:stable}"
[ -n "${WITH_MINIO:-}" ] && images="$images ${MINIO_IMAGE:-minio/minio:latest}"
[ -n "${WITH_VALKEY:-}" ] && images="$images ${VALKEY_IMAGE:-valkey/valkey:8}"

for ref in $images; do
  docker pull "$ref" >/dev/null
done
# shellcheck disable=SC2086
docker save --output "$work/images.tar" $images
printf '%s\n' $images > "$work/images.txt"

cp -r "$(dirname "$0")/../compose" "$work/compose"
cp -r "$(dirname "$0")/../postgres" "$work/postgres"

# SBOMs and signatures, when the tools are present in the build environment.
if command -v syft >/dev/null 2>&1; then
  for ref in $images; do
    syft "$ref" -o cyclonedx-json > "$work/sbom-$(echo "$ref" | tr '/:@' '___').cdx.json"
  done
fi

(cd "$work" && find . -type f ! -name SHA256SUMS -exec sha256sum {} + > SHA256SUMS)
tar -C "$work" -cf "$out" .
echo "bundle: $out"
