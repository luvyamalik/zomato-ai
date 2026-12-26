"""Build or reuse the restaurant catalog, then validate it for serving.

Fresh deployments should run this before starting the API:

    python scripts/init_catalog.py

The generated SQLite database stays in the catalog data directory and is
not committed. Restaurant ids stay stable because they are hashes of the
normalized name, location, and address from the pinned source dataset.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.catalog import main


if __name__ == "__main__":
    raise SystemExit(main(["init", *sys.argv[1:]]))
