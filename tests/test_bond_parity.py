"""Le calcul obligataire du navigateur (web/src/desk3/bond.ts) doit être identique à celui du serveur."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from server.bonds import analytics, oracle_bond, price, scenario, ytm

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(not shutil.which("node"), reason="node absent")
def test_ts_matches_python(tmp_path):
    cases = []
    for k, c, p, y0 in [("2029", 7.0, 99.835, 7.062), ("2037", 8.0, 99.916, 8.015), ("2046", 8.65, 99.84, 8.667)]:
        for dT, dS in [(0, 0), (100, 0), (-150, 0), (0, 200), (75, -40)]:
            b = oracle_bond(k, c)
            a = analytics(b, y0)
            cases.append({"tranche": k, "coupon": c, "price": p, "y0": y0, "dT": dT, "dS": dS, "ytm": ytm(b, p), "p": price(b, y0),
                          "dp": scenario(b, y0, dT, dS)["dprice_pct"], "dmod": a["modified_duration"], "conv": a["convexity"]})
    ref = tmp_path / "ref.json"
    ref.write_text(json.dumps(cases))
    out = tmp_path / "bond.mjs"
    esbuild = ROOT / "web" / "node_modules" / ".bin" / "esbuild"
    subprocess.run([str(esbuild), str(ROOT / "web/src/desk3/bond.ts"), "--format=esm", f"--outfile={out}", "--log-level=error"], check=True)
    r = subprocess.run(["node", str(ROOT / "tests/bond_parity/check.mjs"), out.as_uri(), str(ref)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
