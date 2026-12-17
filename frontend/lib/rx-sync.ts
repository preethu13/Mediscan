import type { Doctor, DocumentBlock, Medicine, Patient, Prescription } from './types'

const isNonEmpty = (v: string | null | undefined): v is string =>
  typeof v === 'string' && v.trim() !== ''

/**
 * Compute the changed token/phrase span between oldText and newText on word/separator boundaries.
 * Falls back to full trimmed strings when changes span the whole line.
 */
function extractChangedSpan(oldText: string, newText: string): { oldSpan: string; newSpan: string } {
  const a = oldText.trim()
  const b = newText.trim()
  if (a === b) return { oldSpan: '', newSpan: '' }
  if (!a) return { oldSpan: '', newSpan: b }
  if (!b) return { oldSpan: a, newSpan: '' }

  let prefix = 0
  const minLen = Math.min(a.length, b.length)
  while (prefix < minLen && a[prefix] === b[prefix]) {
    prefix += 1
  }

  let suffix = 0
  while (
    suffix < minLen - prefix &&
    a[a.length - 1 - suffix] === b[b.length - 1 - suffix]
  ) {
    suffix += 1
  }

  const isBoundary = (ch: string) => /[\s:;,/()[\]{}–—-]/.test(ch)
  while (prefix > 0 && !isBoundary(a[prefix - 1])) {
    prefix -= 1
  }
  while (suffix > 0 && !isBoundary(a[a.length - suffix])) {
    suffix -= 1
  }

  const oldSpan = a.slice(prefix, a.length - suffix).trim()
  const newSpan = b.slice(prefix, b.length - suffix).trim()
  return {
    oldSpan: oldSpan || a,
    newSpan,
  }
}

function replaceCaseInsensitive(haystack: string | null, needle: string, replacement: string): string | null {
  if (!haystack || !needle) return haystack
  const idx = haystack.toLowerCase().indexOf(needle.toLowerCase())
  if (idx === -1) return haystack
  const next = `${haystack.slice(0, idx)}${replacement}${haystack.slice(idx + needle.length)}`.trim()
  return next === '' ? null : next
}

function medTitleVariants(med: Medicine): string[] {
  const variants: string[] = []
  const form = (med.form ?? '').trim()
  const name = (med.name ?? '').trim()
  const strength = (med.strength ?? '').trim()
  if (form && name && strength) variants.push(`${form} ${name} ${strength}`)
  if (name && strength) variants.push(`${name} ${strength}`)
  if (form && name) variants.push(`${form} ${name}`)
  if (name) variants.push(name)
  return variants
}

function findMatchingMedicineIndex(blocks: DocumentBlock[], blockIndex: number, medicines: Medicine[]): number {
  const line = (blocks[blockIndex]?.text ?? '').toLowerCase()
  for (let m = 0; m < medicines.length; m += 1) {
    const name = (medicines[m].name ?? '').trim().toLowerCase()
    if (name && line.includes(name)) return m
  }
  // If this is a dose/frequency/duration line right below a medicine line, match the nearest preceding medicine
  for (let b = blockIndex - 1; b >= 0 && b >= blockIndex - 3; b -= 1) {
    const prevLine = (blocks[b]?.text ?? '').toLowerCase()
    if (!prevLine.trim()) continue
    for (let m = 0; m < medicines.length; m += 1) {
      const name = (medicines[m].name ?? '').trim().toLowerCase()
      if (name && prevLine.includes(name)) return m
    }
  }
  return -1
}

function syncLineTextToMedicine(
  med: Medicine,
  oldLine: string,
  newLine: string,
  oldSpan: string,
  newSpan: string,
): Medicine {
  const next = { ...med }
  const oldTrim = oldLine.trim()
  const newTrim = newLine.trim()

  // 1. Try direct span replacement inside any subfield that contains oldSpan
  const subfields: (keyof Omit<Medicine, 'uncertain'>)[] = [
    'name',
    'strength',
    'form',
    'dose',
    'frequency',
    'duration',
    'route',
    'instructions',
  ]

  let replacedAny = false
  if (oldSpan) {
    for (const key of subfields) {
      const val = next[key]
      if (val && val.toLowerCase().includes(oldSpan.toLowerCase())) {
        next[key] = replaceCaseInsensitive(val, oldSpan, newSpan)
        replacedAny = true
      }
    }
  }

  // 2. If the whole medicine title changed across form/name/strength (e.g. "Tab. Augmentin 625mg" -> "Cap. Amox 500mg")
  if (!replacedAny && oldTrim) {
    const titleMatch = medTitleVariants(med).some(
      (variant) => variant.toLowerCase() === oldTrim.toLowerCase() || oldTrim.toLowerCase().includes(variant.toLowerCase()),
    )
    if (titleMatch) {
      next.name = newTrim || null
      next.form = null
      next.strength = null
      replacedAny = true
    }
  }

  // 3. Fallback: if dose/frequency/duration line changed completely
  if (!replacedAny && oldTrim) {
    if (med.frequency && oldTrim.toLowerCase().includes(med.frequency.toLowerCase())) {
      next.frequency = newTrim || null
      next.duration = null
    } else if (med.duration && oldTrim.toLowerCase().includes(med.duration.toLowerCase())) {
      next.duration = newTrim || null
    } else if (med.dose && oldTrim.toLowerCase().includes(med.dose.toLowerCase())) {
      next.dose = newTrim || null
    }
  }

  return next
}

function syncArrayText(items: string[], oldText: string, newText: string, oldSpan: string, newSpan: string): string[] {
  const oldTrim = oldText.trim()
  const newTrim = newText.trim()
  return items
    .map((item) => {
      const trimmed = item.trim()
      if (oldTrim && trimmed.toLowerCase() === oldTrim.toLowerCase()) {
        return newTrim
      }
      if (oldSpan && trimmed.toLowerCase().includes(oldSpan.toLowerCase())) {
        return replaceCaseInsensitive(trimmed, oldSpan, newSpan) ?? ''
      }
      return item
    })
    .filter((x) => x.trim() !== '')
}

function syncObjectFields<T extends object>(
  obj: T,
  oldText: string,
  newText: string,
  oldSpan: string,
  newSpan: string,
): T {
  const copy = { ...obj } as Record<string, unknown>
  const oldTrim = oldText.trim()
  const newTrim = newText.trim()
  for (const [k, rawVal] of Object.entries(copy)) {
    if (typeof rawVal !== 'string' || !rawVal.trim()) continue
    const val = rawVal.trim()
    if (oldTrim && val.toLowerCase() === oldTrim.toLowerCase()) {
      copy[k] = newTrim || null
    } else if (oldSpan && oldSpan.length >= 2 && val.toLowerCase().includes(oldSpan.toLowerCase())) {
      copy[k] = replaceCaseInsensitive(val, oldSpan, newSpan)
    }
  }
  return copy as T
}

export function syncDocumentBlocksEdit(prevRx: Prescription, nextBlocks: DocumentBlock[]): Prescription {
  const prevBlocks = prevRx.document_blocks
  const nextRx: Prescription = {
    ...prevRx,
    document_blocks: nextBlocks,
    raw_header: [...prevRx.raw_header],
    clinical_findings: [...prevRx.clinical_findings],
    investigations: [...prevRx.investigations],
    medicines: prevRx.medicines.map((m) => ({ ...m })),
    patient: { ...prevRx.patient },
    doctor: { ...prevRx.doctor },
  }

  // Case A: 1-to-1 edit (text, group, etc.)
  if (prevBlocks.length === nextBlocks.length) {
    for (let i = 0; i < nextBlocks.length; i += 1) {
      const oldBlk = prevBlocks[i]
      const newBlk = nextBlocks[i]

      if ((oldBlk.group ?? null) !== (newBlk.group ?? null)) {
        const medIdx = findMatchingMedicineIndex(nextBlocks, i, nextRx.medicines)
        if (medIdx !== -1) {
          const oldGrp = (oldBlk.group ?? '').trim()
          const newGrp = (newBlk.group ?? '').trim()
          const currentInst = (nextRx.medicines[medIdx].instructions ?? '').trim()
          if (!currentInst || (oldGrp && currentInst.toLowerCase() === oldGrp.toLowerCase())) {
            nextRx.medicines[medIdx] = { ...nextRx.medicines[medIdx], instructions: newGrp || null }
          }
        }
      }

      if (oldBlk.text === newBlk.text) continue
      const oldTrim = oldBlk.text.trim()
      const newTrim = newBlk.text.trim()
      if (!oldTrim) continue

      const { oldSpan, newSpan } = extractChangedSpan(oldBlk.text, newBlk.text)

      // Match against raw_header / clinical_findings / investigations
      nextRx.raw_header = syncArrayText(nextRx.raw_header, oldBlk.text, newBlk.text, oldSpan, newSpan)
      nextRx.clinical_findings = syncArrayText(
        nextRx.clinical_findings,
        oldBlk.text,
        newBlk.text,
        oldSpan,
        newSpan,
      )
      nextRx.investigations = syncArrayText(
        nextRx.investigations,
        oldBlk.text,
        newBlk.text,
        oldSpan,
        newSpan,
      )

      // Match against scalar fields
      if (isNonEmpty(nextRx.date)) {
        if (nextRx.date.trim().toLowerCase() === oldTrim.toLowerCase()) {
          nextRx.date = newTrim || null
        } else if (oldSpan && nextRx.date.toLowerCase().includes(oldSpan.toLowerCase())) {
          nextRx.date = replaceCaseInsensitive(nextRx.date, oldSpan, newSpan)
        }
      }
      if (isNonEmpty(nextRx.diagnosis)) {
        if (nextRx.diagnosis.trim().toLowerCase() === oldTrim.toLowerCase()) {
          nextRx.diagnosis = newTrim || null
        } else if (oldSpan && nextRx.diagnosis.toLowerCase().includes(oldSpan.toLowerCase())) {
          nextRx.diagnosis = replaceCaseInsensitive(nextRx.diagnosis, oldSpan, newSpan)
        }
      }
      if (isNonEmpty(nextRx.advice)) {
        if (nextRx.advice.trim().toLowerCase() === oldTrim.toLowerCase()) {
          nextRx.advice = newTrim || null
        } else if (oldSpan && nextRx.advice.toLowerCase().includes(oldSpan.toLowerCase())) {
          nextRx.advice = replaceCaseInsensitive(nextRx.advice, oldSpan, newSpan)
        }
      }
      if (isNonEmpty(nextRx.follow_up)) {
        if (nextRx.follow_up.trim().toLowerCase() === oldTrim.toLowerCase()) {
          nextRx.follow_up = newTrim || null
        } else if (oldSpan && nextRx.follow_up.toLowerCase().includes(oldSpan.toLowerCase())) {
          nextRx.follow_up = replaceCaseInsensitive(nextRx.follow_up, oldSpan, newSpan)
        }
      }

      // Match against patient & doctor
      nextRx.patient = syncObjectFields<Patient>(nextRx.patient, oldBlk.text, newBlk.text, oldSpan, newSpan)
      nextRx.doctor = syncObjectFields<Doctor>(nextRx.doctor, oldBlk.text, newBlk.text, oldSpan, newSpan)

      // Match against specific medicine linked to this block (prevents altering other meds with identical frequency/duration)
      const medIdx = findMatchingMedicineIndex(prevBlocks, i, prevRx.medicines)
      if (medIdx !== -1) {
        nextRx.medicines[medIdx] = syncLineTextToMedicine(
          nextRx.medicines[medIdx],
          oldBlk.text,
          newBlk.text,
          oldSpan,
          newSpan,
        )
      }
    }
    return nextRx
  }

  // Case B: Line deleted from document_blocks
  if (nextBlocks.length === prevBlocks.length - 1) {
    let removedIdx = prevBlocks.length - 1
    for (let i = 0; i < nextBlocks.length; i += 1) {
      if (prevBlocks[i] !== nextBlocks[i]) {
        removedIdx = i
        break
      }
    }
    const removedText = prevBlocks[removedIdx]?.text.trim() ?? ''
    if (removedText) {
      const lower = removedText.toLowerCase()
      nextRx.raw_header = nextRx.raw_header.filter((h) => h.trim().toLowerCase() !== lower)
      nextRx.clinical_findings = nextRx.clinical_findings.filter((c) => c.trim().toLowerCase() !== lower)
      nextRx.medicines = nextRx.medicines.filter((m) => {
        const medName = (m.name ?? '').trim().toLowerCase()
        if (!medName || !lower.includes(medName)) return true
        // Keep medicine if another remaining block still references its name
        return nextBlocks.some((b) => b.text.toLowerCase().includes(medName))
      })
    }
  }

  return nextRx
}

function replaceInBlocks(
  blocks: DocumentBlock[],
  oldVal: string | null | undefined,
  newVal: string | null | undefined,
  scopeIndices?: number[],
): DocumentBlock[] {
  const prev = (oldVal ?? '').trim()
  const next = (newVal ?? '').trim()
  if (!prev || prev === next) return blocks
  return blocks.map((blk, idx) => {
    if (scopeIndices && !scopeIndices.includes(idx)) return blk
    if (!blk.text.toLowerCase().includes(prev.toLowerCase())) return blk
    return {
      ...blk,
      text: replaceCaseInsensitive(blk.text, prev, next) ?? '',
    }
  })
}

function findBlockIndicesForMedicine(blocks: DocumentBlock[], med: Medicine): number[] {
  const name = (med.name ?? '').trim().toLowerCase()
  if (!name) return []
  const indices: number[] = []
  for (let i = 0; i < blocks.length; i += 1) {
    if (blocks[i].text.toLowerCase().includes(name)) {
      indices.push(i)
      // Include up to 2 immediately following lines (e.g. indented dose/frequency/duration line)
      for (let j = i + 1; j < blocks.length && j <= i + 2; j += 1) {
        if (!blocks[j].text.trim()) break
        indices.push(j)
      }
    }
  }
  return indices
}

export function syncStructuredEditToBlocks(prevRx: Prescription, nextRx: Prescription): Prescription {
  if (nextRx.document_blocks.length === 0) return nextRx
  let blocks = nextRx.document_blocks.map((b) => ({ ...b }))

  // Sync scalar fields
  blocks = replaceInBlocks(blocks, prevRx.date, nextRx.date)
  blocks = replaceInBlocks(blocks, prevRx.diagnosis, nextRx.diagnosis)
  blocks = replaceInBlocks(blocks, prevRx.advice, nextRx.advice)
  blocks = replaceInBlocks(blocks, prevRx.follow_up, nextRx.follow_up)

  for (const key of ['name', 'age', 'sex', 'weight', 'id_label', 'id_no'] as const) {
    blocks = replaceInBlocks(blocks, prevRx.patient[key], nextRx.patient[key])
  }
  for (const key of ['name', 'qualification', 'registration_no', 'clinic', 'address', 'phone'] as const) {
    blocks = replaceInBlocks(blocks, prevRx.doctor[key], nextRx.doctor[key])
  }

  // Sync raw_header & clinical_findings line-by-line edits
  if (prevRx.raw_header.length === nextRx.raw_header.length) {
    for (let i = 0; i < nextRx.raw_header.length; i += 1) {
      blocks = replaceInBlocks(blocks, prevRx.raw_header[i], nextRx.raw_header[i])
    }
  }
  if (prevRx.clinical_findings.length === nextRx.clinical_findings.length) {
    for (let i = 0; i < nextRx.clinical_findings.length; i += 1) {
      blocks = replaceInBlocks(blocks, prevRx.clinical_findings[i], nextRx.clinical_findings[i])
    }
  }

  // Sync edited doctor fields into raw_header as well so Classic/Modern reflect Doctor edits
  let syncedHeader = [...nextRx.raw_header]
  for (const key of ['name', 'qualification', 'registration_no', 'clinic', 'address', 'phone'] as const) {
    const oldD = (prevRx.doctor[key] ?? '').trim()
    const newD = (nextRx.doctor[key] ?? '').trim()
    if (oldD && oldD !== newD) {
      syncedHeader = syncedHeader
        .map((line) => (line.toLowerCase().includes(oldD.toLowerCase()) ? replaceCaseInsensitive(line, oldD, newD) ?? '' : line))
        .filter((line) => line.trim() !== '')
    }
  }

  // Sync medicines -> document_blocks
  if (prevRx.medicines.length === nextRx.medicines.length) {
    for (let m = 0; m < nextRx.medicines.length; m += 1) {
      const oldM = prevRx.medicines[m]
      const newM = nextRx.medicines[m]
      const scope = findBlockIndicesForMedicine(blocks, oldM)

      if ((oldM.name ?? '') !== (newM.name ?? '')) {
        if (isNonEmpty(oldM.name)) {
          blocks = replaceInBlocks(blocks, oldM.name, newM.name, scope.length ? scope : undefined)
        } else if (isNonEmpty(newM.name)) {
          // Newly populated medicine name after "+ Add Medicine"
          blocks.push({ text: newM.name.trim(), align: 'left', size: 'md', bold: false, indent: 1, group: null })
        }
      }

      const medScope = findBlockIndicesForMedicine(blocks, newM)
      const activeScope = medScope.length ? medScope : scope.length ? scope : undefined

      for (const field of ['strength', 'form', 'dose', 'frequency', 'duration', 'route'] as const) {
        if ((oldM[field] ?? '') !== (newM[field] ?? '') && isNonEmpty(oldM[field])) {
          blocks = replaceInBlocks(blocks, oldM[field], newM[field], activeScope)
        }
      }

      if ((oldM.instructions ?? '') !== (newM.instructions ?? '') && activeScope) {
        const oldInst = (oldM.instructions ?? '').trim()
        const newInst = (newM.instructions ?? '').trim()
        let updatedGroup = false
        blocks = blocks.map((blk, idx) => {
          if (!activeScope.includes(idx)) return blk
          if (oldInst && blk.group && blk.group.trim().toLowerCase() === oldInst.toLowerCase()) {
            updatedGroup = true
            return { ...blk, group: newInst || null }
          }
          return blk
        })
        if (!updatedGroup && oldInst) {
          blocks = replaceInBlocks(blocks, oldInst, newInst, activeScope)
        }
      }
    }
  } else if (nextRx.medicines.length < prevRx.medicines.length) {
    // Medicine removed -> remove matching blocks that no remaining medicine references
    const removed = prevRx.medicines.filter((pm) => !nextRx.medicines.includes(pm))
    for (const rem of removed) {
      const scope = findBlockIndicesForMedicine(blocks, rem)
      if (scope.length) {
        const remSet = new Set(scope)
        blocks = blocks.filter((_, idx) => !remSet.has(idx))
      }
    }
  }

  return {
    ...nextRx,
    raw_header: syncedHeader,
    document_blocks: blocks,
  }
}
