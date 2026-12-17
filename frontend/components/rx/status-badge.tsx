import { cn } from '@/lib/utils'
import type { JobStatus } from '@/lib/types'

const STYLES: Record<JobStatus, string> = {
  queued: 'bg-muted text-muted-foreground',
  preprocessing: 'bg-primary/12 text-primary',
  extracting: 'bg-primary/12 text-primary',
  ready: 'bg-primary text-primary-foreground',
  failed: 'bg-destructive/12 text-destructive',
}

export function StatusBadge({ status, className }: { status: JobStatus; className?: string }) {
  const active = status === 'preprocessing' || status === 'extracting'
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium capitalize',
        STYLES[status],
        className,
      )}
    >
      <span className={cn('size-1.5 rounded-full bg-current', active && 'animate-pulse')} />
      {status}
    </span>
  )
}
