'use client'

import { useId } from 'react'
import { cn } from '@/lib/utils'

export const inputClass =
  'w-full rounded-lg border border-input bg-background/60 px-3 py-2 text-sm transition placeholder:text-muted-foreground/60 focus:border-primary focus:ring-2 focus:ring-primary/20 focus:outline-none'

export function TextField({
  label,
  value,
  onChange,
  placeholder,
  className,
}: {
  label: string
  value: string | null
  onChange: (v: string) => void
  placeholder?: string
  className?: string
}) {
  const id = useId()
  return (
    <div className={cn('flex flex-col gap-1.5', className)}>
      <label htmlFor={id} className="text-xs font-medium text-muted-foreground">
        {label}
      </label>
      <input id={id} className={inputClass} value={value ?? ''} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
    </div>
  )
}

export function TextArea({
  label,
  value,
  onChange,
  rows = 3,
  hint,
  mono,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  rows?: number
  hint?: string
  mono?: boolean
}) {
  const id = useId()
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-xs font-medium text-muted-foreground">
        {label}
        {hint && <span className="ml-1 font-normal opacity-70">· {hint}</span>}
      </label>
      <textarea id={id} rows={rows} className={cn(inputClass, 'resize-y leading-relaxed', mono && 'font-mono')} value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  )
}

export function Section({
  icon,
  title,
  action,
  children,
  delay = 0,
}: {
  icon: React.ReactNode
  title: string
  action?: React.ReactNode
  children: React.ReactNode
  delay?: number
}) {
  return (
    <section className="animate-rise flex flex-col gap-4 rounded-2xl border border-border bg-card p-4 shadow-sm md:p-5" style={{ animationDelay: `${delay}ms` }}>
      <div className="flex items-center gap-2.5">
        <span className="flex size-8 items-center justify-center rounded-lg bg-primary/12 text-primary">{icon}</span>
        <h3 className="font-heading font-semibold">{title}</h3>
        {action && <div className="ml-auto">{action}</div>}
      </div>
      {children}
    </section>
  )
}

export function SmallButton({ className, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      {...props}
      className={cn(
        'inline-flex h-8 items-center justify-center gap-1 rounded-lg border border-border bg-card px-2.5 text-xs font-medium transition hover:bg-muted disabled:pointer-events-none disabled:opacity-40',
        className,
      )}
    />
  )
}
