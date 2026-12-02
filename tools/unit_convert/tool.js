// Factors to the base unit of each kind (metre, kilogram, litre, square metre).
const UNITS = {
  length: { mm: 0.001, cm: 0.01, m: 1, km: 1000, in: 0.0254, ft: 0.3048, yd: 0.9144, mi: 1609.344 },
  mass: { mg: 1e-6, g: 0.001, kg: 1, t: 1000, oz: 0.028349523125, lb: 0.45359237, st: 6.35029318 },
  volume: { ml: 0.001, l: 1, m3: 1000, tsp: 0.00492892159375, tbsp: 0.01478676478125, cup: 0.2365882365,
    pt: 0.473176473, gal: 3.785411784 },
  area: { m2: 1, km2: 1e6, ha: 10000, acre: 4046.8564224, ft2: 0.09290304 },
}

const toKelvin = { c: (v) => v + 273.15, f: (v) => (v - 32) * 5 / 9 + 273.15, k: (v) => v }
const fromKelvin = { c: (k) => k - 273.15, f: (k) => (k - 273.15) * 9 / 5 + 32, k: (k) => k }

async function execute(input, context) {
  const from = String(input.from).toLowerCase()
  const to = String(input.to).toLowerCase()
  const value = Number(input.value)
  const decimals = input.decimals ?? 4
  const round = (n) => Number(n.toFixed(decimals))

  if (from in toKelvin && to in toKelvin) {
    return { value: round(fromKelvin[to](toKelvin[from](value))), unit: to, kind: "temperature" }
  }
  for (const [kind, table] of Object.entries(UNITS)) {
    if (from in table && to in table) {
      context.log(`${kind}: ${from} -> ${to}`)
      return { value: round((value * table[from]) / table[to]), unit: to, kind }
    }
  }
  const known = [...Object.values(UNITS).flatMap((t) => Object.keys(t)), "c", "f", "k"]
  throw new Error(`Can't convert ${from} to ${to}. Known units: ${known.join(", ")}`)
}
