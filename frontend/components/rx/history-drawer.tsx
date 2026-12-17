'use client'

import { Trash2, TriangleAlert, X } from 'lucide-react'
import { useEffect } from 'react'
import { formatTimestamp } from '@/lib/rx-utils'
import type { JobSummary } from '@/lib/types'
import { JobThumb } from './job-thumb'
import { StatusBadge } from './status-badge'

function useEscape(active: boolean, onClose: () => void) {
  useEffect(() => {
    if (!active) return
    const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [active, onClose])
}

interface DrawerProps {
  open: boolean
  history?: JobSummary[]
  loading: boolean
  thumbUrl: (id: string) => string
  onClose: () => void
  onOpenJob: (id: string) => void
  onDelete: (job: JobSummary) => void
  modalOpen: boolean
}

export function HistoryDrawer({ open, history, loading, thumbUrl, onClose, onOpenJob, onDelete, modalOpen }: DrawerProps) {
  useEscape(open && !modalOpen, onClose)
  if (!open) return null
  return (
    <div className="fixed inset-0 z-40">
      <button type="button" aria-label="Close history" onClick={onClose} className="absolute inset-0 animate-in bg-foreground/30 backdrop-blur-sm fade-in" />
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="history-title"
        className="absolute inset-y-0 right-0 flex w-full max-w-md animate-in flex-col border-l border-border bg-background shadow-2xl duration-300 slide-in-from-right"
      >
        <div className="flex items-center justify-between border-b border-border px-5 py-4">
          <h2 id="history-title" className="font-heading text-lg font-semibold">
            Prescription history
          </h2>
          <button type="button" onClick={onClose} aria-label="Close history" className="rounded-lg p-1.5 hover:bg-muted">
            <X className="size-5" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-4">
          {loading && !history ? (
            <div className="flex flex-col gap-2">
              {Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="h-16 animate-pulse rounded-xl bg-muted" />
              ))}
            </div>
          ) : !history || history.length === 0 ? (
            <p className="py-16 text-center text-sm text-muted-foreground">Nothing here yet. Upload a prescription to get started.</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {history.map((job, i) => (
                <li key={job.id} className="animate-rise flex items-center gap-2 rounded-xl border border-border bg-card p-2 pr-2" style={{ animationDelay: `${i * 40}ms` }}>
                  <button type="button" onClick={() => onOpenJob(job.id)} className="flex min-w-0 flex-1 items-center gap-3 rounded-lg p-1 text-left hover:bg-muted/60">
                    <JobThumb job={job} src={thumbUrl(job.id)} />
                    <span className="flex min-w-0 flex-1 flex-col gap-1">
                      <span className="truncate text-sm font-medium">{job.original_name}</span>
                      <span className="flex items-center gap-2 text-xs text-muted-foreground">
                        {formatTimestamp(job.created_at)}
                        <StatusBadge status={job.status} />
                      </span>
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onDelete(job)}
                    aria-label={`Delete ${job.original_name}`}
                    className="rounded-lg p-2 text-muted-foreground transition hover:bg-destructive/10 hover:text-destructive"
                  >
                    <Trash2 className="size-4" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </aside>
    </div>
  )
}

export function DeleteModal({ target, busy, onCancel, onConfirm }: { target: JobSummary | null; busy: boolean; onCancel: () => void; onConfirm: () => void }) {
  useEscape(Boolean(target), onCancel)
  if (!target) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <button type="button" aria-label="Cancel delete" onClick={onCancel} className="absolute inset-0 animate-in bg-foreground/40 backdrop-blur-sm fade-in" />
      <div role="alertdialog" aria-modal="true" aria-labelledby="del-title" aria-describedby="del-desc" className="relative w-full max-w-sm animate-in rounded-2xl border border-border bg-card p-6 shadow-2xl zoom-in-95 fade-in">
        <span className="mb-4 flex size-11 items-center justify-center rounded-xl bg-destructive/12 text-destructive">
          <TriangleAlert className="size-5" aria-hidden />
        </span>
        <h2 id="del-title" className="font-heading text-lg font-semibold">
          Delete prescription?
        </h2>
        <p id="del-desc" className="mt-1 text-sm leading-relaxed text-muted-foreground">
          <span className="font-medium break-all text-foreground">{target.original_name}</span> and its digitized draft will be
          permanently removed. This can&apos;t be undone.
        </p>
        <div className="mt-6 flex justify-end gap-2">
          <button type="button" onClick={onCancel} className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted">
            Cancel
          </button>
          <button type="button" disabled={busy} onClick={onConfirm} className="rounded-lg bg-destructive px-4 py-2 text-sm font-medium text-destructive-foreground hover:brightness-110 disabled:opacity-60">
            {busy ? 'Deleting…' : 'Delete'}
          </button>
        </div>
      </div>
    </div>
  )
}
