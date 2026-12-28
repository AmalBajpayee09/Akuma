FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
COPY requirements.txt /opt/requirements.txt
RUN python -m pip install --only-binary=:all: --require-hashes --no-cache-dir -r /opt/requirements.txt
USER 65534:65534
WORKDIR /tmp
