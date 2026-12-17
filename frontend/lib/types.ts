export type JobStatus = 'queued' | 'preprocessing' | 'extracting' | 'ready' | 'failed'
export type TemplateName = 'plain' | 'classic' | 'modern'
export type ExportFormat = 'pdf' | 'docx' | 'jpg'

export interface DocumentBlock {
  text: string
  align: 'left' | 'center' | 'right'
  size: 'xs' | 'sm' | 'md' | 'lg'
  bold: boolean
  indent: number
  group?: string | null
}

export interface Patient {
  name: string | null
  age: string | null
  sex: string | null
  weight: string | null
  id_label: string | null
  id_no: string | null
}

export interface Doctor {
  name: string | null
  qualification: string | null
  registration_no: string | null
  clinic: string | null
  address: string | null
  phone: string | null
}

export interface Medicine {
  name: string | null
  strength: string | null
  form: string | null
  dose: string | null
  frequency: string | null
  duration: string | null
  route: string | null
  instructions: string | null
  uncertain: boolean
}

export interface Prescription {
  date: string | null
  raw_header: string[]
  patient: Patient
  doctor: Doctor
  clinical_findings: string[]
  diagnosis: string | null
  medicines: Medicine[]
  investigations: string[]
  advice: string | null
  follow_up: string | null
  raw_transcription: string | null
  document_blocks: DocumentBlock[]
  legibility: 'high' | 'medium' | 'low'
  unreadable_notes: string[]
}

export interface JobSummary {
  id: string
  status: JobStatus
  original_name: string
  template: TemplateName
  created_at: string
  updated_at: string
  page_count: number
  error: string | null
}

export interface JobDetail {
  id: string
  status: JobStatus
  original_name: string
  mime: string
  template: TemplateName
  edited_json: Prescription | null
  error: string | null
  backend: string | null
  model: string | null
  duration_ms: number | null
  page_count: number
  hosted_backend: boolean
  created_at: string
  updated_at: string
}

export interface HealthResponse {
  status: 'ok' | 'degraded'
  backend: string
  model: string
  extractor_reachable: boolean
  storage_backend: 'local' | 's3'
  hosted_backend: boolean
  max_upload_mb?: number
}

export interface ApiErrorResponse {
  code: string
  message: string
  job_id: string | null
}

export type View = 'upload' | 'processing' | 'result'
export type SaveStatus = 'idle' | 'saving' | 'saved' | 'error'

export const EMPTY_MEDICINE: Medicine = {
  name: null,
  strength: null,
  form: null,
  dose: null,
  frequency: null,
  duration: null,
  route: null,
  instructions: null,
  uncertain: false,
}
