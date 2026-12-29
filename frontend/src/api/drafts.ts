import { request } from './protocols'

export interface Extracted {
  value: string | number
  unit?: string | null
  source_page: number
  source_quote: string
}

type Fields<K extends string> = Record<K, Extracted | null>

export interface Configuration {
  assay: Fields<'name' | 'format' | 'target' | 'sample_type'>
  plate: Fields<'well_count' | 'volume_per_well'>
  reagents: Fields<'role' | 'name' | 'concentration' | 'dilution'>[]
  steps: Fields<'order' | 'action' | 'duration' | 'temperature' | 'wash_cycles'>[]
  readout: Fields<'wavelength' | 'reference_wavelength'>
  standard_curve: Fields<'top_concentration' | 'dilution_factor' | 'number_of_points'>
}

export interface Problem {
  code: string
  /** A path such as "readout.wavelength" or "steps[2].duration", or a whole section. */
  field: string
  severity: 'error' | 'warning'
  message: string
}

export interface Draft {
  id: number
  status: 'queued' | 'running' | 'succeeded' | 'failed'
  error: string
  model: string
  prompt_version: string
  configuration: Configuration | null
  problems: Problem[]
  input_tokens: number | null
  output_tokens: number | null
  duration_ms: number | null
  created_at: string
}

export interface Drafts {
  latest: Draft | null
  /** Differs from the latest while a new draft is being made, or if it failed. */
  last_successful: Draft | null
}

export function fetchLatestDrafts(protocolId: number, signal?: AbortSignal): Promise<Drafts> {
  return request(`/api/protocols/${protocolId}/drafts/latest`, { signal })
}

export function createDraft(protocolId: number): Promise<Draft> {
  return request(`/api/protocols/${protocolId}/drafts`, { method: 'POST' })
}
