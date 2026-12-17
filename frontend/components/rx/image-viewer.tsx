'use client'

import { ChevronLeft, ChevronRight, Maximize2, Minus, Plus, RotateCcw, RotateCw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { cn } from '@/lib/utils'

const clamp = (v: number) => Math.min(4, Math.max(0.5, v))
const INITIAL = { scale: 1, rotate: 0, x: 0, y: 0, fitWidth: false }

export function ImageViewer({ pageCount, getUrl }: { pageCount: number; getUrl: (page: number) => string }) {
  const [page, setPage] = useState(0)
  const [t, setT] = useState(INITIAL)
  const canvasRef = useRef<HTMLDivElement>(null)
  const drag = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null)

  useEffect(() => {
    const el = canvasRef.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      setT((s) => ({ ...s, scale: clamp(s.scale + (e.deltaY < 0 ? 0.15 : -0.15)) }))
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  const goPage = (p: number) => {
    setPage(p)
    setT(INITIAL)
  }

  const btn = 'inline-flex size-8 items-center justify-center rounded-lg text-foreground transition hover:bg-muted disabled:opacity-40 disabled:hover:bg-transparent'

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-lg">
      <div role="toolbar" aria-label="Image controls" className="flex flex-wrap items-center gap-1 border-b border-border px-2 py-1.5">
        {pageCount > 1 && (
          <>
            <button type="button" className={btn} disabled={page === 0} onClick={() => goPage(page - 1)} aria-label="Previous page">
              <ChevronLeft className="size-4" />
            </button>
            <span className="px-1 text-xs font-medium tabular-nums">
              {page + 1}/{pageCount}
            </span>
            <button type="button" className={btn} disabled={page >= pageCount - 1} onClick={() => goPage(page + 1)} aria-label="Next page">
              <ChevronRight className="size-4" />
            </button>
            <span className="mx-1 h-5 w-px bg-border" />
          </>
        )}
        <button type="button" className={btn} onClick={() => setT((s) => ({ ...s, scale: clamp(s.scale - 0.25) }))} aria-label="Zoom out">
          <Minus className="size-4" />
        </button>
        <span className="w-11 text-center text-xs tabular-nums text-muted-foreground">{Math.round(t.scale * 100)}%</span>
        <button type="button" className={btn} onClick={() => setT((s) => ({ ...s, scale: clamp(s.scale + 0.25) }))} aria-label="Zoom in">
          <Plus className="size-4" />
        </button>
        <button type="button" className={btn} onClick={() => setT((s) => ({ ...s, rotate: (s.rotate + 90) % 360 }))} aria-label="Rotate 90 degrees">
          <RotateCw className="size-4" />
        </button>
        <button
          type="button"
          aria-pressed={t.fitWidth}
          onClick={() => setT((s) => ({ ...s, fitWidth: !s.fitWidth, scale: 1, x: 0, y: 0 }))}
          className={cn('inline-flex h-8 items-center gap-1 rounded-lg px-2 text-xs font-medium transition', t.fitWidth ? 'bg-primary text-primary-foreground' : 'hover:bg-muted')}
        >
          <Maximize2 className="size-3.5" aria-hidden /> Fit
        </button>
        <button type="button" onClick={() => setT(INITIAL)} className="ml-auto inline-flex h-8 items-center gap-1 rounded-lg px-2 text-xs font-medium hover:bg-muted">
          <RotateCcw className="size-3.5" aria-hidden /> Reset
        </button>
      </div>
      <div
        ref={canvasRef}
        className="relative flex-1 cursor-grab touch-none overflow-hidden bg-muted/50 select-none active:cursor-grabbing"
        style={{ backgroundImage: 'radial-gradient(var(--grid) 1.5px, transparent 1.5px)', backgroundSize: '16px 16px' }}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId)
          drag.current = { x: e.clientX, y: e.clientY, ox: t.x, oy: t.y }
        }}
        onPointerMove={(e) => {
          const d = drag.current
          if (!d) return
          setT((s) => ({ ...s, x: d.ox + e.clientX - d.x, y: d.oy + e.clientY - d.y }))
        }}
        onPointerUp={() => (drag.current = null)}
        onPointerCancel={() => (drag.current = null)}
      >
        <div className="absolute inset-0 flex items-center justify-center p-4">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            key={page}
            src={getUrl(page)}
            alt={`Original prescription, page ${page + 1}`}
            draggable={false}
            className={cn('animate-in rounded-md shadow-xl fade-in', t.fitWidth ? 'w-full max-w-none' : 'max-h-full max-w-full object-contain')}
            style={{
              transform: `translate(${t.x}px, ${t.y}px) scale(${t.scale}) rotate(${t.rotate}deg)`,
              transition: drag.current ? 'none' : 'transform 0.2s ease-out',
            }}
          />
        </div>
      </div>
    </div>
  )
}
