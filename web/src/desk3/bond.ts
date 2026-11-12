// Calcul obligataire contractuel, portage à l'identique de server/bonds.py (testé en parité : tests/bond_parity).
// Échéancier réel du FWP, 30/360, coupons semestriels, règlement à l'émission (pas de couru). Options de remboursement ignorées.

export interface Bond { coupon: number; maturity: string; first: string; issue: string; freq: number }
type D = { y: number; m: number; d: number }
const P = (s: string): D => { const [y, m, d] = s.split('-').map(Number); return { y, m, d } }
const S = (x: D) => `${x.y}-${String(x.m).padStart(2, '0')}-${String(x.d).padStart(2, '0')}`

export function d30360(a: string, b: string) {
  const A = P(a), B = P(b)
  const d1 = Math.min(A.d, 30); let d2 = B.d
  if (d1 === 30 && d2 === 31) d2 = 30
  return 360 * (B.y - A.y) + 30 * (B.m - A.m) + (d2 - d1)
}
function addMonths(s: string, m: number) {
  const x = P(s); const t = x.m - 1 + m
  const y = x.y + Math.floor(t / 12), mo = ((t % 12) + 12) % 12 + 1
  return S({ y, m: mo, d: x.d })
}
export function schedule(b: Bond) {
  const out: string[] = []; let d = b.maturity
  while (d >= b.first) { out.push(d); d = addMonths(d, -12 / b.freq) }
  return out.sort()
}
export function flows(b: Bond): [string, number][] {
  const c = b.coupon / b.freq
  return schedule(b).map((d, i) => {
    let amt = i === 0 ? c * (d30360(b.issue, d) / (360 / b.freq)) : c
    if (d === b.maturity) amt += 100
    return [d, amt]
  })
}
export function price(b: Bond, ytm: number) {
  const y = ytm / 100 / b.freq, per = 360 / b.freq
  return flows(b).reduce((s, [d, cf]) => s + cf / (1 + y) ** (d30360(b.issue, d) / per), 0)
}
export function yieldFromPrice(b: Bond, px: number) {
  let lo = -50, hi = 100
  for (let i = 0; i < 200; i++) { const mid = (lo + hi) / 2; if (price(b, mid) > px) lo = mid; else hi = mid }
  return (lo + hi) / 2
}
export function analytics(b: Bond, ytm: number) {
  const y = ytm / 100 / b.freq, per = 360 / b.freq
  let p = 0, dmac = 0, conv = 0
  for (const [d, cf] of flows(b)) {
    const t = d30360(b.issue, d) / per, pv = cf / (1 + y) ** t
    p += pv; dmac += t * pv; conv += cf * t * (t + 1) / (1 + y) ** (t + 2)
  }
  const mac = dmac / p / b.freq, dmod = mac / (1 + y)
  return { price: p, macaulay: mac, dmod, convexity: conv / p / b.freq ** 2, dv01: dmod * p * 1e-4 }
}
export function scenario(b: Bond, y0: number, dT: number, dS: number) {
  const p0 = price(b, y0), y1 = y0 + dT / 100, y2 = y1 + dS / 100
  const p1 = price(b, y1), p2 = price(b, y2), a = analytics(b, y0), dy = (dT + dS) / 1e4
  return { y: y2, p0, p: p2, dp: (p2 / p0 - 1) * 100, effT: (p1 / p0 - 1) * 100, effS: (p2 / p1 - 1) * 100,
    approxD: -a.dmod * dy * 100, approxDC: (-a.dmod * dy + 0.5 * a.convexity * dy * dy) * 100 }
}

// Les cinq tranches Oracle (FWP du 2 novembre 2026) : dates contractuelles et blocs sources
export const SETTLE = '2026-11-04'
export const TRANCHES = [
  { y: '2029', maturity: '2029-11-04', first: '2027-05-04', block: 'b00017', tsyBlock: 'b00022', callBlock: 'b00026' },
  { y: '2031', maturity: '2031-11-04', first: '2027-05-04', block: 'b00038', tsyBlock: 'b00043', callBlock: 'b00047' },
  { y: '2033', maturity: '2033-11-04', first: '2027-05-04', block: 'b00059', tsyBlock: 'b00064', callBlock: 'b00068' },
  { y: '2037', maturity: '2037-02-04', first: '2027-02-04', block: 'b00080', tsyBlock: 'b00085', callBlock: 'b00089' },
  { y: '2046', maturity: '2046-11-04', first: '2027-05-04', block: 'b00101', tsyBlock: 'b00106', callBlock: 'b00110' },
]
export const bond = (y: string, coupon: number): Bond => { const t = TRANCHES.find(x => x.y === y)!; return { coupon, maturity: t.maturity, first: t.first, issue: SETTLE, freq: 2 } }
