import os

# les tests ne lancent jamais la veille automatique (appels réseau et modèles)
os.environ.setdefault("DESK_VEILLE_AUTO", "0")
import tempfile as _tf  # noqa: E402
os.environ["DESK_VEILLE_DB"] = os.path.join(_tf.mkdtemp(prefix="desk-veille-test-"), "veille.db")
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# mémoire isolée : les tests n'écrivent jamais dans data/memory
os.environ["DESK_MEMORY_DIR"] = tempfile.mkdtemp(prefix="desk-test-mem-")
