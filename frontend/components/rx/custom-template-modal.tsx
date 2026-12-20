'use client'

import {
  ArrowDown,
  ArrowUp,
  BookmarkCheck,
  Check,
  CopyPlus,
  Eye,
  EyeOff,
  GripVertical,
  ImagePlus,
  Plus,
  RotateCcw,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { useCallback, useEffect, useId, useState, type DragEvent } from 'react'
import { Button } from '@/components/ui/button'
import type { Api } from '@/lib/api'
import {
  DEFAULT_CUSTOM_TEMPLATE,
  type CustomSectionConfig,
  type CustomSectionId,
  type CustomTemplateConfig,
  type SavedCustomTemplate,
} from '@/lib/types'
import { cn } from '@/lib/utils'
import { inputClass } from './fields'

const ACCENT_PRESETS = [
  { hex: '#0B7A75', label: 'Medical Teal' },
  { hex: '#1D4ED8', label: 'Clinical Blue' },
  { hex: '#0F172A', label: 'Classic Slate' },
  { hex: '#15803D', label: 'Emerald' },
  { hex: '#7C3AED', label: 'Violet' },
  { hex: '#B91C1C', label: 'Crimson' },
]

const SECTION_ROLE_HINT: Record<CustomSectionId, string> = {
  header: 'Logo / Letterhead / Headings',
  patient: 'Name, Age, Sex, ID, Date',
  clinical_findings: 'C/o, O/E & Vitals',
  diagnosis: 'Provisional / Final Diagnosis',
  medicines: 'Medications List or Table',
  investigations: 'Lab Tests / Imaging',
  advice: 'Patient Advice & Diet',
  follow_up: 'Review Schedule',
  signature: 'Doctor Signature Line',
}

interface DropAssetProps {
  label: string
  hint: string
  value: string | null
  uploading: boolean
  aspectClass?: string
  onUpload: (file: File) => void
  onClear: () => void
}

function ImageDropZone({
  label,
  hint,
  value,
  uploading,
  aspectClass = 'h-24',
  onUpload,
  onClear,
}: DropAssetProps) {
  const inputId = useId()
  const [dragOver, setDragOver] = useState(false)

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragOver(false)
    const file = e.dataTransfer.files?.[0]
    if (file) onUpload(file)
  }

  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragOver(true)
        }}
        onDragLeave={(e) => {
          e.preventDefault()
          setDragOver(false)
        }}
        onDrop={handleDrop}
        className={cn(
          'relative flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-3 text-center transition',
          dragOver
            ? 'border-primary bg-primary/8'
            : 'border-border bg-background/50 hover:border-primary/40',
        )}
      >
        {value ? (
          <div className="flex w-full items-center justify-between gap-3">
            <div className={cn('flex flex-1 items-center justify-center overflow-hidden rounded-lg bg-white p-1.5 border border-border/60', aspectClass)}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={value} alt={label} className="max-h-full max-w-full object-contain" />
            </div>
            <div className="flex flex-col gap-1.5">
              <label
                htmlFor={inputId}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs font-medium hover:bg-muted"
              >
                <Upload className="size-3.5" />
                Replace
              </label>
              <button
                type="button"
                onClick={onClear}
                className="inline-flex items-center gap-1.5 rounded-lg border border-destructive/30 px-2.5 py-1.5 text-xs font-medium text-destructive hover:bg-destructive/10"
              >
                <Trash2 className="size-3.5" />
                Remove
              </button>
            </div>
          </div>
        ) : (
          <label
            htmlFor={inputId}
            className="flex w-full cursor-pointer flex-col items-center gap-1.5 py-2"
          >
            <span className="flex size-9 items-center justify-center rounded-lg bg-primary/10 text-primary">
              <ImagePlus className="size-4" />
            </span>
            <span className="text-xs font-medium text-foreground">
              {uploading ? 'Uploading image…' : 'Drop image here or click to browse'}
            </span>
            <span className="text-[11px] text-muted-foreground">{hint}</span>
          </label>
        )}
        <input
          id={inputId}
          type="file"
          accept="image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp"
          className="sr-only"
          disabled={uploading}
          onChange={(e) => {
            const file = e.target.files?.[0]
            if (file) onUpload(file)
            e.target.value = ''
          }}
        />
      </div>
    </div>
  )
}

function cleanText(v: string | null): string | null {
  if (!v) return null
  const trimmed = v.trim()
  return trimmed.length > 0 ? trimmed : null
}

interface CustomTemplateModalProps {
  open: boolean
  api: Api
  activeTemplateId: string | null
  savedTemplates: SavedCustomTemplate[]
  onSavedListChanged: () => void
  onClose: () => void
  onSaved: (cfg: CustomTemplateConfig, savedId: string | null) => void
  onToast: (msg: string, tone?: 'error' | 'success') => void
}

export function CustomTemplateModal({
  open,
  api,
  activeTemplateId,
  savedTemplates,
  onSavedListChanged,
  onClose,
  onSaved,
  onToast,
}: CustomTemplateModalProps) {
  const [draft, setDraft] = useState<CustomTemplateConfig>(() =>
    JSON.parse(JSON.stringify(DEFAULT_CUSTOM_TEMPLATE)),
  )
  const [editingId, setEditingId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [uploadingKind, setUploadingKind] = useState<'logo' | 'banner' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [dragIndex, setDragIndex] = useState<number | null>(null)
  const [overIndex, setOverIndex] = useState<number | null>(null)

  const loadConfig = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const matched = activeTemplateId
        ? savedTemplates.find((s) => s.id === activeTemplateId)
        : undefined
      if (matched) {
        setDraft(JSON.parse(JSON.stringify(matched.config)))
        setEditingId(matched.id)
      } else {
        const cfg = await api.getCustomTemplate()
        setDraft(cfg)
        setEditingId(null)
      }
    } catch (e) {
      setError((e as Error).message || 'Could not load custom template.')
    } finally {
      setLoading(false)
    }
  }, [api, activeTemplateId, savedTemplates])

  useEffect(() => {
    if (!open) return
    void loadConfig()
    // Load initial draft when opening modal
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !saving && !uploadingKind) onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, saving, uploadingKind, onClose])

  if (!open) return null

  const updateField = <K extends keyof CustomTemplateConfig>(
    key: K,
    value: CustomTemplateConfig[K],
  ) => {
    setDraft((prev) => ({ ...prev, [key]: value }))
  }

  const handleUploadImage = async (kind: 'logo' | 'banner', file: File) => {
    setUploadingKind(kind)
    setError(null)
    try {
      const res = await api.uploadTemplateImage(file, kind)
      setDraft((prev) => ({
        ...prev,
        [kind === 'logo' ? 'logo_data_url' : 'banner_data_url']: res.data_url,
      }))
      onToast(`${kind === 'logo' ? 'Clinic logo' : 'Letterhead image'} added.`, 'success')
    } catch (e) {
      const msg = (e as Error).message || 'Image upload failed.'
      setError(msg)
      onToast(msg, 'error')
    } finally {
      setUploadingKind(null)
    }
  }

  const moveSection = (from: number, to: number) => {
    if (from === to || to < 0 || to >= draft.sections.length) return
    setDraft((prev) => {
      const next = [...prev.sections]
      const [item] = next.splice(from, 1)
      next.splice(to, 0, item)
      return { ...prev, sections: next }
    })
  }

  const updateSection = (idx: number, patch: Partial<CustomSectionConfig>) => {
    setDraft((prev) => ({
      ...prev,
      sections: prev.sections.map((s, i) => (i === idx ? { ...s, ...patch } : s)),
    }))
  }

  const buildPayload = (): CustomTemplateConfig => ({
    ...draft,
    name: draft.name.trim() || 'My Clinic Template',
    clinic_title: cleanText(draft.clinic_title),
    subtitle: cleanText(draft.subtitle),
    doctor_line: cleanText(draft.doctor_line),
    contact_line: cleanText(draft.contact_line),
    footer_note: cleanText(draft.footer_note),
    signature_text: cleanText(draft.signature_text),
  })

  const handleSave = async (asNew = false) => {
    setSaving(true)
    setError(null)
    try {
      const payload = buildPayload()
      await api.saveCustomTemplate(payload)

      let resultCfg = payload
      let resultId: string | null = editingId
      if (!asNew && editingId) {
        const updated = await api.updateSavedTemplate(editingId, payload)
        resultCfg = updated.config
        resultId = updated.id
        onToast(`Updated "${resultCfg.name}" and applied.`, 'success')
      } else {
        const created = await api.createSavedTemplate(payload)
        resultCfg = created.config
        resultId = created.id
        setEditingId(created.id)
        onToast(`Saved "${resultCfg.name}" to your templates.`, 'success')
      }
      setDraft(resultCfg)
      onSavedListChanged()
      onSaved(resultCfg, resultId)
    } catch (e) {
      const msg = (e as Error).message || 'Failed to save custom template.'
      setError(msg)
      onToast(msg, 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleDeleteSaved = async (tpl: SavedCustomTemplate) => {
    setDeletingId(tpl.id)
    setError(null)
    try {
      await api.deleteSavedTemplate(tpl.id)
      if (editingId === tpl.id) {
        setEditingId(null)
      }
      onSavedListChanged()
      onToast(`Removed "${tpl.config.name}" from saved templates.`, 'success')
    } catch (e) {
      const msg = (e as Error).message || 'Failed to delete saved template.'
      setError(msg)
      onToast(msg, 'error')
    } finally {
      setDeletingId(null)
    }
  }

  const handleReset = async () => {
    setSaving(true)
    setError(null)
    try {
      const reset = await api.resetCustomTemplate()
      setEditingId(null)
      setDraft(reset)
      onToast('Started with fresh default template fields.', 'success')
    } catch (e) {
      const msg = (e as Error).message || 'Could not reset custom template.'
      setError(msg)
      onToast(msg, 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6">
      <button
        type="button"
        aria-label="Close custom template builder"
        onClick={() => !saving && !uploadingKind && onClose()}
        className="absolute inset-0 animate-in bg-foreground/45 backdrop-blur-sm fade-in"
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="custom-tpl-title"
        className="relative flex max-h-[92vh] w-full max-w-4xl animate-in flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-2xl zoom-in-95 fade-in"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div>
            <h2 id="custom-tpl-title" className="font-heading text-lg font-semibold">
              Customize Doctor Prescription Template
            </h2>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Drag &amp; drop a letterhead banner or clinic logo, set custom headings &amp; colors, and drag sections into your preferred order.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={saving}
            aria-label="Close builder"
            className="rounded-lg p-1.5 hover:bg-muted disabled:opacity-50"
          >
            <X className="size-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {error && (
            <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-3.5 py-2.5 text-xs text-destructive">
              {error}
            </div>
          )}

          {loading ? (
            <div className="grid gap-4 sm:grid-cols-2">
              {Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="h-28 animate-pulse rounded-xl bg-muted" />
              ))}
            </div>
          ) : (
            <div className="space-y-4">
              {/* Saved Templates Library */}
              <section className="space-y-2.5 rounded-xl border border-border/80 bg-muted/25 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <BookmarkCheck className="size-4 text-primary" aria-hidden />
                    <h3 className="font-heading text-xs font-semibold tracking-wider text-foreground uppercase">
                      Saved Templates Library ({savedTemplates.length})
                    </h3>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="xs"
                    disabled={saving || Boolean(uploadingKind)}
                    onClick={() => {
                      setEditingId(null)
                      setDraft(JSON.parse(JSON.stringify(DEFAULT_CUSTOM_TEMPLATE)))
                    }}
                  >
                    <Plus className="size-3" />
                    New Blank Template
                  </Button>
                </div>

                {savedTemplates.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    No saved templates yet. Customize a template below and save it so you can reuse it across future prescriptions.
                  </p>
                ) : (
                  <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                    {savedTemplates.map((tpl) => {
                      const isEditing = editingId === tpl.id
                      return (
                        <div
                          key={tpl.id}
                          className={cn(
                            'flex items-center gap-2 rounded-lg border bg-card px-2.5 py-2 transition',
                            isEditing
                              ? 'border-primary ring-2 ring-primary/20'
                              : 'border-border hover:border-primary/40',
                          )}
                        >
                          <button
                            type="button"
                            onClick={() => {
                              setDraft(JSON.parse(JSON.stringify(tpl.config)))
                              setEditingId(tpl.id)
                            }}
                            className="flex min-w-0 flex-1 items-center gap-2 text-left"
                            title="Load into editor"
                          >
                            <span
                              className="size-3 shrink-0 rounded-full border border-black/10"
                              style={{ backgroundColor: tpl.config.accent_color }}
                            />
                            <span className="min-w-0 flex-1">
                              <span className="block truncate text-xs font-semibold text-foreground">
                                {tpl.config.name}
                              </span>
                              <span className="block truncate text-[10px] text-muted-foreground">
                                {tpl.config.clinic_title || tpl.config.doctor_line || tpl.config.medicines_style}
                              </span>
                            </span>
                          </button>
                          <button
                            type="button"
                            onClick={() => onSaved(tpl.config, tpl.id)}
                            title="Apply this template now"
                            className="inline-flex items-center gap-1 rounded-md border border-primary/30 bg-primary/10 px-2 py-1 text-[11px] font-medium text-primary hover:bg-primary/20"
                          >
                            <Check className="size-3" />
                            Use
                          </button>
                          <button
                            type="button"
                            disabled={deletingId === tpl.id}
                            onClick={() => handleDeleteSaved(tpl)}
                            aria-label={`Delete saved template ${tpl.config.name}`}
                            title="Delete saved template"
                            className="rounded-md p-1 text-muted-foreground hover:bg-destructive/10 hover:text-destructive disabled:opacity-40"
                          >
                            <Trash2 className="size-3.5" />
                          </button>
                        </div>
                      )
                    })}
                  </div>
                )}
              </section>

              <div className="grid gap-5 lg:grid-cols-2">
                {/* Left column: Images & Headings */}
                <div className="space-y-4">
                  <section className="space-y-3 rounded-xl border border-border/80 bg-background/40 p-4">
                    <h3 className="font-heading text-xs font-semibold tracking-wider text-muted-foreground uppercase">
                      1. Drag &amp; Drop Template Letterhead &amp; Logo
                    </h3>
                    <ImageDropZone
                      label="Full-width Letterhead / Template Header Image (optional)"
                      hint="PNG, JPEG, or WEBP · great for scanned clinic pad headers"
                      value={draft.banner_data_url}
                      uploading={uploadingKind === 'banner'}
                      aspectClass="h-20"
                      onUpload={(f) => handleUploadImage('banner', f)}
                      onClear={() => updateField('banner_data_url', null)}
                    />
                    <ImageDropZone
                      label="Clinic Logo (optional)"
                      hint="PNG (transparent supported), JPEG, or WEBP"
                      value={draft.logo_data_url}
                      uploading={uploadingKind === 'logo'}
                      aspectClass="h-20"
                      onUpload={(f) => handleUploadImage('logo', f)}
                      onClear={() => updateField('logo_data_url', null)}
                    />
                    {draft.logo_data_url && (
                      <div className="grid grid-cols-2 gap-3 pt-1">
                        <div className="flex flex-col gap-1">
                          <span className="text-xs font-medium text-muted-foreground">Logo Position</span>
                          <div className="inline-flex rounded-lg border border-input bg-background p-0.5">
                            {(['left', 'center', 'right'] as const).map((pos) => (
                              <button
                                key={pos}
                                type="button"
                                onClick={() => updateField('logo_position', pos)}
                                className={cn(
                                  'flex-1 rounded-md py-1 text-xs capitalize transition',
                                  draft.logo_position === pos
                                    ? 'bg-primary text-primary-foreground font-medium'
                                    : 'text-muted-foreground hover:text-foreground',
                                )}
                              >
                                {pos}
                              </button>
                            ))}
                          </div>
                        </div>
                        <div className="flex flex-col gap-1">
                          <span className="text-xs font-medium text-muted-foreground">
                            Logo Size ({draft.logo_size_px}px)
                          </span>
                          <input
                            type="range"
                            min={28}
                            max={140}
                            step={4}
                            value={draft.logo_size_px}
                            onChange={(e) => updateField('logo_size_px', Number(e.target.value))}
                            className="mt-1.5 accent-primary"
                          />
                        </div>
                      </div>
                    )}
                  </section>

                  <section className="space-y-3 rounded-xl border border-border/80 bg-background/40 p-4">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="font-heading text-xs font-semibold tracking-wider text-muted-foreground uppercase">
                        2. Clinic Headings &amp; Footer
                      </h3>
                    </div>

                    <div className="grid gap-3 sm:grid-cols-2">
                      <div className="flex flex-col gap-1 sm:col-span-2">
                        <label className="text-xs font-medium text-muted-foreground">Template Name</label>
                        <input
                          className={inputClass}
                          value={draft.name}
                          placeholder="My Clinic Template"
                          onChange={(e) => updateField('name', e.target.value)}
                        />
                      </div>
                      <div className="flex flex-col gap-1 sm:col-span-2">
                        <label className="text-xs font-medium text-muted-foreground">
                          Clinic / Hospital Title
                        </label>
                        <input
                          className={inputClass}
                          value={draft.clinic_title ?? ''}
                          placeholder="e.g. City Care Superspecialty Clinic"
                          onChange={(e) => updateField('clinic_title', e.target.value)}
                        />
                      </div>
                      <div className="flex flex-col gap-1 sm:col-span-2">
                        <label className="text-xs font-medium text-muted-foreground">
                          Subtitle / Specialties
                        </label>
                        <input
                          className={inputClass}
                          value={draft.subtitle ?? ''}
                          placeholder="e.g. Internal Medicine & Diabetes Centre"
                          onChange={(e) => updateField('subtitle', e.target.value)}
                        />
                      </div>
                      <div className="flex flex-col gap-1">
                        <label className="text-xs font-medium text-muted-foreground">
                          Doctor Name &amp; Credentials
                        </label>
                        <input
                          className={inputClass}
                          value={draft.doctor_line ?? ''}
                          placeholder="e.g. Dr. Meera Nair, MD"
                          onChange={(e) => updateField('doctor_line', e.target.value)}
                        />
                      </div>
                      <div className="flex flex-col gap-1">
                        <label className="text-xs font-medium text-muted-foreground">
                          Contact / Reg. Line
                        </label>
                        <input
                          className={inputClass}
                          value={draft.contact_line ?? ''}
                          placeholder="e.g. Reg 4512 · +91 98xxx xxxxx"
                          onChange={(e) => updateField('contact_line', e.target.value)}
                        />
                      </div>
                      <div className="flex flex-col gap-1">
                        <label className="text-xs font-medium text-muted-foreground">
                          Signature Name
                        </label>
                        <input
                          className={inputClass}
                          value={draft.signature_text ?? ''}
                          placeholder="e.g. Dr. Meera Nair"
                          onChange={(e) => updateField('signature_text', e.target.value)}
                        />
                      </div>
                      <div className="flex flex-col gap-1">
                        <label className="text-xs font-medium text-muted-foreground">
                          Footer Note
                        </label>
                        <input
                          className={inputClass}
                          value={draft.footer_note ?? ''}
                          placeholder="e.g. Timings: Mon–Sat 9am–6pm"
                          onChange={(e) => updateField('footer_note', e.target.value)}
                        />
                      </div>
                    </div>

                    <label className="flex cursor-pointer items-center gap-2 pt-1 text-xs text-muted-foreground">
                      <input
                        type="checkbox"
                        checked={draft.use_rx_header_fallback}
                        onChange={(e) => updateField('use_rx_header_fallback', e.target.checked)}
                        className="size-4 rounded accent-primary"
                      />
                      <span>
                        Fall back to extracted prescription clinic/doctor info when custom headings above are blank
                      </span>
                    </label>
                  </section>
                </div>

                {/* Right column: Style & Drag-and-Drop Sections */}
                <div className="space-y-4">
                  <section className="space-y-3 rounded-xl border border-border/80 bg-background/40 p-4">
                    <h3 className="font-heading text-xs font-semibold tracking-wider text-muted-foreground uppercase">
                      3. Style &amp; Layout
                    </h3>

                    <div className="flex flex-col gap-1.5">
                      <span className="text-xs font-medium text-muted-foreground">Accent Color</span>
                      <div className="flex flex-wrap items-center gap-2">
                        {ACCENT_PRESETS.map((p) => (
                          <button
                            key={p.hex}
                            type="button"
                            title={p.label}
                            aria-label={p.label}
                            onClick={() => updateField('accent_color', p.hex)}
                            className={cn(
                              'size-7 rounded-full border-2 transition',
                              draft.accent_color.toUpperCase() === p.hex.toUpperCase()
                                ? 'scale-110 border-foreground ring-2 ring-primary/30'
                                : 'border-white/80 hover:scale-105',
                            )}
                            style={{ backgroundColor: p.hex }}
                          />
                        ))}
                        <label className="ml-1 inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-input bg-background px-2 py-1 text-xs">
                          <input
                            type="color"
                            value={draft.accent_color}
                            onChange={(e) => updateField('accent_color', e.target.value)}
                            className="h-5 w-6 cursor-pointer border-0 bg-transparent p-0"
                          />
                          <span className="font-mono text-[11px] uppercase">{draft.accent_color}</span>
                        </label>
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-2.5">
                      <div className="flex flex-col gap-1">
                        <span className="text-xs font-medium text-muted-foreground">Font</span>
                        <div className="inline-flex rounded-lg border border-input bg-background p-0.5">
                          {(['sans', 'serif'] as const).map((f) => (
                            <button
                              key={f}
                              type="button"
                              onClick={() => updateField('font_family', f)}
                              className={cn(
                                'flex-1 rounded-md py-1 text-xs capitalize',
                                draft.font_family === f
                                  ? 'bg-primary text-primary-foreground font-medium'
                                  : 'text-muted-foreground hover:text-foreground',
                              )}
                            >
                              {f}
                            </button>
                          ))}
                        </div>
                      </div>

                      <div className="flex flex-col gap-1">
                        <span className="text-xs font-medium text-muted-foreground">Header Align</span>
                        <div className="inline-flex rounded-lg border border-input bg-background p-0.5">
                          {(['split', 'left', 'center'] as const).map((a) => (
                            <button
                              key={a}
                              type="button"
                              onClick={() => updateField('header_align', a)}
                              className={cn(
                                'flex-1 rounded-md py-1 text-xs capitalize',
                                draft.header_align === a
                                  ? 'bg-primary text-primary-foreground font-medium'
                                  : 'text-muted-foreground hover:text-foreground',
                              )}
                            >
                              {a}
                            </button>
                          ))}
                        </div>
                      </div>

                      <div className="flex flex-col gap-1">
                        <span className="text-xs font-medium text-muted-foreground">Medicines</span>
                        <div className="inline-flex rounded-lg border border-input bg-background p-0.5">
                          {(['table', 'list'] as const).map((m) => (
                            <button
                              key={m}
                              type="button"
                              onClick={() => updateField('medicines_style', m)}
                              className={cn(
                                'flex-1 rounded-md py-1 text-xs capitalize',
                                draft.medicines_style === m
                                  ? 'bg-primary text-primary-foreground font-medium'
                                  : 'text-muted-foreground hover:text-foreground',
                              )}
                            >
                              {m}
                            </button>
                          ))}
                        </div>
                      </div>
                    </div>
                  </section>

                  <section className="space-y-2.5 rounded-xl border border-border/80 bg-background/40 p-4">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="font-heading text-xs font-semibold tracking-wider text-muted-foreground uppercase">
                        4. Sections (Drag to Reorder &amp; Rename)
                      </h3>
                    </div>
                    <p className="text-[11px] text-muted-foreground">
                      Drag rows via the handle (or use ↑ / ↓), rename any heading, or toggle section visibility.
                    </p>

                    <ul className="space-y-1.5">
                      {draft.sections.map((sec, idx) => (
                        <li
                          key={sec.id}
                          draggable
                          onDragStart={(e) => {
                            setDragIndex(idx)
                            e.dataTransfer.effectAllowed = 'move'
                          }}
                          onDragOver={(e) => {
                            e.preventDefault()
                            if (overIndex !== idx) setOverIndex(idx)
                          }}
                          onDrop={(e) => {
                            e.preventDefault()
                            if (dragIndex !== null) moveSection(dragIndex, idx)
                            setDragIndex(null)
                            setOverIndex(null)
                          }}
                          onDragEnd={() => {
                            setDragIndex(null)
                            setOverIndex(null)
                          }}
                          className={cn(
                            'flex items-center gap-2 rounded-lg border px-2.5 py-1.5 transition',
                            sec.visible
                              ? 'border-border bg-card'
                              : 'border-dashed border-border/60 bg-muted/40 opacity-65',
                            overIndex === idx && dragIndex !== idx && 'ring-2 ring-primary/50',
                          )}
                        >
                          <span
                            className="cursor-grab text-muted-foreground hover:text-foreground"
                            title="Drag to reorder"
                          >
                            <GripVertical className="size-4" />
                          </span>
                          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                            <input
                              aria-label={`Heading for ${sec.id}`}
                              value={sec.label}
                              onChange={(e) => updateSection(idx, { label: e.target.value })}
                              placeholder={sec.id}
                              className="h-7 w-full rounded border border-input bg-background px-2 text-xs font-medium focus:border-primary focus:outline-none"
                            />
                            <span className="text-[10px] text-muted-foreground">
                              {SECTION_ROLE_HINT[sec.id]}
                            </span>
                          </div>
                          <button
                            type="button"
                            onClick={() => updateSection(idx, { visible: !sec.visible })}
                            aria-label={sec.visible ? `Hide ${sec.label}` : `Show ${sec.label}`}
                            title={sec.visible ? 'Visible (click to hide)' : 'Hidden (click to show)'}
                            className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                          >
                            {sec.visible ? (
                              <Eye className="size-4 text-primary" />
                            ) : (
                              <EyeOff className="size-4" />
                            )}
                          </button>
                          <div className="flex items-center gap-0.5">
                            <button
                              type="button"
                              disabled={idx === 0}
                              onClick={() => moveSection(idx, idx - 1)}
                              aria-label={`Move ${sec.label} up`}
                              className="rounded p-1 text-muted-foreground hover:bg-muted disabled:opacity-30"
                            >
                              <ArrowUp className="size-3.5" />
                            </button>
                            <button
                              type="button"
                              disabled={idx === draft.sections.length - 1}
                              onClick={() => moveSection(idx, idx + 1)}
                              aria-label={`Move ${sec.label} down`}
                              className="rounded p-1 text-muted-foreground hover:bg-muted disabled:opacity-30"
                            >
                              <ArrowDown className="size-3.5" />
                            </button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  </section>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-muted/20 px-5 py-3.5">
          <Button
            variant="outline"
            size="sm"
            disabled={loading || saving || Boolean(uploadingKind)}
            onClick={handleReset}
          >
            <RotateCcw className="size-3.5" />
            Reset Fields
          </Button>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              disabled={saving || Boolean(uploadingKind)}
              onClick={onClose}
            >
              Cancel
            </Button>
            {editingId && (
              <Button
                variant="outline"
                size="sm"
                disabled={loading || saving || Boolean(uploadingKind)}
                onClick={() => handleSave(true)}
              >
                <CopyPlus className="size-3.5" />
                Save as New Preset
              </Button>
            )}
            <Button
              size="sm"
              disabled={loading || saving || Boolean(uploadingKind)}
              onClick={() => handleSave(false)}
            >
              {saving
                ? 'Saving…'
                : editingId
                  ? 'Update & Use Template'
                  : 'Save & Use Template'}
            </Button>
          </div>
        </div>
      </div>
    </div>
  )
}
