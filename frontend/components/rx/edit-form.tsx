'use client'

import { AlertTriangle, ClipboardList, Eye, FileText, Pill, Plus, Stethoscope, User } from 'lucide-react'
import { useEffect, useId, useState } from 'react'
import { moveItem } from '@/lib/rx-utils'
import { syncDocumentBlocksEdit, syncStructuredEditToBlocks } from '@/lib/rx-sync'
import { EMPTY_MEDICINE, type Doctor, type Patient, type Prescription } from '@/lib/types'
import { cn } from '@/lib/utils'
import { DocumentBlocksEditor } from './document-blocks-editor'
import { inputClass, Section, SmallButton, TextArea, TextField } from './fields'
import { MedicineCard } from './medicine-card'

type Update = (fn: (rx: Prescription) => Prescription) => void

const LEGIBILITY: Prescription['legibility'][] = ['high', 'medium', 'low']

function InvestigationsInput({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const id = useId()
  const joined = value.join(', ')
  const [text, setText] = useState(joined)
  const [focused, setFocused] = useState(false)

  useEffect(() => {
    if (!focused) setText(joined)
  }, [focused, joined])

  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-xs font-medium text-muted-foreground">
        Investigations <span className="font-normal opacity-70">· comma separated</span>
      </label>
      <input
        id={id}
        className={inputClass}
        value={text}
        placeholder="CBC, LFT, X-ray chest"
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        onChange={(e) => {
          setText(e.target.value)
          onChange(e.target.value.split(',').map((s) => s.trim()))
        }}
      />
    </div>
  )
}

export function EditForm({ rx, update }: { rx: Prescription; update: Update }) {
  const updateStructured = (fn: (rx: Prescription) => Prescription) =>
    update((prev) => syncStructuredEditToBlocks(prev, fn(prev)))
  const setPatient = (k: keyof Patient, v: string) =>
    updateStructured((r) => ({ ...r, patient: { ...r.patient, [k]: v } }))
  const setDoctor = (k: keyof Doctor, v: string) =>
    updateStructured((r) => ({ ...r, doctor: { ...r.doctor, [k]: v } }))
  const lines = (arr: string[]) => arr.join('\n')
  const split = (v: string) => v.split('\n')

  const totalMeds = rx.medicines.length
  const uncertainMeds = rx.medicines.filter((m) => m.uncertain).length
  const certainMeds = totalMeds - uncertainMeds
  const hasRealScore = typeof rx.confidence_score === 'number'
  const basePct = hasRealScore
    ? Math.round(rx.confidence_score! * 100)
    : rx.legibility === 'high'
      ? 90
      : rx.legibility === 'medium'
        ? 72
        : 45
  const penalty =
    !hasRealScore && totalMeds > 0
      ? Math.round((uncertainMeds / totalMeds) * 20)
      : 0
  const displayPct = Math.max(0, Math.min(100, basePct - penalty))
  const toneClass =
    displayPct >= 85
      ? 'bg-emerald-500 text-emerald-600 dark:text-emerald-400'
      : displayPct >= 65
        ? 'bg-amber-500 text-amber-600 dark:text-amber-400'
        : 'bg-destructive text-destructive'
  const barBg =
    displayPct >= 85
      ? 'bg-emerald-500'
      : displayPct >= 65
        ? 'bg-amber-500'
        : 'bg-destructive'

  return (
    <div className="flex flex-col gap-4">
      <Section
        icon={<Eye className="size-4" />}
        title="Legibility & Confidence"
        action={
          <div role="radiogroup" aria-label="Page legibility" className="flex rounded-lg border border-border bg-muted p-0.5">
            {LEGIBILITY.map((l) => (
              <button
                key={l}
                type="button"
                role="radio"
                aria-checked={rx.legibility === l}
                onClick={() => update((r) => ({ ...r, legibility: l }))}
                className={cn('rounded-md px-2.5 py-1 text-xs font-medium capitalize transition', rx.legibility === l ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground')}
              >
                {l}
              </button>
            ))}
          </div>
        }
      >
        <div className="flex flex-col gap-2 rounded-xl border border-border/80 bg-background/60 p-3">
          <div className="flex items-center justify-between gap-2 text-xs">
            <span className="font-medium text-foreground">
              {hasRealScore ? 'OCR confidence' : 'Estimated confidence'}
            </span>
            <span className={cn('font-mono text-sm font-semibold tabular-nums', toneClass.split(' ').slice(1).join(' '))}>
              {displayPct}%
            </span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuenow={displayPct} aria-valuemin={0} aria-valuemax={100}>
            <div className={cn('h-full rounded-full transition-all duration-300', barBg)} style={{ width: `${displayPct}%` }} />
          </div>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
            <span>
              {totalMeds === 0
                ? 'No medications extracted'
                : `${certainMeds}/${totalMeds} meds clear${uncertainMeds > 0 ? ` · ${uncertainMeds} to verify` : ''}`}
            </span>
            <span>·</span>
            <span>
              {rx.unreadable_notes.length === 0
                ? '0 warnings'
                : `${rx.unreadable_notes.length} note${rx.unreadable_notes.length === 1 ? '' : 's'} flagged`}
            </span>
          </div>
          <p className="text-[11px] leading-snug text-muted-foreground/80">
            {hasRealScore
              ? 'Average character confidence reported by OCR — not verified clinical accuracy.'
              : 'Estimated from page legibility and flagged fields — not verified clinical accuracy.'}
          </p>
        </div>

        {rx.unreadable_notes.length > 0 ? (
          <div role="alert" className="flex gap-3 rounded-xl border border-accent/40 bg-accent/10 p-3 text-sm">
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-accent" aria-hidden />
            <ul className="flex flex-col gap-1 leading-relaxed">
              {rx.unreadable_notes.map((n, i) => (
                <li key={i}>{n}</li>
              ))}
            </ul>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">No unreadable sections were reported.</p>
        )}
      </Section>

      <Section
        icon={<FileText className="size-4" />}
        title="As-written layout"
        delay={50}
        action={
          <SmallButton
            onClick={() =>
              update((r) => ({ ...r, document_blocks: [...r.document_blocks, { text: '', align: 'left', size: 'md', bold: false, indent: 0, group: null }] }))
            }
          >
            <Plus className="size-3.5" aria-hidden /> Add Line
          </SmallButton>
        }
      >
        <p className="-mt-2 text-xs text-muted-foreground">Controls the &ldquo;Exact (As Written)&rdquo; template.</p>
        {rx.document_blocks.length > 0 ? (
          <DocumentBlocksEditor
            blocks={rx.document_blocks}
            onChange={(b) => update((r) => syncDocumentBlocksEdit(r, b))}
          />
        ) : (
          <TextArea label="Raw transcription" rows={8} mono value={rx.raw_transcription ?? ''} onChange={(v) => update((r) => ({ ...r, raw_transcription: v }))} />
        )}
        <div className="grid gap-3 md:grid-cols-2">
          <TextArea label="Header lines" hint="one per line" value={lines(rx.raw_header)} onChange={(v) => updateStructured((r) => ({ ...r, raw_header: split(v) }))} />
          <TextArea label="Clinical findings" hint="C/o, O/E, BP, PR…" value={lines(rx.clinical_findings)} onChange={(v) => updateStructured((r) => ({ ...r, clinical_findings: split(v) }))} />
        </div>
      </Section>

      <Section icon={<User className="size-4" />} title="Patient" delay={100}>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
          <TextField className="col-span-2 md:col-span-3" label="Name" value={rx.patient.name} onChange={(v) => setPatient('name', v)} />
          <TextField label="Age" value={rx.patient.age} onChange={(v) => setPatient('age', v)} />
          <TextField label="Sex" value={rx.patient.sex} onChange={(v) => setPatient('sex', v)} />
          <TextField label="Weight" value={rx.patient.weight} onChange={(v) => setPatient('weight', v)} />
          <TextField label="ID label" placeholder="UHID/IP No." value={rx.patient.id_label} onChange={(v) => setPatient('id_label', v)} />
          <TextField label="ID value" value={rx.patient.id_no} onChange={(v) => setPatient('id_no', v)} />
          <TextField label="Date" value={rx.date} onChange={(v) => updateStructured((r) => ({ ...r, date: v }))} />
          <TextField className="col-span-2 md:col-span-3" label="Diagnosis / Imp" value={rx.diagnosis} onChange={(v) => updateStructured((r) => ({ ...r, diagnosis: v }))} />
        </div>
      </Section>

      <Section icon={<Stethoscope className="size-4" />} title="Doctor & clinic" delay={150}>
        <div className="grid gap-3 md:grid-cols-2">
          <TextField label="Doctor name" value={rx.doctor.name} onChange={(v) => setDoctor('name', v)} />
          <TextField label="Qualification" value={rx.doctor.qualification} onChange={(v) => setDoctor('qualification', v)} />
          <TextField label="Registration no." value={rx.doctor.registration_no} onChange={(v) => setDoctor('registration_no', v)} />
          <TextField label="Clinic / Hospital" value={rx.doctor.clinic} onChange={(v) => setDoctor('clinic', v)} />
          <TextField label="Phone" value={rx.doctor.phone} onChange={(v) => setDoctor('phone', v)} />
          <TextField label="Address" value={rx.doctor.address} onChange={(v) => setDoctor('address', v)} />
        </div>
      </Section>

      <Section
        icon={<Pill className="size-4" />}
        title={`Medications (${rx.medicines.length})`}
        delay={200}
        action={
          <SmallButton onClick={() => updateStructured((r) => ({ ...r, medicines: [...r.medicines, { ...EMPTY_MEDICINE }] }))}>
            <Plus className="size-3.5" aria-hidden /> Add Medicine
          </SmallButton>
        }
      >
        {rx.medicines.length === 0 ? (
          <p className="rounded-xl border border-dashed border-border py-6 text-center text-sm text-muted-foreground">No medicines extracted. Add one manually.</p>
        ) : (
          <div className="flex flex-col gap-3">
            {rx.medicines.map((med, i) => (
              <MedicineCard
                key={i}
                med={med}
                index={i}
                total={rx.medicines.length}
                onChange={(m) => updateStructured((r) => ({ ...r, medicines: r.medicines.map((x, idx) => (idx === i ? m : x)) }))}
                onMove={(d) => updateStructured((r) => ({ ...r, medicines: moveItem(r.medicines, i, d) }))}
                onRemove={() => updateStructured((r) => ({ ...r, medicines: r.medicines.filter((_, idx) => idx !== i) }))}
              />
            ))}
          </div>
        )}
      </Section>

      <Section icon={<ClipboardList className="size-4" />} title="Investigations & advice" delay={250}>
        <InvestigationsInput value={rx.investigations} onChange={(v) => updateStructured((r) => ({ ...r, investigations: v }))} />
        <TextArea label="Advice" value={rx.advice ?? ''} onChange={(v) => updateStructured((r) => ({ ...r, advice: v }))} />
        <TextArea label="Follow-up" rows={2} value={rx.follow_up ?? ''} onChange={(v) => updateStructured((r) => ({ ...r, follow_up: v }))} />
      </Section>
    </div>
  )
}
