import { useId } from 'react'

/** Tiny inline-SVG trend line with a soft area fill. `values` are display-only numbers. */
export function Sparkline({
  values,
  width = 120,
  height = 36,
  className,
}: {
  values: readonly number[]
  width?: number
  height?: number
  className?: string
}) {
  const gradientId = useId()
  if (values.length < 2) return null
  const max = Math.max(...values)
  const min = Math.min(...values)
  const span = max - min || 1
  const step = width / (values.length - 1)
  const points = values.map((value, index) => [
    index * step,
    height - 3 - ((value - min) / span) * (height - 6),
  ])
  const line = points
    .map(([x, y], index) => `${index ? 'L' : 'M'}${x!.toFixed(1)},${y!.toFixed(1)}`)
    .join(' ')
  const area = `${line} L${width},${height} L0,${height} Z`

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      className={className}
      aria-hidden="true"
      preserveAspectRatio="none"
    >
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="currentColor" stopOpacity="0.35" />
          <stop offset="100%" stopColor="currentColor" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={area} fill={`url(#${gradientId})`} />
      <path d={line} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  )
}
