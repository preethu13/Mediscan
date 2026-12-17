import { demoBackend } from './demo-backend'
import { buildPreviewHtml } from './demo-preview'
import type { ExportFormat, HealthResponse, JobDetail, JobSummary, Prescription, TemplateName } from './types'

export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, init)
  } catch {
    throw new ApiError(0, 'network_error', 'Network error — could not reach the backend.')
  }
  if (!res.ok) {
    let message = `Request failed (${res.status}).`
    let code = 'http_error'
    try {
      const body = await res.json()
      if (body?.message) message = body.message
      if (body?.code) code = body.code
    } catch {}
    throw new ApiError(res.status, code, message)
  }
  return res.json() as Promise<T>
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body),
})

export function createApi(demo: boolean) {
  if (demo) {
    return {
      health: demoBackend.health,
      listJobs: demoBackend.listJobs,
      getJob: demoBackend.getJob,
      createJob: demoBackend.createJob,
      patchJob: demoBackend.patchJob,
      retryJob: demoBackend.retryJob,
      deleteJob: demoBackend.deleteJob,
      originalUrl: (id: string, _page?: number) => demoBackend.originalUrl(id),
      thumbnailUrl: (id: string) => demoBackend.originalUrl(id),
      preview: (id: string, template: TemplateName, _v: number) => ({
        srcDoc: buildPreviewHtml(demoBackend.rx(id), template),
      }),
      download: async (_id: string, _format: ExportFormat, _template: TemplateName) => {
        throw new ApiError(0, 'demo', 'Downloads need the live backend — demo mode can only preview.')
      },
    }
  }
  return {
    health: () => request<HealthResponse>('/healthz'),
    listJobs: (limit = 50) => request<JobSummary[]>(`/api/jobs?limit=${limit}`),
    getJob: (id: string) => request<JobDetail>(`/api/jobs/${id}`),
    createJob: (file: File) => {
      const form = new FormData()
      form.append('file', file)
      return request<{ job_id: string }>('/api/jobs', { method: 'POST', body: form })
    },
    patchJob: (id: string, body: { edited_json?: Prescription; template?: TemplateName }) =>
      request<JobDetail>(`/api/jobs/${id}`, json('PATCH', body)),
    retryJob: (id: string) => request<{ job_id: string }>(`/api/jobs/${id}/retry`, json('POST')),
    deleteJob: (id: string) => request<{ deleted: boolean; job_id: string }>(`/api/jobs/${id}`, json('DELETE')),
    originalUrl: (id: string, page?: number) =>
      page === undefined ? `/api/jobs/${id}/original` : `/api/jobs/${id}/original?page=${page}`,
    thumbnailUrl: (id: string) => `/api/jobs/${id}/original?page=0`,
    preview: (id: string, template: TemplateName, v: number) => ({
      src: `/api/jobs/${id}/preview?template=${template}&v=${v}`,
    }),
    download: async (id: string, format: ExportFormat, template: TemplateName) => {
      const a = document.createElement('a')
      a.href = `/api/jobs/${id}/download?format=${format}&template=${template}`
      a.rel = 'noopener'
      document.body.appendChild(a)
      a.click()
      a.remove()
    },
  }
}

export type Api = ReturnType<typeof createApi>
