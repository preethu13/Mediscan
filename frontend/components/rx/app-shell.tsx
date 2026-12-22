'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import useSWR from 'swr'
import { ApiError, createApi } from '@/lib/api'
import { normalizePrescription } from '@/lib/rx-utils'
import type { ExportFormat, JobDetail, JobSummary, Prescription, SaveStatus, TemplateName, View } from '@/lib/types'
import { AppHeader, OfflineNotice, SafetyBanner } from './app-header'
import { DeleteModal, HistoryDrawer } from './history-drawer'
import { MedicalBackground } from './medical-background'
import { ProcessingView } from './processing-view'
import { ResultView } from './result-view'
import { Toast, type ToastData } from './toast'
import { UploadView } from './upload-view'

const MAX_UPLOAD_MB = Number(process.env.NEXT_PUBLIC_MAX_UPLOAD_MB ?? 10) || 10
const errMsg = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong.')

export function AppShell() {
  const [demo, setDemo] = useState(false)
  const api = useMemo(() => createApi(demo), [demo])

  const [view, setView] = useState<View>('upload')
  const [jobId, setJobId] = useState<string | null>(null)
  const [job, setJob] = useState<JobDetail | null>(null)
  const [localUrl, setLocalUrl] = useState<string | null>(null)
  const [pendingName, setPendingName] = useState<string | null>(null)
  const [rx, setRx] = useState<Prescription | null>(null)
  const [template, setTemplate] = useState<TemplateName>('plain')
  const [customTemplateId, setCustomTemplateId] = useState<string | null>(null)
  const [saveStatus, setSaveStatus] = useState<SaveStatus>('idle')
  const [uploading, setUploading] = useState(false)
  const [retrying, setRetrying] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<JobSummary | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [toast, setToast] = useState<ToastData | null>(null)
  const [theme, setTheme] = useState<'light' | 'dark'>('light')

  const rxRef = useRef<Prescription | null>(null)
  const templateRef = useRef<TemplateName>('plain')
  const customTemplateIdRef = useRef<string | null>(null)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const pendingRef = useRef(false)

  const notify = useCallback((message: string, tone: ToastData['tone'] = 'error') => setToast({ id: Date.now(), message, tone }), [])
  const dismissToast = useCallback(() => setToast(null), [])

  useEffect(() => {
    setTheme(document.documentElement.classList.contains('dark') ? 'dark' : 'light')
  }, [])
  const toggleTheme = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    document.documentElement.classList.toggle('dark', next === 'dark')
    try {
      localStorage.setItem('rx_theme', next)
    } catch {}
  }

  const health = useSWR(['health', demo], () => api.health(), { shouldRetryOnError: false, revalidateOnFocus: false })
  const maxUploadMb = health.data?.max_upload_mb ?? MAX_UPLOAD_MB
  const history = useSWR(['jobs', demo], () => api.listJobs(50), { shouldRetryOnError: false })
  const refreshHistory = history.mutate
  const savedTemplates = useSWR(['saved-templates', demo], () => api.listSavedTemplates(), {
    shouldRetryOnError: false,
  })
  const refreshSavedTemplates = useCallback(() => {
    void savedTemplates.mutate()
  }, [savedTemplates])

  const enterResult = useCallback((detail: JobDetail) => {
    setJob(detail)
    rxRef.current = detail.edited_json
    templateRef.current = detail.template ?? 'plain'
    customTemplateIdRef.current = detail.custom_template_id ?? null
    setRx(detail.edited_json)
    setTemplate(detail.template ?? 'plain')
    setCustomTemplateId(detail.custom_template_id ?? null)
    setSaveStatus('idle')
    setView('result')
  }, [])

  const polling = useSWR(view === 'processing' && jobId ? ['job', jobId, demo] : null, () => api.getJob(jobId as string), {
    refreshInterval: (data) => (data && (data.status === 'ready' || data.status === 'failed') ? 0 : 1500),
    revalidateOnFocus: false,
    onSuccess: (data) => {
      setJob(data)
      if (data.status === 'ready' && data.edited_json) {
        enterResult(data)
        refreshHistory()
      } else if (data.status === 'failed') {
        refreshHistory()
      }
    },
    onError: (e) => notify(errMsg(e)),
  })

  const clearLocalUrl = useCallback(() => {
    setLocalUrl((u) => {
      if (u && !demo) URL.revokeObjectURL(u)
      return null
    })
  }, [demo])

  const resetToUpload = useCallback(() => {
    if (timerRef.current) clearTimeout(timerRef.current)
    pendingRef.current = false
    clearLocalUrl()
    setJobId(null)
    setJob(null)
    setRx(null)
    rxRef.current = null
    setPendingName(null)
    setView('upload')
    refreshHistory()
  }, [clearLocalUrl, refreshHistory])

  const openJob = useCallback(
    async (id: string) => {
      setHistoryOpen(false)
      try {
        const detail = await api.getJob(id)
        setJobId(id)
        if (detail.status === 'ready' && detail.edited_json) {
          clearLocalUrl()
          enterResult(detail)
        } else {
          setJob(detail)
          setView('processing')
        }
      } catch (e) {
        notify(errMsg(e))
      }
    },
    [api, clearLocalUrl, enterResult, notify],
  )

  const handleFile = async (file: File) => {
    if (file.size > maxUploadMb * 1024 * 1024) {
      notify(`"${file.name}" is larger than ${maxUploadMb} MB. Please upload a smaller file.`)
      return
    }
    clearLocalUrl()
    if (file.type.startsWith('image/')) setLocalUrl(URL.createObjectURL(file))
    setPendingName(file.name)
    setUploading(true)
    try {
      const { job_id } = await api.createJob(file)
      setJob(null)
      setJobId(job_id)
      setView('processing')
      refreshHistory()
    } catch (e) {
      clearLocalUrl()
      notify(errMsg(e))
    } finally {
      setUploading(false)
    }
  }

  const saveNow = useCallback(
    async (extra?: { template?: TemplateName; custom_template_id?: string | null }) => {
      if (timerRef.current) clearTimeout(timerRef.current)
      pendingRef.current = false
      if (!job || !rxRef.current) return
      setSaveStatus('saving')
      try {
        await api.patchJob(job.id, { edited_json: normalizePrescription(rxRef.current), ...extra })
        setSaveStatus('saved')
      } catch (e) {
        setSaveStatus('error')
        if (e instanceof ApiError) notify(e.message)
      }
    },
    [api, job, notify],
  )

  const flush = useCallback(async () => {
    if (pendingRef.current) await saveNow()
  }, [saveNow])

  const update = useCallback(
    (fn: (rx: Prescription) => Prescription) => {
      if (!rxRef.current) return
      const next = fn(rxRef.current)
      rxRef.current = next
      setRx(next)
      pendingRef.current = true
      setSaveStatus('saving')
      if (timerRef.current) clearTimeout(timerRef.current)
      timerRef.current = setTimeout(() => void saveNow(), 600)
    },
    [saveNow],
  )

  const changeTemplate = async (t: TemplateName, nextCustomId: string | null = null) => {
    const effectiveCustomId = t === 'custom' ? nextCustomId : null
    setTemplate(t)
    setCustomTemplateId(effectiveCustomId)
    templateRef.current = t
    customTemplateIdRef.current = effectiveCustomId
    await saveNow({ template: t, custom_template_id: effectiveCustomId })
  }

  const download = async (f: ExportFormat) => {
    if (!job) return
    await flush()
    try {
      await api.download(job.id, f, templateRef.current, customTemplateIdRef.current)
    } catch (e) {
      notify(errMsg(e))
    }
  }

  useEffect(() => {
    if (view !== 'result') return
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault()
        void saveNow()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [view, saveNow])

  const cancelJob = async () => {
    const id = jobId
    resetToUpload()
    if (!id) return
    try {
      await api.deleteJob(id)
    } catch {}
    refreshHistory()
  }

  const retry = async () => {
    if (!jobId) return
    if (timerRef.current) clearTimeout(timerRef.current)
    pendingRef.current = false
    setRetrying(true)
    try {
      await api.retryJob(jobId)
      setJob((j) => (j ? { ...j, status: 'queued', error: null, created_at: new Date().toISOString() } : j))
      setView('processing')
      await polling.mutate()
    } catch (e) {
      notify(errMsg(e))
    } finally {
      setRetrying(false)
    }
  }

  const confirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await api.deleteJob(deleteTarget.id)
      if (deleteTarget.id === jobId) resetToUpload()
      else refreshHistory()
      notify('Prescription deleted.', 'success')
      setDeleteTarget(null)
    } catch (e) {
      notify(errMsg(e))
    } finally {
      setDeleting(false)
    }
  }

  const switchDemo = () => {
    resetToUpload()
    setDemo(true)
    notify('Demo mode on — data lives only in this tab.', 'success')
  }

  const processingImage = localUrl ?? (jobId && job ? api.originalUrl(jobId) : null)

  return (
    <div className="relative flex min-h-dvh flex-col">
      <MedicalBackground />
      <SafetyBanner />
      <AppHeader
        view={view}
        historyCount={history.data?.length ?? 0}
        theme={theme}
        health={health.data}
        healthError={Boolean(health.error)}
        demo={demo}
        onHome={resetToUpload}
        onNew={resetToUpload}
        onHistory={() => {
          setHistoryOpen(true)
          refreshHistory()
        }}
        onToggleTheme={toggleTheme}
      />
      {health.error && !demo && <OfflineNotice onDemo={switchDemo} />}

      <main className="flex flex-1 flex-col">
        {view === 'upload' && (
          <UploadView
            uploading={uploading}
            maxUploadMb={maxUploadMb}
            history={history.error ? [] : history.data}
            historyLoading={history.isLoading}
            thumbUrl={api.thumbnailUrl}
            onFile={handleFile}
            onOpenJob={openJob}
            onViewAll={() => setHistoryOpen(true)}
          />
        )}
        {view === 'processing' && (
          <ProcessingView
            job={job}
            imageUrl={processingImage}
            fileName={pendingName}
            retrying={retrying}
            onCancel={cancelJob}
            onRetry={retry}
            onUploadAnother={resetToUpload}
          />
        )}
        {view === 'result' && job && rx && (
          <ResultView
            api={api}
            job={job}
            rx={rx}
            template={template}
            customTemplateId={customTemplateId}
            savedTemplates={savedTemplates.data ?? []}
            saveStatus={saveStatus}
            update={update}
            flush={flush}
            onTemplate={changeTemplate}
            onSavedTemplatesChanged={refreshSavedTemplates}
            retrying={retrying}
            onRetry={retry}
            onDownload={download}
            onToast={notify}
          />
        )}
      </main>

      <HistoryDrawer
        open={historyOpen}
        history={history.error ? [] : history.data}
        loading={history.isLoading}
        thumbUrl={api.thumbnailUrl}
        onClose={() => setHistoryOpen(false)}
        onOpenJob={openJob}
        onDelete={setDeleteTarget}
        modalOpen={Boolean(deleteTarget)}
      />
      <DeleteModal target={deleteTarget} busy={deleting} onCancel={() => setDeleteTarget(null)} onConfirm={confirmDelete} />
      <Toast toast={toast} onDismiss={dismissToast} />
    </div>
  )
}
