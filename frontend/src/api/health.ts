export interface ComponentStatus {
  ok: boolean
  detail: string
}

export interface Health {
  status: 'ok' | 'degraded'
  database: ComponentStatus
  redis: ComponentStatus
}

/** GET /api/health. A 503 still carries a Health body, so only other codes throw. */
export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch('/api/health', { signal })
  if (response.status !== 200 && response.status !== 503) {
    throw new Error(`Backend answered ${response.status}`)
  }
  return (await response.json()) as Health
}
