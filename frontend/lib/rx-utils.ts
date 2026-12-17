import type { Prescription } from './types'

export function parseUtc(value: string): Date {
  const hasZone = /([zZ]|[+-]\d{2}:?\d{2})$/.test(value.trim())
  return new Date(hasZone ? value : `${value.trim().replace(' ', 'T')}Z`)
}

const dateFormatter = new Intl.DateTimeFormat(undefined, {
  month: 'short',
  day: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
})

export function formatTimestamp(value: string): string {
  const d = parseUtc(value)
  return Number.isNaN(d.getTime()) ? value : dateFormatter.format(d)
}

export function formatElapsed(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000))
  const m = Math.floor(total / 60)
  const s = total % 60
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

const scalar = (v: string | null | undefined): string | null =>
  v == null || v.trim() === '' ? null : v

const list = (items: string[] | null | undefined): string[] =>
  (items ?? []).map((x) => x.trim()).filter((x) => x !== '')

export function normalizePrescription(rx: Prescription): Prescription {
  const raw = rx.raw_transcription == null ? null : rx.raw_transcription.trimEnd()
  return {
    ...rx,
    date: scalar(rx.date),
    diagnosis: scalar(rx.diagnosis),
    advice: scalar(rx.advice),
    follow_up: scalar(rx.follow_up),
    raw_transcription: raw === '' ? null : raw,
    raw_header: list(rx.raw_header),
    clinical_findings: list(rx.clinical_findings),
    investigations: list(rx.investigations),
    unreadable_notes: list(rx.unreadable_notes),
    patient: {
      name: scalar(rx.patient.name),
      age: scalar(rx.patient.age),
      sex: scalar(rx.patient.sex),
      weight: scalar(rx.patient.weight),
      id_label: scalar(rx.patient.id_label),
      id_no: scalar(rx.patient.id_no),
    },
    doctor: {
      name: scalar(rx.doctor.name),
      qualification: scalar(rx.doctor.qualification),
      registration_no: scalar(rx.doctor.registration_no),
      clinic: scalar(rx.doctor.clinic),
      address: scalar(rx.doctor.address),
      phone: scalar(rx.doctor.phone),
    },
    medicines: rx.medicines.map((m) => ({
      name: scalar(m.name),
      strength: scalar(m.strength),
      form: scalar(m.form),
      dose: scalar(m.dose),
      frequency: scalar(m.frequency),
      duration: scalar(m.duration),
      route: scalar(m.route),
      instructions: scalar(m.instructions),
      uncertain: Boolean(m.uncertain),
    })),
    document_blocks: rx.document_blocks.map((b) => ({
      ...b,
      text: b.text ?? '',
      indent: Math.min(6, Math.max(0, Math.round(Number(b.indent) || 0))),
      group: scalar(b.group),
    })),
  }
}

export function moveItem<T>(arr: T[], index: number, delta: number): T[] {
  const target = index + delta
  if (target < 0 || target >= arr.length) return arr
  const next = [...arr]
  const [item] = next.splice(index, 1)
  next.splice(target, 0, item)
  return next
}
