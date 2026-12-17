import type {
  CustomTemplateConfig,
  HealthResponse,
  JobDetail,
  JobStatus,
  JobSummary,
  Prescription,
  SavedCustomTemplate,
  TemplateName,
} from './types'
import { DEFAULT_CUSTOM_TEMPLATE } from './types'

interface DemoJob {
  id: string
  name: string
  mime: string
  template: TemplateName
  customTemplateId?: string | null
  rx: Prescription
  originalUrl: string
  startedAt: number
  createdAt: string
  updatedAt: string
  fail: boolean
}

const samplePrescription = (): Prescription => ({
  date: '14/12/2026',
  raw_header: ['Sunrise Clinic', 'Dr. Ananya Rao, MBBS, MD (General Medicine)', 'Reg. No. KMC 45821'],
  patient: { name: 'Rahul Verma', age: '42 Y', sex: 'M', weight: '74 kg', id_label: 'UHID', id_no: '10193' },
  doctor: {
    name: 'Dr. Ananya Rao',
    qualification: 'MBBS, MD (General Medicine)',
    registration_no: 'KMC 45821',
    clinic: 'Sunrise Clinic',
    address: '12 Lake View Road, Bengaluru',
    phone: '+91 80 4123 5566',
  },
  clinical_findings: ['C/o fever x 3 days, sore throat', 'O/E: Throat congested', 'BP 128/82 mmHg', 'PR 92/min'],
  diagnosis: 'Acute pharyngitis',
  medicines: [
    { name: 'Amoxicillin', strength: '500 mg', form: 'Tab', dose: '1 tab', frequency: '1-0-1', duration: '5 days', route: 'Oral', instructions: 'After food', uncertain: false },
    { name: 'Paracetamol', strength: '650 mg', form: 'Tab', dose: '1 tab', frequency: 'SOS', duration: '3 days', route: 'Oral', instructions: 'If fever > 100°F', uncertain: false },
    { name: 'Pantoprazole', strength: '40 mg', form: 'Cap', dose: '1 cap', frequency: '1-0-0', duration: '5 days', route: 'Oral', instructions: 'Before breakfast', uncertain: true },
    { name: 'Chlorhexidine gargle', strength: null, form: 'Mouthwash', dose: '10 ml', frequency: '1-1-1', duration: '5 days', route: 'Gargle', instructions: 'Dilute with water', uncertain: false },
  ],
  investigations: ['CBC', 'CRP'],
  advice: 'Warm saline gargles. Plenty of oral fluids. Avoid cold beverages.',
  follow_up: 'Review after 5 days or earlier if symptoms worsen.',
  raw_transcription: null,
  document_blocks: [
    { text: 'Sunrise Clinic', align: 'center', size: 'lg', bold: true, indent: 0 },
    { text: 'Dr. Ananya Rao, MBBS, MD', align: 'center', size: 'sm', bold: false, indent: 0 },
    { text: '', align: 'left', size: 'md', bold: false, indent: 0 },
    { text: 'Name: Rahul Verma    42/M    UHID 10193', align: 'left', size: 'md', bold: false, indent: 0 },
    { text: 'Date: 14/12/2026', align: 'right', size: 'sm', bold: false, indent: 0 },
    { text: 'C/o fever x 3 days, sore throat', align: 'left', size: 'md', bold: false, indent: 0 },
    { text: 'Rx', align: 'left', size: 'lg', bold: true, indent: 0 },
    { text: '1. Tab Amoxicillin 500 mg   1-0-1 x 5d', align: 'left', size: 'md', bold: false, indent: 1 },
    { text: '2. Tab Paracetamol 650 mg   SOS', align: 'left', size: 'md', bold: false, indent: 1 },
    { text: '3. Cap Pantoprazole 40 mg   1-0-0 x 5d', align: 'left', size: 'md', bold: false, indent: 1 },
    { text: '4. Chlorhexidine gargle   1-1-1', align: 'left', size: 'md', bold: false, indent: 1 },
  ],
  legibility: 'medium',
  unreadable_notes: ['Line 3 of medicines: strength partially obscured — read as 40 mg.'],
})

const jobs = new Map<string, DemoJob>()
let seeded = false
let customTemplate: CustomTemplateConfig = JSON.parse(JSON.stringify(DEFAULT_CUSTOM_TEMPLATE))
let savedTemplates: SavedCustomTemplate[] = []

function seed() {
  if (seeded) return
  seeded = true
  const now = Date.now()
  const mk = (id: string, name: string, ago: number, fail = false) => {
    const created = new Date(now - ago).toISOString()
    jobs.set(id, {
      id,
      name,
      mime: 'image/png',
      template: 'plain',
      rx: samplePrescription(),
      originalUrl: '/demo/prescription.png',
      startedAt: now - ago,
      createdAt: created,
      updatedAt: created,
      fail,
    })
  }
  mk('demo-blurry', 'blurry-night-photo.jpg', 1000 * 60 * 60 * 26, true)
  mk('demo-sunrise', 'sunrise-clinic-rx.png', 1000 * 60 * 42)
}

function statusOf(job: DemoJob): JobStatus {
  const t = Date.now() - job.startedAt
  if (t < 1500) return 'queued'
  if (t < 3800) return 'preprocessing'
  if (t < 7000) return 'extracting'
  return job.fail ? 'failed' : 'ready'
}

const delay = (ms = 250) => new Promise((r) => setTimeout(r, ms))

function err(status: number, code: string, message: string) {
  return Object.assign(new Error(message), { status, code })
}

function get(id: string) {
  seed()
  const job = jobs.get(id)
  if (!job) throw err(404, 'job_not_found', 'Prescription not found.')
  return job
}

function summary(job: DemoJob): JobSummary {
  const status = statusOf(job)
  return {
    id: job.id,
    status,
    original_name: job.name,
    template: job.template,
    custom_template_id: job.customTemplateId ?? null,
    created_at: job.createdAt,
    updated_at: job.updatedAt,
    page_count: 1,
    error: status === 'failed' ? 'The image was too blurry to read reliably. Try retrying or upload a sharper photo.' : null,
  }
}

function detail(job: DemoJob): JobDetail {
  const s = summary(job)
  return {
    ...s,
    mime: job.mime,
    edited_json: s.status === 'ready' ? job.rx : null,
    backend: 'demo',
    model: 'demo-extractor',
    duration_ms: s.status === 'ready' ? 7000 : null,
    hosted_backend: false,
  }
}

export const demoBackend = {
  async health(): Promise<HealthResponse> {
    return { status: 'ok', backend: 'ollama', model: 'demo-extractor', extractor_reachable: true, storage_backend: 'local', hosted_backend: false }
  },
  async listJobs(): Promise<JobSummary[]> {
    seed()
    await delay(350)
    return [...jobs.values()].sort((a, b) => b.createdAt.localeCompare(a.createdAt)).map(summary)
  },
  async getJob(id: string): Promise<JobDetail> {
    await delay(120)
    return detail(get(id))
  },
  async createJob(file: File): Promise<{ job_id: string }> {
    seed()
    await delay(700)
    const id = `demo-${Math.random().toString(36).slice(2, 9)}`
    const created = new Date().toISOString()
    jobs.set(id, {
      id,
      name: file.name,
      mime: file.type || 'image/png',
      template: 'plain',
      rx: samplePrescription(),
      originalUrl: file.type.startsWith('image/') ? URL.createObjectURL(file) : '/demo/prescription.png',
      startedAt: Date.now(),
      createdAt: created,
      updatedAt: created,
      fail: false,
    })
    return { job_id: id }
  },
  async patchJob(
    id: string,
    body: { edited_json?: Prescription; template?: TemplateName; custom_template_id?: string | null },
  ) {
    const job = get(id)
    if (statusOf(job) !== 'ready') throw err(409, 'job_not_ready', 'Job is not ready yet.')
    await delay(200)
    if (body.edited_json) job.rx = body.edited_json
    if (body.template) {
      job.template = body.template
      if (body.template !== 'custom' && body.custom_template_id === undefined) {
        job.customTemplateId = null
      }
    }
    if (body.custom_template_id !== undefined) {
      job.customTemplateId = body.custom_template_id
    }
    job.updatedAt = new Date().toISOString()
    return detail(job)
  },
  async retryJob(id: string) {
    const job = get(id)
    job.startedAt = Date.now()
    job.fail = false
    return { job_id: id }
  },
  async deleteJob(id: string) {
    get(id)
    jobs.delete(id)
    return { deleted: true, job_id: id }
  },
  originalUrl(id: string) {
    return jobs.get(id)?.originalUrl ?? '/demo/prescription.png'
  },
  rx(id: string) {
    return get(id).rx
  },
  customTemplateSnapshot(id?: string | null): CustomTemplateConfig {
    if (id) {
      const found = savedTemplates.find((t) => t.id === id)
      if (found) return found.config
    }
    return customTemplate
  },
  async getCustomTemplate(): Promise<CustomTemplateConfig> {
    await delay(100)
    return JSON.parse(JSON.stringify(customTemplate))
  },
  async saveCustomTemplate(cfg: CustomTemplateConfig): Promise<CustomTemplateConfig> {
    await delay(150)
    customTemplate = JSON.parse(JSON.stringify(cfg))
    return JSON.parse(JSON.stringify(customTemplate))
  },
  async resetCustomTemplate(): Promise<CustomTemplateConfig> {
    await delay(120)
    customTemplate = JSON.parse(JSON.stringify(DEFAULT_CUSTOM_TEMPLATE))
    return JSON.parse(JSON.stringify(customTemplate))
  },
  async listSavedTemplates(): Promise<SavedCustomTemplate[]> {
    await delay(80)
    return JSON.parse(JSON.stringify(savedTemplates))
  },
  async createSavedTemplate(cfg: CustomTemplateConfig): Promise<SavedCustomTemplate> {
    await delay(120)
    const entry: SavedCustomTemplate = {
      id: `tpl-${Math.random().toString(36).slice(2, 10)}`,
      config: JSON.parse(JSON.stringify(cfg)),
      updated_at: new Date().toISOString(),
    }
    savedTemplates = [entry, ...savedTemplates]
    return JSON.parse(JSON.stringify(entry))
  },
  async updateSavedTemplate(id: string, cfg: CustomTemplateConfig): Promise<SavedCustomTemplate> {
    await delay(120)
    const idx = savedTemplates.findIndex((t) => t.id === id)
    if (idx === -1) throw err(404, 'template_not_found', 'Saved template not found.')
    const entry: SavedCustomTemplate = {
      id,
      config: JSON.parse(JSON.stringify(cfg)),
      updated_at: new Date().toISOString(),
    }
    savedTemplates[idx] = entry
    return JSON.parse(JSON.stringify(entry))
  },
  async deleteSavedTemplate(id: string): Promise<{ deleted: boolean; id: string }> {
    await delay(100)
    savedTemplates = savedTemplates.filter((t) => t.id !== id)
    for (const j of jobs.values()) {
      if (j.customTemplateId === id) j.customTemplateId = null
    }
    return { deleted: true, id }
  },
  async uploadTemplateImage(file: File, _kind: 'logo' | 'banner'): Promise<{ data_url: string }> {
    const data_url = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader()
      reader.onload = () => resolve(String(reader.result || ''))
      reader.onerror = () => reject(err(400, 'invalid_image', 'Failed to read image file.'))
      reader.readAsDataURL(file)
    })
    return { data_url }
  },
}
