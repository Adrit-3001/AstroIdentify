# AstroIdentify website: server, analysis pipeline and Astrometry.net with its index files.
#
#   docker build -t astroidentify .                         index files included (~0.9 GB of them)
#   docker build --build-arg INDEXES=none -t astroidentify .   mount index files at /indexes instead
#
# Works on x86-64 and ARM (arm64) machines.
ARG INDEXES=full

FROM ubuntu:26.04 AS base

# ---------------------------------------------------------------- index files
FROM base AS indexes-none
RUN mkdir -p /usr/share/astrometry

# The Tycho-2 (07-19) and 2MASS (06-19) series: fields of about 0.3 degrees and wider.
FROM base AS indexes-full
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
        astrometry-data-tycho2-07-littleendian astrometry-data-tycho2-08-littleendian \
        astrometry-data-tycho2-09-littleendian astrometry-data-tycho2-10-19-littleendian \
    && rm -rf /var/lib/apt/lists/*
# The Debian 2MASS packages only download these files, and don't notice a failed download.
RUN cd /usr/share/astrometry \
    && curl --fail --silent --show-error --retry 5 --parallel --parallel-max 4 --remote-name-all \
        "http://data.astrometry.net/4200/index-42[06-07]-[00-11].fits" \
        "http://data.astrometry.net/4200/index-42[08-19].fits" \
    && curl --fail --silent --show-error --retry 5 -o /tmp/md5sums.txt \
        http://data.astrometry.net/4200/md5sums.txt \
    && grep -E ' \*?index-42(0[67]-(0[0-9]|1[01])|0[89]|1[0-9])\.fits$' /tmp/md5sums.txt > /tmp/wanted.txt \
    && [ "$(wc -l < /tmp/wanted.txt)" -eq 36 ] \
    && md5sum --check --quiet /tmp/wanted.txt

FROM indexes-${INDEXES} AS indexes

# ---------------------------------------------------------------- application
FROM base
# Extra Python dependency groups from pyproject.toml, comma-separated (for example a future
# "ml" group). Empty by default, so the normal image stays small.
ARG EXTRAS=""

RUN apt-get update \
    && apt-get install -y --no-install-recommends astrometry.net ca-certificates python3-venv \
    && rm -rf /var/lib/apt/lists/* \
    && printf 'add_path /usr/share/astrometry\nadd_path /indexes\nautoindex\n' > /etc/astrometry.cfg \
    && useradd --create-home --uid 10001 astro \
    && mkdir -p /indexes /data/jobs /data/cache \
    && chown -R astro:astro /data
COPY --from=indexes /usr/share/astrometry /usr/share/astrometry

COPY deploy/constraints.txt /tmp/constraints.txt
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r /tmp/constraints.txt
COPY pyproject.toml README.md /app/
COPY src /app/src
RUN /opt/venv/bin/pip install --no-cache-dir -c /tmp/constraints.txt "/app${EXTRAS:+[$EXTRAS]}"
COPY web /app/web

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    ASTROIDENTIFY_HOST=0.0.0.0 \
    ASTROIDENTIFY_PORT=8765 \
    ASTROIDENTIFY_WEB_ROOT=/app/web \
    ASTROIDENTIFY_DATA_DIR=/data/jobs \
    ASTROIDENTIFY_CACHE_DIR=/data/cache
USER astro
WORKDIR /home/astro
VOLUME /data
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s \
    CMD ["python3", "-c", "import os, urllib.request as r; r.urlopen('http://127.0.0.1:' + os.environ['ASTROIDENTIFY_PORT'] + '/healthz', timeout=8)"]
CMD ["astroidentify", "serve"]
