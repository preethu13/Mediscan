'use client'

import { ArrowDown, ArrowUp, X } from 'lucide-react'
import { moveItem } from '@/lib/rx-utils'
import type { DocumentBlock } from '@/lib/types'
import { cn } from '@/lib/utils'
import { inputClass } from './fields'

const select = 'h-8 rounded-lg border border-input bg-background/60 px-1.5 text-xs focus:border-primary focus:outline-none'

export function DocumentBlocksEditor({ blocks, onChange }: { blocks: DocumentBlock[]; onChange: (b: DocumentBlock[]) => void }) {
  const update = (i: number, patch: Partial<DocumentBlock>) => onChange(blocks.map((b, idx) => (idx === i ? { ...b, ...patch } : b)))

  return (
    <ol className="flex flex-col gap-2">
      {blocks.map((blk, i) => (
        <li key={i} className="flex flex-col gap-2 rounded-xl border border-border bg-background/40 p-2 sm:flex-row sm:items-center">
          <span className="hidden w-6 shrink-0 text-right font-mono text-xs text-muted-foreground sm:block">{i + 1}</span>
          <input
            aria-label={`Line ${i + 1} text`}
            value={blk.text}
            placeholder="(blank spacer line)"
            onChange={(e) => update(i, { text: e.target.value })}
            className={cn(inputClass, 'h-8 py-1', blk.bold && 'font-semibold')}
            style={{ paddingLeft: `${12 + blk.indent * 10}px` }}
          />
          <div className="flex flex-wrap shrink-0 items-center gap-1">
            <input
              aria-label={`Line ${i + 1} bracket group`}
              value={blk.group ?? ''}
              placeholder="Group {"
              title="Margin bracket label (e.g. after meals)"
              onChange={(e) => update(i, { group: e.target.value })}
              className={cn(select, 'w-24 px-2')}
            />
            <select aria-label={`Line ${i + 1} alignment`} className={select} value={blk.align} onChange={(e) => update(i, { align: e.target.value as DocumentBlock['align'] })}>
              <option value="left">Left</option>
              <option value="center">Center</option>
              <option value="right">Right</option>
            </select>
            <select aria-label={`Line ${i + 1} size`} className={select} value={blk.size} onChange={(e) => update(i, { size: e.target.value as DocumentBlock['size'] })}>
              <option value="xs">XS</option>
              <option value="sm">SM</option>
              <option value="md">MD</option>
              <option value="lg">LG</option>
            </select>
            <button
              type="button"
              aria-label={`Line ${i + 1} bold`}
              aria-pressed={blk.bold}
              onClick={() => update(i, { bold: !blk.bold })}
              className={cn('size-8 rounded-lg border text-xs font-bold transition', blk.bold ? 'border-primary bg-primary text-primary-foreground' : 'border-input hover:bg-muted')}
            >
              B
            </button>
            <input
              type="number"
              min={0}
              max={6}
              aria-label={`Line ${i + 1} indent`}
              title="Indent"
              value={blk.indent}
              onChange={(e) => update(i, { indent: Math.min(6, Math.max(0, Number(e.target.value) || 0)) })}
              className={cn(select, 'w-12 text-center')}
            />
            <button type="button" aria-label={`Move line ${i + 1} up`} disabled={i === 0} onClick={() => onChange(moveItem(blocks, i, -1))} className="flex size-8 items-center justify-center rounded-lg hover:bg-muted disabled:opacity-30">
              <ArrowUp className="size-3.5" />
            </button>
            <button type="button" aria-label={`Move line ${i + 1} down`} disabled={i === blocks.length - 1} onClick={() => onChange(moveItem(blocks, i, 1))} className="flex size-8 items-center justify-center rounded-lg hover:bg-muted disabled:opacity-30">
              <ArrowDown className="size-3.5" />
            </button>
            <button type="button" aria-label={`Delete line ${i + 1}`} onClick={() => onChange(blocks.filter((_, idx) => idx !== i))} className="flex size-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-destructive/10 hover:text-destructive">
              <X className="size-3.5" />
            </button>
          </div>
        </li>
      ))}
    </ol>
  )
}
