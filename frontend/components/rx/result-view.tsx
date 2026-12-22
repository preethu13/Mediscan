'use client'

import {
  Check,
  ChevronDown,
  CloudOff,
  Download,
  FileImage,
  FileText,
  FileType,
  Loader2,
  PenLine,
  RotateCcw,
  ScanEye,
  SlidersHorizontal,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { Api } from '@/lib/api'
import type {
  ExportFormat,
  JobDetail,
  Prescription,
  SaveStatus,
  SavedCustomTemplate,
  TemplateName,
} from '@/lib/types'
import { cn } from '@/lib/utils'
import { CustomTemplateModal } from './custom-template-modal'
import { EditForm } from './edit-form'
import { ImageViewer } from './image-viewer'

interface ResultViewProps {
  api: Api
  job: JobDetail
  rx: Prescription
  template: TemplateName
  customTemplateId: string | null
  savedTemplates: SavedCustomTemplate[]
  saveStatus: SaveStatus
  update: (fn: (rx: Prescription) => Prescription) => void
  flush: () => Promise<void>
  onTemplate: (t: TemplateName, customId?: string | null) => Promise<void>
  onSavedTemplatesChanged: () => void
  retrying?: boolean
  onRetry?: () => void
  onDownload: (f: ExportFormat) => void
  onToast?: (msg: string, tone?: 'error' | 'success') => void
}

const FORMATS: { f: ExportFormat; label: string; icon: typeof FileText }[] = [
  { f: 'pdf', label: 'PDF Document', icon: FileText },
  { f: 'docx', label: 'Word Document', icon: FileType },
  { f: 'jpg', label: 'JPEG Image', icon: FileImage },
]

function SaveIndicator({ status }: { status: SaveStatus }) {
  return (
    <span aria-live="polite" className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
      {status === 'saving' && (
        <>
          <Loader2 className="size-3.5 animate-spin" aria-hidden /> Saving…
        </>
      )}
      {status === 'saved' && (
        <>
          <Check className="size-3.5 text-primary" aria-hidden /> Saved
        </>
      )}
      {status === 'error' && (
        <span className="inline-flex items-center gap-1.5 text-destructive">
          <CloudOff className="size-3.5" aria-hidden /> Save failed
        </span>
      )}
    </span>
  )
}

function DownloadMenu({ onDownload }: { onDownload: (f: ExportFormat) => void }) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false)
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [open])
  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-3 text-sm font-medium text-primary-foreground shadow-sm transition hover:brightness-110"
      >
        <Download className="size-4" aria-hidden /> Download <ChevronDown className={cn('size-3.5 transition', open && 'rotate-180')} aria-hidden />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-20 mt-2 w-52 animate-in rounded-xl border border-border bg-popover p-1 shadow-xl fade-in zoom-in-95">
          {FORMATS.map(({ f, label, icon: Icon }) => (
            <button
              key={f}
              role="menuitem"
              type="button"
              onClick={() => {
                setOpen(false)
                onDownload(f)
              }}
              className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm hover:bg-muted"
            >
              <Icon className="size-4 text-primary" aria-hidden />
              <span className="flex-1">{label}</span>
              <span className="font-mono text-xs text-muted-foreground uppercase">{f}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export function ResultView({
  api,
  job,
  rx,
  template,
  customTemplateId,
  savedTemplates,
  saveStatus,
  update,
  flush,
  onTemplate,
  onSavedTemplatesChanged,
  retrying = false,
  onRetry,
  onDownload,
  onToast,
}: ResultViewProps) {
  const [pane, setPane] = useState<'original' | 'digital'>('digital')
  const [tab, setTab] = useState<'edit' | 'preview'>('edit')
  const [version, setVersion] = useState(0)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [customModalOpen, setCustomModalOpen] = useState(false)

  const openPreview = async () => {
    await flush()
    setVersion((v) => v + 1)
    setPreviewLoading(true)
    setTab('preview')
  }

  const multiPage = job.mime === 'application/pdf' || job.page_count > 1
  const preview =
    tab === 'preview' ? api.preview(job.id, template, version, customTemplateId) : null
  const selectValue =
    template === 'custom' &&
    customTemplateId &&
    savedTemplates.some((s) => s.id === customTemplateId)
      ? `saved:${customTemplateId}`
      : template

  return (
    <div className="mx-auto flex w-full max-w-[1500px] flex-col gap-4 px-4 py-5 lg:h-[calc(100dvh-7.5rem)]">
      <div role="tablist" aria-label="Pane" className="flex rounded-xl border border-border bg-card p-1 lg:hidden">
        {(['original', 'digital'] as const).map((p) => (
          <button
            key={p}
            role="tab"
            type="button"
            aria-selected={pane === p}
            onClick={() => setPane(p)}
            className={cn('flex-1 rounded-lg py-2 text-sm font-medium transition', pane === p ? 'bg-primary text-primary-foreground shadow' : 'text-muted-foreground')}
          >
            {p === 'original' ? 'Original' : 'Digital Prescription'}
          </button>
        ))}
      </div>

      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <div className={cn('animate-rise h-[75vh] min-h-0 lg:h-auto', pane !== 'original' && 'hidden lg:block')}>
          <ImageViewer pageCount={job.page_count} getUrl={(p) => (multiPage ? api.originalUrl(job.id, p) : api.originalUrl(job.id))} />
        </div>

        <div className={cn('animate-rise flex min-h-0 flex-col overflow-hidden rounded-2xl border border-border bg-card/80 shadow-lg backdrop-blur', pane !== 'digital' && 'hidden lg:flex')} style={{ animationDelay: '80ms' }}>
          <div className="flex flex-wrap items-center gap-2 border-b border-border bg-card px-3 py-2.5">
            <div role="tablist" aria-label="Workspace" className="flex rounded-lg bg-muted p-0.5">
              <button role="tab" type="button" aria-selected={tab === 'edit'} onClick={() => setTab('edit')} className={cn('inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition', tab === 'edit' ? 'bg-card shadow-sm' : 'text-muted-foreground')}>
                <PenLine className="size-3.5" aria-hidden /> Edit
              </button>
              <button role="tab" type="button" aria-selected={tab === 'preview'} onClick={openPreview} className={cn('inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition', tab === 'preview' ? 'bg-card shadow-sm' : 'text-muted-foreground')}>
                <ScanEye className="size-3.5" aria-hidden /> Preview
              </button>
            </div>
            <SaveIndicator status={saveStatus} />
            <div className="ml-auto flex items-center gap-2">
              <label className="sr-only" htmlFor="template-select">
                Template
              </label>
              <select
                id="template-select"
                value={selectValue}
                onChange={async (e) => {
                  const val = e.target.value
                  if (val.startsWith('saved:')) {
                    await onTemplate('custom', val.slice('saved:'.length))
                  } else {
                    await onTemplate(val as TemplateName, null)
                  }
                  setVersion((v) => v + 1)
                  if (tab === 'preview') setPreviewLoading(true)
                }}
                className="h-9 max-w-[200px] rounded-lg border border-input bg-background px-2 text-sm focus:border-primary focus:outline-none"
              >
                <option value="plain">Exact (As Written)</option>
                <option value="classic">Classic template</option>
                <option value="modern">Modern template</option>
                <option value="custom">Custom template</option>
                {savedTemplates.length > 0 && (
                  <optgroup label="Saved Doctor Templates">
                    {savedTemplates.map((st) => (
                      <option key={st.id} value={`saved:${st.id}`}>
                        {st.config.name}
                      </option>
                    ))}
                  </optgroup>
                )}
              </select>
              <button
                type="button"
                onClick={() => setCustomModalOpen(true)}
                title="Customize doctor template, logo & section order"
                className={cn(
                  'inline-flex h-9 items-center gap-1.5 rounded-lg border px-2.5 text-sm font-medium transition',
                  template === 'custom'
                    ? 'border-primary/50 bg-primary/10 text-primary hover:bg-primary/15'
                    : 'border-input bg-background text-foreground hover:bg-muted',
                )}
              >
                <SlidersHorizontal className="size-3.5" aria-hidden />
                <span className="hidden sm:inline">Customize</span>
              </button>
              {onRetry && (
                <button
                  type="button"
                  disabled={retrying}
                  onClick={onRetry}
                  title="Re-run extraction on this prescription"
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-input bg-background px-2.5 text-sm font-medium text-foreground transition hover:bg-muted disabled:opacity-60"
                >
                  <RotateCcw className={cn('size-3.5', retrying && 'animate-spin')} aria-hidden />
                  <span className="hidden sm:inline">Retry</span>
                </button>
              )}
              <DownloadMenu onDownload={onDownload} />
            </div>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto">
            {tab === 'edit' ? (
              <div className="p-3 md:p-4">
                <EditForm key={job.id} rx={rx} update={update} />
              </div>
            ) : (
              <div className="relative h-[75vh] lg:h-full">
                {previewLoading && (
                  <div className="absolute inset-0 flex items-center justify-center bg-muted/60">
                    <Loader2 className="size-6 animate-spin text-primary" aria-label="Loading preview" />
                  </div>
                )}
                <iframe
                  key={`${template}-${customTemplateId ?? ''}-${version}`}
                  title="Digital prescription preview"
                  className="h-full w-full bg-muted"
                  onLoad={() => setPreviewLoading(false)}
                  {...(preview ?? {})}
                />
              </div>
            )}
          </div>
        </div>
      </div>

      <CustomTemplateModal
        open={customModalOpen}
        api={api}
        activeTemplateId={template === 'custom' ? customTemplateId : null}
        savedTemplates={savedTemplates}
        onSavedListChanged={onSavedTemplatesChanged}
        onClose={() => setCustomModalOpen(false)}
        onToast={(msg, tone) => onToast?.(msg, tone)}
        onSaved={async (_cfg, savedId) => {
          setCustomModalOpen(false)
          await onTemplate('custom', savedId)
          setVersion((v) => v + 1)
          if (tab === 'preview') setPreviewLoading(true)
        }}
      />
    </div>
  )
}
