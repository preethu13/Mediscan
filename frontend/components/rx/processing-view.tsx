'use client'

import { Check, HeartPulse, Loader2, RotateCcw, Upload, XCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { formatElapsed, parseUtc } from '@/lib/rx-utils'
import type { JobDetail, JobStatus } from '@/lib/types'
import { cn } from '@/lib/utils'

const STEPS: { status: JobStatus; label: string; hint: string }[] = [
  { status: 'queued', label: 'Uploaded & Queued', hint: 'Waiting for an available extractor' },
  { status: 'preprocessing', label: 'Cleaning Image', hint: 'Deskewing, denoising and boosting contrast' },
  { status: 'extracting', label: 'Reading Prescription', hint: 'Transcribing handwriting line by line' },
  { status: 'ready', label: 'Ready for Review', hint: 'Draft prepared for your verification' },
]

interface ProcessingProps {
  job: JobDetail | null
  imageUrl: string | null
  fileName: string | null
  retrying: boolean
  onCancel: () => void
  onRetry: () => void
  onUploadAnother: () => void
}

export function ProcessingView({ job, imageUrl, fileName, retrying, onCancel, onRetry, onUploadAnother }: ProcessingProps) {
  const status: JobStatus = job?.status ?? 'queued'
  const failed = status === 'failed'
  const done = status === 'ready' || failed
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (done) return
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [done])

  const startedAt = job ? parseUtc(job.created_at).getTime() : now
  const elapsed = job ? (done ? parseUtc(job.updated_at).getTime() - startedAt : now - startedAt) : 0
  const currentIndex = STEPS.findIndex((s) => s.status === status)

  return (
    <div className="mx-auto grid w-full max-w-6xl gap-6 px-4 py-8 md:py-12 lg:grid-cols-[1.1fr_1fr]">
      <section aria-label="Uploaded document" className="animate-rise relative overflow-hidden rounded-3xl border border-border bg-card shadow-xl">
        <div className="relative flex aspect-[3/4] items-center justify-center bg-muted/60 p-4 lg:aspect-auto lg:h-[70vh]">
          {imageUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={imageUrl} alt="Uploaded prescription" className={cn('max-h-full max-w-full rounded-lg object-contain shadow-md transition', !failed && 'saturate-50')} />
          ) : (
            <Loader2 className="size-8 animate-spin text-muted-foreground" aria-hidden />
          )}
          {!failed && (
            <>
              <span className="animate-scan absolute inset-x-4 h-[3px] rounded-full bg-primary shadow-[0_0_18px_4px_var(--primary)]" />
              <span className="absolute inset-0 bg-primary/5" />
            </>
          )}
        </div>
      </section>

      <section className="animate-rise flex flex-col gap-6 rounded-3xl border border-border bg-card/90 p-6 shadow-xl backdrop-blur md:p-8" style={{ animationDelay: '100ms' }}>
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="text-xs font-medium tracking-wider text-muted-foreground uppercase">{failed ? 'Extraction failed' : 'Digitizing'}</p>
            <h1 className="truncate font-heading text-2xl font-semibold">{job?.original_name ?? fileName ?? 'Prescription'}</h1>
          </div>
          <div className="flex shrink-0 items-center gap-2 rounded-xl bg-muted px-3 py-2 font-mono text-lg tabular-nums" aria-label={`Elapsed ${formatElapsed(elapsed)}`}>
            <HeartPulse className={cn('size-4 text-accent', !done && 'animate-heartbeat')} aria-hidden />
            {formatElapsed(elapsed)}
          </div>
        </div>

        <ol className="flex flex-col" aria-label="Progress">
          {STEPS.map((step, i) => {
            const complete = !failed ? i < currentIndex || status === 'ready' : false
            const active = !failed && i === currentIndex && status !== 'ready'
            const errored = failed && i === 2
            return (
              <li key={step.status} className="relative flex gap-4 pb-6 last:pb-0" aria-current={active ? 'step' : undefined}>
                {i < STEPS.length - 1 && (
                  <span className="absolute top-9 left-[17px] h-[calc(100%-2.25rem)] w-0.5 overflow-hidden rounded bg-border">
                    <span className={cn('block w-full bg-primary transition-all duration-700', complete ? 'h-full' : 'h-0')} />
                  </span>
                )}
                <span
                  className={cn(
                    'relative z-10 flex size-9 shrink-0 items-center justify-center rounded-full border-2 transition-all duration-500',
                    complete && 'border-primary bg-primary text-primary-foreground',
                    active && 'border-primary bg-card text-primary',
                    errored && 'border-destructive bg-destructive text-destructive-foreground',
                    !complete && !active && !errored && 'border-border bg-card text-muted-foreground',
                  )}
                >
                  {complete ? <Check className="size-4" /> : active ? <Loader2 className="size-4 animate-spin" /> : errored ? <XCircle className="size-4" /> : <span className="text-xs font-semibold">{i + 1}</span>}
                  {active && <span className="absolute inset-0 animate-ping rounded-full border-2 border-primary/40" />}
                </span>
                <div className="flex flex-col pt-1">
                  <span className={cn('font-medium', !complete && !active && 'text-muted-foreground')}>{step.label}</span>
                  <span className="text-sm text-muted-foreground">{step.hint}</span>
                </div>
              </li>
            )
          })}
        </ol>

        {failed ? (
          <div role="alert" className="flex flex-col gap-4 rounded-2xl border border-destructive/30 bg-destructive/8 p-4">
            <p className="text-sm leading-relaxed">{job?.error ?? 'Extraction failed for an unknown reason.'}</p>
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={retrying} onClick={onRetry} className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:brightness-110 disabled:opacity-60">
                <RotateCcw className={cn('size-4', retrying && 'animate-spin')} aria-hidden />
                Retry Extraction
              </button>
              <button type="button" onClick={onUploadAnother} className="inline-flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-sm font-medium hover:bg-muted">
                <Upload className="size-4" aria-hidden />
                Upload Another
              </button>
            </div>
          </div>
        ) : (
          <button type="button" onClick={onCancel} className="mt-auto self-start rounded-lg border border-border px-4 py-2 text-sm font-medium text-muted-foreground transition hover:border-destructive/50 hover:text-destructive">
            Cancel
          </button>
        )}
      </section>
    </div>
  )
}
