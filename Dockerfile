# syntax=docker/dockerfile:1.7
#
# KazSocial: one image for every process role (api, worker, scheduler, dispatcher, migrate, backup,
# restore, restore-drill, all). Python 3.12 slim, a non-root user, no compiler in the final image.
#
# Runtime dependencies are added with the options that need them, pinned with hashes in
# requirements.lock (pip --require-hashes). Pin the base image by digest for production builds, and
# sign the image (cosign) in the release workflow.

ARG PYTHON_IMAGE=python:3.12-slim-bookworm

FROM ${PYTHON_IMAGE} AS build
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /src
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip wheel --no-deps --wheel-dir /wheels .
# When requirements.lock exists:
# COPY requirements.lock ./
# RUN python -m pip wheel --require-hashes --requirement requirements.lock --wheel-dir /wheels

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
COPY --from=build /wheels /wheels
RUN python -m pip install --no-index --find-links=/wheels kazsocial \
 && rm -rf /wheels
USER kazsocial:kazsocial
WORKDIR /var/lib/kazsocial
EXPOSE 8080
ENTRYPOINT ["python", "-m", "kazsocial.config.deployment"]
CMD ["api"]
