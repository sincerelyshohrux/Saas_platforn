import { useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react'

import { barPath, domain, labelStep, ticks } from './chartMath'

export interface ChartSeries {
  key: string
  label: string
  /** CSS colour, normally a chart token: var(--chart-1). */
  color: string
}

export interface ChartPoint {
  /** Short axis label ("10", "Noy"). */
  label: string
  /** Full label for the tooltip ("10.11.2026"). */
  title: string
  values: Record<string, number>
  /** Pre-formatted values for the tooltip and the table view (money stays exact). */
  display: Record<string, string>
}

const PAD = { top: 12, right: 8, bottom: 26, left: 52 }
const GAP = 2

/**
 * Grouped bar chart in plain SVG: zero baseline, recessive grid, 4px rounded data ends, 2px gaps
 * between grouped bars, hover band with tooltip, legend for ≥ 2 series, hidden table for screen readers.
 */
export function BarChart({
  data,
  series,
  height = 220,
  formatAxis,
  caption,
  empty,
}: {
  data: ChartPoint[]
  series: ChartSeries[]
  height?: number
  formatAxis: (value: number) => string
  caption: string
  empty?: ReactNode
}) {
  const id = useId()
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [active, setActive] = useState<number | null>(null)

  useLayoutEffect(() => {
    const node = ref.current
    if (!node) return
    // Measure now (no blank first frame), then follow resizes.
    setWidth(Math.floor(node.getBoundingClientRect().width))
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry?.contentRect.width ?? 0)))
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  const values = data.flatMap((point) => series.map((s) => point.values[s.key] ?? 0))
  const hasData = values.some((value) => value !== 0)
  const { min, max, step: tickStep } = domain(values)
  const innerW = Math.max(0, width - PAD.left - PAD.right)
  const innerH = height - PAD.top - PAD.bottom
  const y = (value: number) => PAD.top + ((max - value) / (max - min)) * innerH
  const band = data.length ? innerW / data.length : 0
  const groupW = Math.min(band * 0.72, 18 * series.length + GAP * (series.length - 1))
  const barW = Math.max(1, (groupW - GAP * (series.length - 1)) / series.length)
  const step = labelStep(data.length, Math.max(2, Math.floor(innerW / 56)))
  const activePoint = active !== null ? data[active] : undefined
  const tooltipLeft = active !== null ? PAD.left + band * active + band / 2 : 0

  return (
    <figure className="flex flex-col gap-2">
      {series.length > 1 && (
        <figcaption className="flex flex-wrap gap-4 text-xs text-muted">
          {series.map((s) => (
            <span key={s.key} className="inline-flex items-center gap-1.5">
              <span aria-hidden="true" className="size-2.5 rounded-sm" style={{ background: s.color }} />
              {s.label}
            </span>
          ))}
        </figcaption>
      )}
      <div ref={ref} className="relative w-full" style={{ height }}>
        {!hasData && empty ? (
          <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-line text-sm text-muted">
            {empty}
          </div>
        ) : (
          width > 0 && (
            <svg width={width} height={height} role="img" aria-labelledby={`${id}-title`} className="block">
              <title id={`${id}-title`}>{caption}</title>
              {ticks(min, max, tickStep).map((tick) => (
                <g key={tick}>
                  <line
                    x1={PAD.left}
                    x2={width - PAD.right}
                    y1={y(tick)}
                    y2={y(tick)}
                    stroke="var(--line)"
                    strokeDasharray={tick === 0 ? undefined : '3 4'}
                  />
                  <text
                    x={PAD.left - 8}
                    y={y(tick)}
                    dy="0.32em"
                    textAnchor="end"
                    fontSize={11}
                    fill="var(--faint)"
                  >
                    {formatAxis(tick)}
                  </text>
                </g>
              ))}
              {active !== null && (
                <rect
                  x={PAD.left + band * active}
                  y={PAD.top}
                  width={band}
                  height={innerH}
                  fill="var(--subtle)"
                  rx={6}
                />
              )}
              {data.map((point, index) => {
                const start = PAD.left + band * index + (band - groupW) / 2
                return (
                  <g key={index}>
                    {series.map((s, si) => (
                      <path
                        key={s.key}
                        d={barPath(start + si * (barW + GAP), barW, y(0), y(point.values[s.key] ?? 0))}
                        fill={s.color}
                      />
                    ))}
                    {index % step === 0 && (
                      <text
                        x={PAD.left + band * index + band / 2}
                        y={height - 8}
                        textAnchor="middle"
                        fontSize={11}
                        fill="var(--faint)"
                      >
                        {point.label}
                      </text>
                    )}
                    <rect
                      x={PAD.left + band * index}
                      y={PAD.top}
                      width={band}
                      height={innerH + PAD.bottom}
                      fill="transparent"
                      onMouseEnter={() => setActive(index)}
                      onMouseLeave={() => setActive(null)}
                      onTouchStart={() => setActive(index)}
                    />
                  </g>
                )
              })}
            </svg>
          )
        )}
        {activePoint && (
          <div
            role="status"
            className="pointer-events-none absolute top-1 z-10 min-w-36 -translate-x-1/2 rounded-xl border border-line bg-surface-strong px-3 py-2 text-xs shadow-xl backdrop-blur-xl"
            style={{ left: Math.min(Math.max(tooltipLeft, 80), width - 80) }}
          >
            <p className="mb-1 font-semibold">{activePoint.title}</p>
            {series.map((s) => (
              <p key={s.key} className="flex items-center justify-between gap-3">
                <span className="inline-flex items-center gap-1.5 text-muted">
                  <span aria-hidden="true" className="size-2 rounded-sm" style={{ background: s.color }} />
                  {s.label}
                </span>
                <span className="font-medium tabular-nums">{activePoint.display[s.key]}</span>
              </p>
            ))}
          </div>
        )}
      </div>
      <table className="sr-only">
        <caption>{caption}</caption>
        <thead>
          <tr>
            <th scope="col">{' '}</th>
            {series.map((s) => (
              <th key={s.key} scope="col">
                {s.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.map((point, index) => (
            <tr key={index}>
              <th scope="row">{point.title}</th>
              {series.map((s) => (
                <td key={s.key}>{point.display[s.key]}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  )
}
