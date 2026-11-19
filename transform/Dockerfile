# The dbt runner: the L05 project, silver and gold, built and tested.
#
# Replaces the course image charlestng/dbt-bigquery:1.12.1 that L05 ran by
# hand: same dbt-core and dbt-bigquery versions, but our project is inside, the
# packages are installed at build time, and it does not run as root.
#
# Build from the REPOSITORY ROOT, so that /.dockerignore applies:
#   docker build --platform linux/amd64 -f transform/Dockerfile -t $REPO/group8-transform:<YYYY-MM-DD>-<short-sha> .
#   (tag scheme and REPO: docs/adr/0006-image-tags.md and README.md, "Build a new release")

# Pinned at both ends, like ingestion/Dockerfile: same base, same digest.
FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e

# profiles.yml lives next to dbt_project.yml (it holds no secret: method oauth).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DBT_PROFILES_DIR=/app

WORKDIR /app

# The manifest before the code: editing a model does not re-run pip install.
# requirements.txt pins dbt-core and dbt-bigquery; their own dependencies are
# resolved at build time and frozen in the image, so the image digest, not the
# file, is what pins them (docs/reproduce.md).
COPY transform/requirements.txt ./
# dbt writes target/ and logs/ next to the project at run time, so /app
# belongs to the non-root user.
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 dbt \
    && chown dbt /app

USER dbt

# The package manifest, then dbt deps, before the models: dbt_utils is
# installed once, at the version and hash in package-lock.yml, and a model
# edit does not download it again. Nothing is fetched at run time. git is not
# installed: dbt_utils comes from the dbt hub, not a git URL, so `dbt debug`
# reports "Error from git --help" and nothing else fails.
COPY --chown=dbt transform/dbt_project.yml transform/packages.yml transform/package-lock.yml transform/profiles.yml ./
RUN dbt deps

# The code last, because it changes most often.
COPY --chown=dbt transform/models ./models
COPY --chown=dbt transform/tests ./tests

# Exec form. Every model and test, in dependency order. Another command is
# passed after the image name (e.g. `dbt source freshness`, `dbt test`).
# BigQuery credentials arrive at run time, never in the image:
# GOOGLE_APPLICATION_CREDENTIALS pointing at a mounted, read-only file.
CMD ["dbt", "build"]
