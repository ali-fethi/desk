// Parité navigateur / serveur : le calcul TypeScript doit donner les mêmes nombres que server/bonds.py.
import { readFileSync } from 'node:fs'
const mod = await import(process.argv[2])
const ref = JSON.parse(readFileSync(process.argv[3], 'utf8'))
let worst = 0
for (const r of ref) {
  const b = mod.bond(r.tranche, r.coupon)
  const got = { ytm: mod.yieldFromPrice(b, r.price), p: mod.price(b, r.y0), dp: mod.scenario(b, r.y0, r.dT, r.dS).dp, dmod: mod.analytics(b, r.y0).dmod, conv: mod.analytics(b, r.y0).convexity }
  for (const k of Object.keys(got)) worst = Math.max(worst, Math.abs(got[k] - r[k]))
}
console.log(JSON.stringify({ cases: ref.length, worst_abs_diff: worst }))
process.exit(worst < 1e-8 ? 0 : 1)
