import { useEffect, useState } from 'react'

/** Debounce a primitive value. For arrays/objects use useDebouncedKey to avoid render loops. */
export function useDebounce<T extends string | number | boolean | null | undefined>(
  value: T,
  delay = 250,
): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return debounced
}

/** Stable string key for an array/object (same content → same key). */
export function stableKey(value: unknown): string {
  return JSON.stringify(value, (_key, inner: unknown) => {
    if (inner && typeof inner === 'object' && !Array.isArray(inner)) {
      return Object.fromEntries(
        Object.entries(inner as Record<string, unknown>).sort(([a], [b]) => a.localeCompare(b)),
      )
    }
    return inner
  })
}

/**
 * Debounce an array/object by its JSON content. A freshly created array with the same content
 * produces the same key, so effects depending on the result do not re-run every render.
 */
export function useDebouncedKey<T>(value: T, delay = 250): { key: string; value: T } {
  const key = stableKey(value)
  const debouncedKey = useDebounce(key, delay)
  return { key: debouncedKey, value: JSON.parse(debouncedKey) as T }
}
