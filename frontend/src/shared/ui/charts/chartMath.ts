/** Pure helpers for SVG charts (tested). */

/** A "nice" axis maximum ≥ value: 1, 2, 2.5, 5 × 10^n. */
export function niceCeil(value: number): number {
  if (value <= 0) return 0
  const exponent = Math.floor(Math.log10(value))
  const base = 10 ** exponent
  for (const step of [1, 2, 2.5, 5, 10]) {
    if (value <= step * base) return step * base
  }
  return 10 * base
}

/**
 * Axis domain covering every value (zero always included) on a nice step, so ticks are round
 * numbers even when the data has negative days (returns).
 */
export function domain(values: number[], intervals = 4): { min: number; max: number; step: number } {
  const high = Math.max(0, ...values)
  const low = Math.min(0, ...values)
  if (high === 0 && low === 0) return { min: 0, max: 1, step: 0.25 }
  const step = niceCeil((high - low) / intervals)
  return { min: Math.floor(low / step) * step, max: Math.ceil(high / step) * step, step }
}

/** Tick values from min to max (inclusive). */
export function ticks(min: number, max: number, step: number): number[] {
  const count = Math.round((max - min) / step)
  return Array.from({ length: count + 1 }, (_, index) => min + step * index)
}

/** Every k-th label so that at most `maxLabels` are shown. */
export function labelStep(count: number, maxLabels: number): number {
  return Math.max(1, Math.ceil(count / maxLabels))
}

/**
 * SVG path of a bar whose data end (away from the baseline) is rounded and whose baseline end is square.
 * `y0` is the baseline, `y1` the data end (y1 < y0 for positive bars).
 */
export function barPath(x: number, width: number, y0: number, y1: number, radius = 4): string {
  const height = Math.abs(y0 - y1)
  if (height < 0.5) return ''
  const r = Math.min(radius, width / 2, height)
  const up = y1 < y0
  const end = y1
  const edge = up ? end + r : end - r
  return [
    `M${x},${y0}`,
    `L${x},${edge}`,
    `Q${x},${end} ${x + r},${end}`,
    `L${x + width - r},${end}`,
    `Q${x + width},${end} ${x + width},${edge}`,
    `L${x + width},${y0}`,
    'Z',
  ].join(' ')
}
