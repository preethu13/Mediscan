'use client'

import { AlertTriangle, ArrowDown, ArrowUp, Trash2 } from 'lucide-react'
import { useId } from 'react'
import type { Medicine } from '@/lib/types'
import { cn } from '@/lib/utils'
import { TextField } from './fields'

interface MedicineCardProps {
  med: Medicine
  index: number
  total: number
  onChange: (m: Medicine) => void
  onMove: (delta: number) => void
  onRemove: () => void
}

const FIELDS: { key: keyof Omit<Medicine, 'uncertain' | 'name'>; label: string }[] = [
  { key: 'strength', label: 'Strength' },
  { key: 'form', label: 'Form' },
  { key: 'dose', label: 'Dose' },
  { key: 'frequency', label: 'Frequency' },
  { key: 'duration', label: 'Duration' },
  { key: 'route', label: 'Route' },
]

export function MedicineCard({ med, index, total, onChange, onMove, onRemove }: MedicineCardProps) {
  const flagId = useId()
  const set = (key: keyof Medicine, v: string) => onChange({ ...med, [key]: v })

  return (
    <article
      className={cn(
        'relative flex flex-col gap-3 overflow-hidden rounded-xl border p-3 transition-colors md:p-4',
        med.uncertain ? 'border-accent/60 bg-accent/8' : 'border-border bg-background/40',
      )}
    >
      <header className="flex flex-wrap items-center gap-2">
        <span className="flex h-7 items-center gap-1.5 rounded-full bg-primary/12 pr-2.5 pl-1 text-xs font-semibold text-primary">
          <span className="flex h-5 w-8 overflow-hidden rounded-full">
            <span className="flex-1 bg-primary" />
            <span className="flex-1 bg-accent" />
          </span>
          #{index + 1}
        </span>
        {med.uncertain && (
          <span
            className="inline-flex items-center gap-1 rounded-full bg-accent px-2 py-0.5 text-xs font-semibold text-accent-foreground"
            title="The extractor was not confident about this medicine — check it against the original."
          >
            <AlertTriangle className="size-3" aria-hidden /> Verify
          </span>
        )}
        <div className="ml-auto flex items-center gap-1">
          <label htmlFor={flagId} className="mr-1 flex cursor-pointer items-center gap-1.5 text-xs text-muted-foreground">
            <input id={flagId} type="checkbox" checked={med.uncertain} onChange={(e) => onChange({ ...med, uncertain: e.target.checked })} className="size-3.5 accent-[var(--accent)]" />
            Flag uncertain
          </label>
          <button type="button" aria-label={`Move medicine ${index + 1} up`} disabled={index === 0} onClick={() => onMove(-1)} className="flex size-7 items-center justify-center rounded-lg hover:bg-muted disabled:opacity-30">
            <ArrowUp className="size-3.5" />
          </button>
          <button type="button" aria-label={`Move medicine ${index + 1} down`} disabled={index === total - 1} onClick={() => onMove(1)} className="flex size-7 items-center justify-center rounded-lg hover:bg-muted disabled:opacity-30">
            <ArrowDown className="size-3.5" />
          </button>
          <button type="button" onClick={onRemove} className="inline-flex h-7 items-center gap-1 rounded-lg px-2 text-xs font-medium text-muted-foreground hover:bg-destructive/10 hover:text-destructive">
            <Trash2 className="size-3.5" aria-hidden /> Remove
          </button>
        </div>
      </header>
      <TextField label="Medicine name" value={med.name} onChange={(v) => set('name', v)} placeholder="e.g. Amoxicillin" />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {FIELDS.map((f) => (
          <TextField key={f.key} label={f.label} value={med[f.key]} onChange={(v) => set(f.key, v)} />
        ))}
      </div>
      <TextField label="Instructions" value={med.instructions} onChange={(v) => set('instructions', v)} placeholder="e.g. After food" />
    </article>
  )
}
