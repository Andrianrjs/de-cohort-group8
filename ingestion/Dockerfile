# The ingestion job: one image for the three L03 scripts.
#
#   extract_tables.py      hand-built connector, PostgreSQL tables into bronze (default)
#   extract_orders.py      incremental orders extractor
#   consume_clickstream.py Kafka consumer, clickstream into bronze
#
# One image, many jobs: the scripts share their dependencies, and the command
# picks the job at run time (see README.md, "Run the jobs from their images").
#
# Build from the REPOSITORY ROOT, so that /.dockerignore applies:
#   docker build --platform linux/amd64 -f ingestion/Dockerfile -t $REPO/group8-ingestion:<YYYY-MM-DD>-<short-sha> .
#   (tag scheme and REPO: docs/adr/0006-image-tags.md and README.md, "Build a new release")

# Pinned at both ends: the exact Python patch release and the exact Debian
# (3.12.14, bookworm), and the digest, because an official tag is rebuilt in
# place when Debian ships a security fix. Same base as transform/Dockerfile, so
# the two images share their bottom layers.
FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e

# No .pyc files in a filesystem thrown away at exit; logs printed as they
# happen, so a crashed container does not leave empty logs.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# The manifest before the code: editing a script does not re-run pip install.
COPY ingestion/requirements.txt ./
# One RUN, one layer: dependencies without pip's cache, then a non-root user
# with a fixed uid (it decides file ownership on a mounted volume).
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 ingest

# The code last, because it changes most often. Named one by one: nothing else
# from ingestion/ (notes, check outputs) belongs in the image.
COPY ingestion/extract_tables.py ingestion/extract_orders.py ingestion/consume_clickstream.py \
     ingestion/connector_streams.json ingestion/clickstream.schema.json ./

# Nothing is installed at run time, so nothing needs root.
USER ingest

# Exec form: python is PID 1 and receives the stop signal directly.
# Settings arrive at run time, never in the image: PGHOST, PGPORT, PGDATABASE,
# PGUSER, PGPASSWORD, BRONZE_BUCKET, KAFKA_BOOTSTRAP, GOOGLE_APPLICATION_CREDENTIALS.
CMD ["python", "extract_tables.py"]
