import { FileText } from 'lucide-react'
import type { JobSummary } from '@/lib/types'

export function JobThumb({ job, src, className = 'size-12' }: { job: JobSummary; src: string; className?: string }) {
  if (job.status !== 'ready') {
    return (
      <span className={`flex shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground ${className}`}>
        <FileText className="size-5" aria-hidden />
      </span>
    )
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} alt="" className={`shrink-0 rounded-lg border border-border bg-muted object-cover ${className}`} />
  )
}
