# syntax=docker/dockerfile:1.7
#
# KazmaX: one image for every process role (api, worker, scheduler, dispatcher, migrate, backup,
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
ARG KAZMAX_UID=10001
LABEL org.opencontainers.image.title="KazmaX" \
      org.opencontainers.image.description="An AI agent on X with memory, controlled from chat apps." \
      org.opencontainers.image.source="https://github.com/Mubder/KazmaX"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    KAZMAX_DEPLOYMENT__DATA_DIR=/var/lib/kazmax
RUN groupadd --system --gid "${KAZMAX_UID}" kazmax \
 && useradd --system --uid "${KAZMAX_UID}" --gid kazmax --home-dir /var/lib/kazmax \
        --shell /usr/sbin/nologin kazmax \
 && mkdir -p /var/lib/kazmax \
 && chown kazmax:kazmax /var/lib/kazmax
COPY --from=build /wheels /wheels
RUN python -m pip install --no-index --find-links=/wheels kazmax \
 && rm -rf /wheels
USER kazmax:kazmax
WORKDIR /var/lib/kazmax
EXPOSE 8080
ENTRYPOINT ["python", "-m", "kazmax.config.deployment"]
CMD ["api"]
