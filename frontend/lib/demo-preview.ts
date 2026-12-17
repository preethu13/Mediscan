import type { Prescription, TemplateName } from './types'

const esc = (v: string | null | undefined) =>
  (v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] as string)

const SIZE = { xs: '11px', sm: '13px', md: '15px', lg: '20px' }

function plain(rx: Prescription) {
  if (rx.document_blocks.length === 0) {
    return `<pre style="font:15px/1.6 ui-monospace,monospace;white-space:pre-wrap">${esc(rx.raw_transcription)}</pre>`
  }
  const renderLine = (b: Prescription['document_blocks'][number]) =>
    b.text.trim() === ''
      ? '<div style="height:10px"></div>'
      : `<div style="text-align:${b.align};font-size:${SIZE[b.size]};font-weight:${b.bold ? 700 : 400};padding-left:${b.indent * 18}px;line-height:1.45">${esc(b.text)}</div>`

  const out: string[] = []
  let i = 0
  while (i < rx.document_blocks.length) {
    const grp = (rx.document_blocks[i].group ?? '').trim()
    if (grp) {
      const grouped = [rx.document_blocks[i]]
      i += 1
      while (i < rx.document_blocks.length && (rx.document_blocks[i].group ?? '').trim() === grp) {
        grouped.push(rx.document_blocks[i])
        i += 1
      }
      const pt = Math.min(64, Math.max(24, grouped.length * 14))
      out.push(
        `<table style="width:100%;border-collapse:collapse;margin:4px 0 8px"><tr>` +
          `<td style="width:96px;vertical-align:middle;text-align:right;padding-right:8px;font-weight:600;font-size:13px;color:#374151">${esc(grp)}</td>` +
          `<td style="width:22px;vertical-align:middle;text-align:center;font-family:Georgia,serif;font-size:${pt}pt;line-height:0.9;color:#374151">{</td>` +
          `<td style="border-left:1px solid #cbd5e1;padding-left:10px;vertical-align:middle">${grouped.map(renderLine).join('')}</td>` +
          `</tr></table>`,
      )
    } else {
      out.push(renderLine(rx.document_blocks[i]))
      i += 1
    }
  }
  return out.join('')
}

function meds(rx: Prescription, modern: boolean) {
  if (rx.medicines.length === 0) return '<p style="color:#667">No medicines listed.</p>'
  const rows = rx.medicines
    .map(
      (m, i) => `<tr style="border-bottom:1px solid #e3eaef">
      <td style="padding:8px 6px;color:#889">${i + 1}</td>
      <td style="padding:8px 6px"><strong>${esc(m.form)} ${esc(m.name)}</strong> ${esc(m.strength)}<div style="color:#667;font-size:12px">${esc(m.instructions)}</div></td>
      <td style="padding:8px 6px">${esc(m.dose)}</td>
      <td style="padding:8px 6px">${esc(m.frequency)}</td>
      <td style="padding:8px 6px">${esc(m.duration)}</td></tr>`,
    )
    .join('')
  const head = modern ? 'background:#0b7a75;color:#fff' : 'border-bottom:2px solid #222'
  return `<table style="width:100%;border-collapse:collapse;font-size:14px"><thead><tr style="${head};text-align:left">
    <th style="padding:8px 6px">#</th><th style="padding:8px 6px">Medicine</th><th style="padding:8px 6px">Dose</th><th style="padding:8px 6px">Frequency</th><th style="padding:8px 6px">Duration</th></tr></thead><tbody>${rows}</tbody></table>`
}

function structured(rx: Prescription, modern: boolean) {
  const d = rx.doctor
  const p = rx.patient
  const accent = modern ? '#0b7a75' : '#222'
  const font = modern ? 'system-ui,sans-serif' : 'Georgia,serif'
  return `<div style="font-family:${font};color:#1a2530">
    <header style="border-bottom:3px solid ${accent};padding-bottom:12px;margin-bottom:16px;${modern ? '' : 'text-align:center'}">
      <div style="font-size:22px;font-weight:700;color:${accent}">${esc(d.clinic)}</div>
      <div style="font-size:15px;font-weight:600">${esc(d.name)} <span style="font-weight:400">${esc(d.qualification)}</span></div>
      <div style="font-size:12px;color:#556">Reg. ${esc(d.registration_no)} · ${esc(d.phone)} · ${esc(d.address)}</div>
    </header>
    <section style="display:flex;flex-wrap:wrap;gap:6px 20px;font-size:14px;margin-bottom:14px">
      <span><b>Patient:</b> ${esc(p.name)}</span><span><b>Age/Sex:</b> ${esc(p.age)} / ${esc(p.sex)}</span>
      <span><b>${esc(p.id_label) || 'ID'}:</b> ${esc(p.id_no)}</span><span><b>Weight:</b> ${esc(p.weight)}</span><span><b>Date:</b> ${esc(rx.date)}</span>
    </section>
    ${rx.clinical_findings.length ? `<p style="font-size:14px"><b>Findings:</b> ${rx.clinical_findings.map(esc).join(' · ')}</p>` : ''}
    <p style="font-size:14px"><b>Diagnosis:</b> ${esc(rx.diagnosis)}</p>
    <div style="font-size:28px;font-weight:700;color:${accent};margin:10px 0 4px">&#8478;</div>
    ${meds(rx, modern)}
    ${rx.investigations.length ? `<p style="font-size:14px;margin-top:14px"><b>Investigations:</b> ${rx.investigations.map(esc).join(', ')}</p>` : ''}
    ${rx.advice ? `<p style="font-size:14px"><b>Advice:</b> ${esc(rx.advice)}</p>` : ''}
    ${rx.follow_up ? `<p style="font-size:14px"><b>Follow-up:</b> ${esc(rx.follow_up)}</p>` : ''}
  </div>`
}

export function buildPreviewHtml(rx: Prescription, template: TemplateName) {
  const body = template === 'plain' ? plain(rx) : structured(rx, template === 'modern')
  return `<!doctype html><html><body style="margin:0;background:#eef2f5;padding:24px">
  <div style="max-width:720px;margin:0 auto;background:#fff;padding:36px 40px;box-shadow:0 4px 24px rgba(0,0,0,.08);border-radius:4px;font-family:system-ui,sans-serif">${body}
  <p style="margin-top:32px;font-size:11px;color:#889;border-top:1px dashed #cdd;padding-top:8px">Demo preview · AI-generated draft — verify against the original.</p></div></body></html>`
}
