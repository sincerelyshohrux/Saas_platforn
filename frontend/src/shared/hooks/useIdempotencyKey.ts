import { useCallback, useState } from 'react'

/**
 * One key per logical submission: created when the form opens, reused for retries of the same
 * submission (network errors, double clicks), regenerated after a success.
 */
export function useIdempotencyKey(): [string, () => void] {
  const [key, setKey] = useState(() => crypto.randomUUID())
  const renew = useCallback(() => setKey(crypto.randomUUID()), [])
  return [key, renew]
}
