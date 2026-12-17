'use client'

import { AlertTriangle, CloudUpload, History, Moon, Plus, Sun } from 'lucide-react'
import type { HealthResponse, View } from '@/lib/types'

interface HeaderProps {
  view: View
  historyCount: number
  theme: 'light' | 'dark'
  health?: HealthResponse
  healthError: boolean
  demo: boolean
  onHome: () => void
  onNew: () => void
  onHistory: () => void
  onToggleTheme: () => void
}

export function AppHeader(props: HeaderProps) {
  const { view, historyCount, theme, demo } = props
  return (
    <header className="sticky top-0 z-30 border-b border-border/70 bg-background/75 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-3 md:px-6">
        <button
          type="button"
          onClick={props.onHome}
          className="group flex items-center gap-2.5 rounded-lg focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <span className="relative flex size-9 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-md transition-transform group-hover:scale-105">
            <svg viewBox="0 0 24 24" fill="none" className="size-5" aria-hidden="true">
              <path
                d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
              />
              <path
                d="M12 8v8M8 12h8"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
            </svg>
            <span className="absolute -top-0.5 -right-0.5 size-2.5 rounded-full bg-accent ring-2 ring-background" />
          </span>
          <span className="font-heading text-lg font-bold tracking-tight">MediScan</span>
        </button>

        {demo && (
          <span className="ml-2 hidden items-center gap-2 rounded-full border border-border bg-card/70 px-2.5 py-1 text-xs text-muted-foreground md:inline-flex">
            <span className="size-2 rounded-full animate-pulse bg-primary" />
            Demo mode
          </span>
        )}

        <nav className="ml-auto flex items-center gap-2" aria-label="Main">
          {view !== 'upload' && (
            <button
              type="button"
              onClick={props.onNew}
              className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-2 text-sm font-medium text-primary-foreground shadow-sm transition hover:brightness-110"
            >
              <Plus className="size-4" aria-hidden />
              <span className="hidden sm:inline">New Upload</span>
              <span className="sr-only sm:hidden">New upload</span>
            </button>
          )}
          <button
            type="button"
            onClick={props.onHistory}
            className="relative inline-flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2 text-sm font-medium transition hover:bg-muted"
          >
            <History className="size-4" aria-hidden />
            <span className="hidden sm:inline">History</span>
            {historyCount > 0 && (
              <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-accent px-1 text-[11px] font-semibold text-accent-foreground">
                {historyCount}
                <span className="sr-only"> prescriptions</span>
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={props.onToggleTheme}
            aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            className="inline-flex size-9 items-center justify-center rounded-lg border border-border bg-card transition hover:bg-muted"
          >
            {theme === 'dark' ? <Sun className="size-4" /> : <Moon className="size-4" />}
          </button>
        </nav>
      </div>
    </header>
  )
}

export function SafetyBanner() {
  return (
    <div role="note" className="bg-accent/12 text-foreground">
      <div className="mx-auto flex max-w-7xl items-center justify-center gap-2 px-4 py-1.5 text-center text-xs md:text-sm">
        <AlertTriangle className="size-4 shrink-0 text-accent" aria-hidden />
        <p className="text-pretty">
          <strong className="font-semibold">AI-generated draft</strong> — please verify every field against the original
          prescription before clinical or pharmacy use.
        </p>
      </div>
    </div>
  )
}

export function OfflineNotice({ onDemo }: { onDemo: () => void }) {
  return (
    <div role="status" className="border-b border-border bg-card/80 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-center gap-x-3 gap-y-1 px-4 py-2 text-sm">
        <CloudUpload className="size-4 text-muted-foreground" aria-hidden />
        <p className="text-muted-foreground">
          Can&apos;t reach the extraction backend at <code className="font-mono text-foreground">/healthz</code>.
        </p>
        <button type="button" onClick={onDemo} className="font-medium text-primary underline underline-offset-4">
          Explore with demo data
        </button>
      </div>
    </div>
  )
}
