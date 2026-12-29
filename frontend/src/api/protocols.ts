export type ProtocolStatus = 'uploaded' | 'extracting' | 'extracted' | 'failed'

export interface Protocol {
  id: number
  title: string
  source_url: string
  original_filename: string
  size_bytes: number
  status: ProtocolStatus
  error: string
  created_at: string
}

export interface ProtocolPage {
  page_number: number
  text: string
}

export interface ProtocolDetail extends Protocol {
  pages: ProtocolPage[]
}

export interface ProtocolList {
  items: Protocol[]
  count: number
}

export interface ProtocolUpload {
  file: File
  sourceUrl: string
  title: string
}

/** The API sends `detail` as a sentence, or as a list of field errors (422). */
async function errorMessage(response: Response): Promise<string> {
  const fallback = `Backend answered ${response.status}`
  try {
    const { detail } = (await response.json()) as { detail?: string | { msg: string }[] }
    if (typeof detail === 'string') return detail
    return detail?.map((item) => item.msg).join('. ') || fallback
  } catch {
    return fallback
  }
}

export async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init)
  if (!response.ok) throw new Error(await errorMessage(response))
  return (await response.json()) as T
}

export function fetchProtocols(
  limit: number,
  offset: number,
  signal?: AbortSignal,
): Promise<ProtocolList> {
  return request(`/api/protocols?limit=${limit}&offset=${offset}`, { signal })
}

export function fetchProtocol(id: number, signal?: AbortSignal): Promise<ProtocolDetail> {
  return request(`/api/protocols/${id}`, { signal })
}

export function uploadProtocol(upload: ProtocolUpload): Promise<Protocol> {
  const body = new FormData()
  body.append('file', upload.file)
  body.append('source_url', upload.sourceUrl)
  body.append('title', upload.title)
  return request('/api/protocols', { method: 'POST', body })
}
