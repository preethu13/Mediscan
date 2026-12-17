'use client'

import { HeartPulse, Plus, Stethoscope, Syringe, Thermometer } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

type Kind = 'capsule' | 'tablet' | 'stethoscope' | 'syringe' | 'heart' | 'cross' | 'thermo' | 'blister'

interface Item {
  kind: Kind
  x: number
  y: number
  size: number
  rot: number
  depth: number
  speed: number
  phase: number
}

const KINDS: Kind[] = ['capsule', 'tablet', 'stethoscope', 'capsule', 'syringe', 'tablet', 'heart', 'blister', 'cross', 'capsule', 'thermo', 'tablet']

function rand(seed: number) {
  const x = Math.sin(seed * 9301 + 49297) * 233280
  return x - Math.floor(x)
}

const ITEMS: Item[] = Array.from({ length: 22 }, (_, i) => ({
  kind: KINDS[i % KINDS.length],
  x: 3 + rand(i + 1) * 92,
  y: 4 + rand(i + 101) * 88,
  size: 22 + rand(i + 201) * 26,
  rot: rand(i + 301) * 360,
  depth: 0.3 + rand(i + 401) * 0.9,
  speed: 0.25 + rand(i + 501) * 0.5,
  phase: rand(i + 601) * Math.PI * 2,
}))

function Shape({ kind, size }: { kind: Kind; size: number }) {
  switch (kind) {
    case 'capsule':
      return (
        <div
          className="relative flex overflow-hidden rounded-full shadow-lg ring-1 ring-foreground/10"
          style={{ width: size * 2.3, height: size }}
        >
          <span className="flex-1 bg-primary" />
          <span className="flex-1 bg-accent" />
          <span className="absolute inset-x-2 top-1 h-1/4 rounded-full bg-card/50" />
        </div>
      )
    case 'tablet':
      return (
        <div
          className="relative flex items-center justify-center rounded-full border-2 border-primary/40 bg-card shadow-md"
          style={{ width: size * 1.3, height: size * 1.3 }}
        >
          <span className="h-0.5 w-3/5 rounded-full bg-primary/30" />
        </div>
      )
    case 'blister':
      return (
        <div
          className="grid grid-cols-3 gap-1 rounded-md border border-border bg-muted/80 p-1.5 shadow-md"
          style={{ width: size * 2.2 }}
        >
          {Array.from({ length: 6 }).map((_, i) => (
            <span key={i} className="aspect-square rounded-full border border-primary/30 bg-card" />
          ))}
        </div>
      )
    case 'stethoscope':
      return <Stethoscope className="text-primary" style={{ width: size * 2, height: size * 2 }} strokeWidth={1.4} />
    case 'syringe':
      return <Syringe className="text-accent" style={{ width: size * 1.6, height: size * 1.6 }} strokeWidth={1.4} />
    case 'heart':
      return <HeartPulse className="text-accent" style={{ width: size * 1.5, height: size * 1.5 }} strokeWidth={1.5} />
    case 'thermo':
      return <Thermometer className="text-primary" style={{ width: size * 1.5, height: size * 1.5 }} strokeWidth={1.4} />
    case 'cross':
      return (
        <div className="flex items-center justify-center rounded-lg bg-primary/15" style={{ width: size * 1.3, height: size * 1.3 }}>
          <Plus className="text-primary" style={{ width: size, height: size }} strokeWidth={3} />
        </div>
      )
  }
}

export function MedicalBackground() {
  const refs = useRef<(HTMLDivElement | null)[]>([])
  const [mounted, setMounted] = useState(false)

  useEffect(() => setMounted(true), [])

  useEffect(() => {
    if (!mounted) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return

    const pointer = { x: -9999, y: -9999, nx: 0, ny: 0 }
    const smooth = { nx: 0, ny: 0 }
    const physics = ITEMS.map(() => ({ ox: 0, oy: 0, vx: 0, vy: 0, spin: 0 }))

    const onMove = (e: PointerEvent) => {
      pointer.x = e.clientX
      pointer.y = e.clientY
      pointer.nx = (e.clientX / window.innerWidth) * 2 - 1
      pointer.ny = (e.clientY / window.innerHeight) * 2 - 1
    }
    const onLeave = () => {
      pointer.x = -9999
      pointer.y = -9999
    }
    const onDown = (e: PointerEvent) => {
      ITEMS.forEach((item, i) => {
        const cx = (item.x / 100) * window.innerWidth + physics[i].ox
        const cy = (item.y / 100) * window.innerHeight + physics[i].oy
        const dx = cx - e.clientX
        const dy = cy - e.clientY
        const d = Math.hypot(dx, dy) || 1
        if (d < 360) {
          const f = (1 - d / 360) * 22
          physics[i].vx += (dx / d) * f
          physics[i].vy += (dy / d) * f
          physics[i].spin += (Math.random() - 0.5) * 30
        }
      })
    }

    let frame = 0
    const tick = (t: number) => {
      smooth.nx += (pointer.nx - smooth.nx) * 0.05
      smooth.ny += (pointer.ny - smooth.ny) * 0.05
      const w = window.innerWidth
      const h = window.innerHeight

      ITEMS.forEach((item, i) => {
        const el = refs.current[i]
        if (!el) return
        const p = physics[i]
        const time = (t / 1000) * item.speed + item.phase
        const fx = Math.sin(time) * 14
        const fy = Math.cos(time * 0.8) * 18
        const px = -smooth.nx * item.depth * 40
        const py = -smooth.ny * item.depth * 40

        const cx = (item.x / 100) * w + fx + px + p.ox
        const cy = (item.y / 100) * h + fy + py + p.oy
        const dx = cx - pointer.x
        const dy = cy - pointer.y
        const d = Math.hypot(dx, dy) || 1
        if (d < 170) {
          const force = (1 - d / 170) * 1.6
          p.vx += (dx / d) * force
          p.vy += (dy / d) * force
          p.spin += force * 0.6
        }
        p.vx += -p.ox * 0.012
        p.vy += -p.oy * 0.012
        p.vx *= 0.9
        p.vy *= 0.9
        p.spin *= 0.95
        p.ox += p.vx
        p.oy += p.vy

        const rot = item.rot + Math.sin(time * 0.6) * 10 + p.spin
        el.style.transform = `translate3d(${fx + px + p.ox}px, ${fy + py + p.oy}px, 0) rotate(${rot}deg)`
      })
      frame = requestAnimationFrame(tick)
    }

    window.addEventListener('pointermove', onMove, { passive: true })
    window.addEventListener('pointerdown', onDown, { passive: true })
    document.addEventListener('pointerleave', onLeave)
    frame = requestAnimationFrame(tick)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerdown', onDown)
      document.removeEventListener('pointerleave', onLeave)
    }
  }, [mounted])

  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div
        className="absolute inset-0"
        style={{
          backgroundImage:
            'linear-gradient(var(--grid) 1px, transparent 1px), linear-gradient(90deg, var(--grid) 1px, transparent 1px)',
          backgroundSize: '28px 28px',
        }}
      />
      <svg className="absolute inset-x-0 top-[62%] h-32 w-full" viewBox="0 0 1200 120" preserveAspectRatio="none">
        <path
          className="animate-ecg"
          d="M0 60 H180 L200 60 L215 30 L230 95 L245 15 L262 75 L275 60 H480 L500 60 L515 30 L530 95 L545 15 L562 75 L575 60 H780 L800 60 L815 30 L830 95 L845 15 L862 75 L875 60 H1080 L1100 60 L1115 30 L1130 95 L1145 15 L1162 75 L1175 60 H1200"
          fill="none"
          stroke="var(--primary)"
          strokeOpacity="0.22"
          strokeWidth="2"
          strokeLinejoin="round"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      {mounted && ITEMS.map((item, i) => (
        <div
          key={i}
          ref={(el) => {
            refs.current[i] = el
          }}
          className={`absolute will-change-transform ${i > 12 ? 'hidden md:block' : ''}`}
          style={{
            left: `${item.x}%`,
            top: `${item.y}%`,
            opacity: 0.16 + item.depth * 0.22,
            filter: item.depth < 0.55 ? 'blur(1.5px)' : undefined,
            transform: `rotate(${item.rot}deg)`,
          }}
        >
          <Shape kind={item.kind} size={item.size * (0.7 + item.depth * 0.4)} />
        </div>
      ))}
    </div>
  )
}
