'use client'

import { ArrowRight, Camera, FileUp, Loader2, ScanLine, Stethoscope } from 'lucide-react'
import { useRef, useState } from 'react'
import { formatTimestamp } from '@/lib/rx-utils'
import type { JobSummary } from '@/lib/types'
import { cn } from '@/lib/utils'
import { JobThumb } from './job-thumb'
import { StatusBadge } from './status-badge'

const ACCEPT = '.jpg,.jpeg,.png,.webp,.pdf,image/jpeg,image/png,image/webp,application/pdf'

interface UploadViewProps {
  uploading: boolean
  maxUploadMb: number
  history?: JobSummary[]
  historyLoading: boolean
  thumbUrl: (id: string) => string
  onFile: (file: File) => void
  onOpenJob: (id: string) => void
  onViewAll: () => void
}

export function UploadView(props: UploadViewProps) {
  const { uploading, maxUploadMb, history, historyLoading } = props
  const [dragging, setDragging] = useState(false)
  const pickRef = useRef<HTMLInputElement>(null)
  const camRef = useRef<HTMLInputElement>(null)

  const handleInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (file) props.onFile(file)
  }

  const recent = (history ?? []).slice(0, 6)

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-10 px-4 py-10 md:py-16">
      <section className="flex flex-col items-center gap-4 text-center">
        <span
          className="animate-rise inline-flex items-center gap-2 rounded-full border border-border bg-card/80 px-3 py-1 text-xs font-medium text-muted-foreground backdrop-blur"
          style={{ animationDelay: '0ms' }}
        >
          <Stethoscope className="size-3.5 text-primary" aria-hidden />
          Handwriting in, verified record out
        </span>
        <h1
          className="animate-rise max-w-3xl font-heading text-4xl leading-[1.05] font-bold tracking-tight text-balance md:text-6xl"
          style={{ animationDelay: '80ms' }}
        >
          Turn scribbled prescriptions into <span className="text-primary">clean, editable</span> records.
        </h1>
        <p
          className="animate-rise max-w-xl leading-relaxed text-pretty text-muted-foreground md:text-lg"
          style={{ animationDelay: '160ms' }}
        >
          Drop a photo or PDF. We clean the image, read every line, and hand you a draft to verify side-by-side with
          the original.
        </p>
      </section>

      <section className="animate-rise" style={{ animationDelay: '240ms' }} aria-label="Upload prescription">
        <div
          onDragOver={(e) => {
            e.preventDefault()
            setDragging(true)
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDragging(false)
            const file = e.dataTransfer.files?.[0]
            if (file && !uploading) props.onFile(file)
          }}
          className={cn(
            'group relative overflow-hidden rounded-3xl border-2 border-dashed bg-card/85 p-8 shadow-xl backdrop-blur-sm transition-all duration-300 md:p-12',
            dragging ? 'scale-[1.015] border-primary bg-primary/5 shadow-2xl' : 'border-border hover:border-primary/50',
          )}
        >
          {dragging && <span className="animate-scan absolute inset-x-0 h-0.5 bg-primary shadow-[0_0_12px_var(--primary)]" />}
          <div className="flex flex-col items-center gap-6 text-center">
            <div className="relative">
              <span
                className={cn(
                  'flex size-20 items-center justify-center rounded-2xl bg-primary text-primary-foreground shadow-lg transition-transform duration-500',
                  dragging ? 'scale-110 rotate-6' : 'group-hover:-rotate-3',
                )}
              >
                {uploading ? <Loader2 className="size-9 animate-spin" aria-hidden /> : <ScanLine className="size-9" aria-hidden />}
              </span>
              <span className="absolute -right-3 -bottom-2 flex h-6 w-12 overflow-hidden rounded-full shadow-md ring-2 ring-card">
                <span className="flex-1 bg-primary/70" />
                <span className="flex-1 bg-accent" />
              </span>
            </div>

            <div className="flex flex-col gap-1.5">
              <p className="font-heading text-xl font-semibold md:text-2xl">
                {uploading ? 'Uploading prescription…' : dragging ? 'Release to upload' : 'Drag & drop your prescription'}
              </p>
              <p className="text-sm text-muted-foreground">
                JPEG, PNG, WEBP or PDF · up to {maxUploadMb} MB
              </p>
            </div>

            <div className="flex flex-col gap-3 sm:flex-row">
              <button
                type="button"
                disabled={uploading}
                onClick={() => pickRef.current?.click()}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-primary px-5 py-3 font-medium text-primary-foreground shadow-md transition hover:-translate-y-0.5 hover:shadow-lg disabled:pointer-events-none disabled:opacity-60"
              >
                <FileUp className="size-4" aria-hidden />
                Choose file
              </button>
              <button
                type="button"
                disabled={uploading}
                onClick={() => camRef.current?.click()}
                className="inline-flex items-center justify-center gap-2 rounded-xl border border-border bg-card px-5 py-3 font-medium transition hover:-translate-y-0.5 hover:bg-muted disabled:pointer-events-none disabled:opacity-60"
              >
                <Camera className="size-4" aria-hidden />
                Take photo
              </button>
            </div>
            <input ref={pickRef} type="file" accept={ACCEPT} className="sr-only" tabIndex={-1} aria-label="Choose prescription file" onChange={handleInput} />
            <input ref={camRef} type="file" accept="image/*" capture="environment" className="sr-only" tabIndex={-1} aria-label="Take prescription photo" onChange={handleInput} />
          </div>
        </div>
      </section>

      <section className="animate-rise flex flex-col gap-4" style={{ animationDelay: '320ms' }} aria-labelledby="recent-heading">
        <div className="flex items-end justify-between">
          <h2 id="recent-heading" className="font-heading text-lg font-semibold">
            Recent prescriptions
          </h2>
          {(history?.length ?? 0) > 0 && (
            <button type="button" onClick={props.onViewAll} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
              View all <ArrowRight className="size-3.5" aria-hidden />
            </button>
          )}
        </div>

        {historyLoading && !history ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 3 }).map((_, i) => (
              <div key={i} className="h-20 animate-pulse rounded-2xl bg-card/70" />
            ))}
          </div>
        ) : recent.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-border bg-card/60 px-6 py-8 text-center text-sm text-muted-foreground backdrop-blur">
            No prescriptions digitized yet. Your first upload will appear here.
          </div>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {recent.map((job, i) => (
              <li key={job.id} className="animate-rise" style={{ animationDelay: `${380 + i * 60}ms` }}>
                <button
                  type="button"
                  onClick={() => props.onOpenJob(job.id)}
                  className="flex w-full items-center gap-3 rounded-2xl border border-border bg-card/90 p-3 text-left shadow-sm backdrop-blur transition hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md"
                >
                  <JobThumb job={job} src={props.thumbUrl(job.id)} />
                  <span className="flex min-w-0 flex-1 flex-col gap-1">
                    <span className="truncate text-sm font-medium">{job.original_name}</span>
                    <span className="flex items-center gap-2 text-xs text-muted-foreground">
                      {formatTimestamp(job.created_at)}
                    </span>
                  </span>
                  <StatusBadge status={job.status} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
