#!/bin/sh
set -eu

DATA_DIR="${CATALOG_DATA_DIR:-/data}"
mkdir -p "$DATA_DIR"

echo "Initializing catalog in ${DATA_DIR}."
python -m app.catalog init --data-dir "$DATA_DIR"
python -m app.catalog validate --data-dir "$DATA_DIR"

exec python -m app.serve
