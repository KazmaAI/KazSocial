# syntax=docker/dockerfile:1.7
#
# KazSocial: one image for every process role (api, worker, scheduler, dispatcher, migrate, backup,
# restore, restore-drill, all). Python 3.12 slim, a non-root user, no compiler in the final image.
#
# The migrate, api, worker and all roles are wired (options deploy.roles.*); every other role says so
# and stops. api, worker and all read the configuration file KAZSOCIAL_CONFIG names.
#
# Runtime dependencies are pinned with hashes in requirements.lock (pip --require-hashes). Change
# them in pyproject.toml, then:
#   uv pip compile pyproject.toml --extra x --extra serve --extra documents --generate-hashes \
#       --python-version 3.12 --python-platform x86_64-unknown-linux-gnu \
#       --output-file requirements.lock
# Pin the base image by digest for production builds, and sign the image (cosign) in the release
# workflow.

ARG PYTHON_IMAGE=python:3.12-slim-bookworm

FROM ${PYTHON_IMAGE} AS build
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /src
COPY requirements.lock ./
RUN python -m pip wheel --require-hashes --only-binary=:all: --requirement requirements.lock \
        --wheel-dir /deps
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip wheel --no-deps --wheel-dir /wheels .

FROM ${PYTHON_IMAGE} AS runtime
ARG KAZSOCIAL_UID=10001
LABEL org.opencontainers.image.title="KazSocial" \
      org.opencontainers.image.description="An AI agent on X with memory, controlled from chat apps." \
      org.opencontainers.image.source="https://github.com/KazmaAI/KazSocial"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    KAZSOCIAL_DEPLOYMENT__DATA_DIR=/var/lib/kazsocial
RUN groupadd --system --gid "${KAZSOCIAL_UID}" kazsocial \
 && useradd --system --uid "${KAZSOCIAL_UID}" --gid kazsocial --home-dir /var/lib/kazsocial \
        --shell /usr/sbin/nologin kazsocial \
 && mkdir -p /var/lib/kazsocial \
 && chown kazsocial:kazsocial /var/lib/kazsocial
# The wheels are mounted, not copied, so no layer of the image keeps them.
RUN --mount=type=bind,from=build,source=/deps,target=/deps \
    --mount=type=bind,from=build,source=/wheels,target=/wheels \
    --mount=type=bind,from=build,source=/src/requirements.lock,target=/requirements.lock \
    python -m pip install --no-index --find-links=/deps --require-hashes --requirement /requirements.lock \
 && python -m pip install --no-index --no-deps /wheels/*.whl
USER kazsocial:kazsocial
WORKDIR /var/lib/kazsocial
EXPOSE 8080
ENTRYPOINT ["python", "-m", "kazsocial.config.deployment"]
CMD ["api"]
