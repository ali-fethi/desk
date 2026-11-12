"""Ingestion complète, rejouable : FRED/ALFRED, EDGAR, communiqués, puis construction de la couche de preuves.
Usage : python -m ingest.run_all [--refresh]   (--refresh ignore le cache local)"""
from __future__ import annotations

import shutil
import sys

from ingest import build, edgar, fred, releases
from ingest.common import CACHE

if __name__ == "__main__":
    if "--refresh" in sys.argv:
        shutil.rmtree(CACHE, ignore_errors=True)
        CACHE.mkdir(parents=True)
    print("1/4 FRED / ALFRED"); fred.run()
    print("2/4 EDGAR"); edgar.run()
    print("3/4 Communiqués"); releases.run()
    print("4/4 Couche de preuves"); build.Build().run()
