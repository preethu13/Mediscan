export type JobStatus = 'queued' | 'preprocessing' | 'extracting' | 'ready' | 'failed'
export type TemplateName = 'plain' | 'classic' | 'modern' | 'custom'
export type ExportFormat = 'pdf' | 'docx' | 'jpg'

export type CustomSectionId =
  | 'header'
  | 'patient'
  | 'clinical_findings'
  | 'diagnosis'
  | 'medicines'
  | 'investigations'
  | 'advice'
  | 'follow_up'
  | 'signature'

export interface CustomSectionConfig {
  id: CustomSectionId
  label: string
  visible: boolean
}

export interface CustomTemplateConfig {
  name: string
  clinic_title: string | null
  subtitle: string | null
  doctor_line: string | null
  contact_line: string | null
  footer_note: string | null
  signature_text: string | null
  logo_data_url: string | null
  banner_data_url: string | null
  header_align: 'left' | 'center' | 'split'
  logo_position: 'left' | 'center' | 'right'
  logo_size_px: number
  accent_color: string
  font_family: 'sans' | 'serif'
  medicines_style: 'table' | 'list'
  use_rx_header_fallback: boolean
  sections: CustomSectionConfig[]
}

export interface SavedCustomTemplate {
  id: string
  config: CustomTemplateConfig
  updated_at: string
}

export const DEFAULT_CUSTOM_TEMPLATE: CustomTemplateConfig = {
  name: 'My Clinic Template',
  clinic_title: null,
  subtitle: null,
  doctor_line: null,
  contact_line: null,
  footer_note: null,
  signature_text: null,
  logo_data_url: null,
  banner_data_url: null,
  header_align: 'split',
  logo_position: 'left',
  logo_size_px: 64,
  accent_color: '#0B7A75',
  font_family: 'sans',
  medicines_style: 'table',
  use_rx_header_fallback: true,
  sections: [
    { id: 'header', label: 'Clinic Header', visible: true },
    { id: 'patient', label: 'Patient Details', visible: true },
    { id: 'clinical_findings', label: 'Clinical Notes', visible: true },
    { id: 'diagnosis', label: 'Diagnosis', visible: true },
    { id: 'medicines', label: 'Rx — Medications', visible: true },
    { id: 'investigations', label: 'Investigations', visible: true },
    { id: 'advice', label: 'Advice', visible: true },
    { id: 'follow_up', label: 'Follow-up', visible: true },
    { id: 'signature', label: 'Doctor Signature', visible: true },
  ],
}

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
  confidence_score?: number | null
  unreadable_notes: string[]
}

export interface JobSummary {
  id: string
  status: JobStatus
  original_name: string
  template: TemplateName
  custom_template_id?: string | null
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
  custom_template_id?: string | null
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
