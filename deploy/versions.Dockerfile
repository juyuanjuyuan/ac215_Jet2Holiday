# Tiny helper image (M2-01.5): generates .data_versions.env from data_versions.yaml so that `make run` needs only Docker and make
# (no Python on the host). Build from the REPO ROOT; compose mounts the repository at /repo and runs it there.
FROM python:3.13-slim
RUN pip install --no-cache-dir pyyaml==6.0.2
WORKDIR /repo
