import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# mémoire isolée : les tests n'écrivent jamais dans data/memory
os.environ["DESK_MEMORY_DIR"] = tempfile.mkdtemp(prefix="desk-test-mem-")
