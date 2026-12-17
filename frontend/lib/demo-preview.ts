import { DEFAULT_CUSTOM_TEMPLATE, type CustomTemplateConfig, type Prescription, type TemplateName } from './types'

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

function customPreview(rx: Prescription, cfg: CustomTemplateConfig): string {
  const accent = /^#[0-9a-fA-F]{6}$/.test(cfg.accent_color) ? cfg.accent_color : '#0B7A75'
  const font = cfg.font_family === 'serif' ? 'Georgia,serif' : 'system-ui,sans-serif'
  const fb = cfg.use_rx_header_fallback
  const d = rx.doctor
  const p = rx.patient
  const clinic = cfg.clinic_title || (fb ? d.clinic || rx.raw_header[0] || '' : '')
  const subtitle = cfg.subtitle || (fb && !cfg.clinic_title && !d.clinic && rx.raw_header.length > 1 ? rx.raw_header.slice(1).join(' | ') : '')
  const docLine = cfg.doctor_line || (fb && d.name ? [d.name, d.qualification].filter(Boolean).join(', ') : '')
  const contact = cfg.contact_line || (fb ? [d.address, d.phone, d.registration_no ? `Reg: ${d.registration_no}` : ''].filter(Boolean).join(' · ') : '')

  const parts: string[] = []
  for (const sec of cfg.sections) {
    if (!sec.visible) continue
    if (sec.id === 'header') {
      const banner = cfg.banner_data_url
        ? `<div style="margin-bottom:10px;text-align:center"><img src="${cfg.banner_data_url}" style="max-width:100%;max-height:130px;object-fit:contain" /></div>`
        : ''
      const logo = cfg.logo_data_url
        ? `<img src="${cfg.logo_data_url}" style="width:${cfg.logo_size_px}px;max-height:${cfg.logo_size_px}px;object-fit:contain" />`
        : ''
      const centered = cfg.header_align === 'center' || cfg.logo_position === 'center'
      const headerBody = centered
        ? `<div style="text-align:center">${logo ? `<div style="margin-bottom:6px">${logo}</div>` : ''}` +
          `<div style="font-size:21px;font-weight:700;color:${accent}">${esc(clinic)}</div>` +
          (subtitle ? `<div style="font-size:12px;color:#475569">${esc(subtitle)}</div>` : '') +
          (docLine ? `<div style="font-size:14px;font-weight:600;margin-top:4px">${esc(docLine)}</div>` : '') +
          (contact ? `<div style="font-size:12px;color:#475569">${esc(contact)}</div>` : '') +
          (rx.date ? `<div style="font-size:12px;font-weight:600;margin-top:2px">Date: ${esc(rx.date)}</div>` : '') +
          `</div>`
        : `<div style="display:flex;align-items:center;justify-content:space-between;gap:12px">` +
          `${logo && cfg.logo_position === 'left' ? `<div>${logo}</div>` : ''}` +
          `<div style="flex:1">` +
          `<div style="font-size:21px;font-weight:700;color:${accent}">${esc(clinic)}</div>` +
          (subtitle ? `<div style="font-size:12px;color:#475569">${esc(subtitle)}</div>` : '') +
          (cfg.header_align !== 'split'
            ? (docLine ? `<div style="font-size:14px;font-weight:600;margin-top:4px">${esc(docLine)}</div>` : '') +
              (contact ? `<div style="font-size:12px;color:#475569">${esc(contact)}</div>` : '') +
              (rx.date ? `<div style="font-size:12px;font-weight:600;margin-top:2px">Date: ${esc(rx.date)}</div>` : '')
            : '') +
          `</div>` +
          (cfg.header_align === 'split'
            ? `<div style="text-align:right">` +
              (docLine ? `<div style="font-size:14px;font-weight:600">${esc(docLine)}</div>` : '') +
              (contact ? `<div style="font-size:12px;color:#475569">${esc(contact)}</div>` : '') +
              (rx.date ? `<div style="font-size:12px;font-weight:600;margin-top:2px">Date: ${esc(rx.date)}</div>` : '') +
              `</div>`
            : '') +
          `${logo && cfg.logo_position === 'right' ? `<div>${logo}</div>` : ''}` +
          `</div>`
      parts.push(`${banner}<header style="border-bottom:2px solid ${accent};padding-bottom:10px;margin-bottom:14px">${headerBody}</header>`)
    } else if (sec.id === 'patient') {
      parts.push(
        `<div style="margin-bottom:12px">` +
          (sec.label ? `<div style="font-size:11px;font-weight:700;text-transform:uppercase;color:${accent};margin-bottom:4px">${esc(sec.label)}</div>` : '') +
          `<div style="background:#f8fafc;border-left:3px solid ${accent};padding:8px 10px;font-size:13px;display:flex;flex-wrap:wrap;gap:6px 16px">` +
          `<span><b>Patient:</b> ${esc(p.name)}</span><span><b>Age/Sex:</b> ${esc(p.age)} / ${esc(p.sex)}</span>` +
          `<span><b>${esc(p.id_label) || 'ID'}:</b> ${esc(p.id_no)}</span><span><b>Date:</b> ${esc(rx.date)}</span>` +
          `</div></div>`,
      )
    } else if (sec.id === 'clinical_findings' && rx.clinical_findings.length) {
      parts.push(`<div style="margin-bottom:10px"><div style="font-size:11px;font-weight:700;text-transform:uppercase;color:${accent}">${esc(sec.label)}</div><div style="font-size:14px">${rx.clinical_findings.map(esc).join(' · ')}</div></div>`)
    } else if (sec.id === 'diagnosis' && rx.diagnosis) {
      parts.push(`<div style="margin-bottom:10px"><div style="font-size:11px;font-weight:700;text-transform:uppercase;color:${accent}">${esc(sec.label)}</div><div style="font-size:14px">${esc(rx.diagnosis)}</div></div>`)
    } else if (sec.id === 'medicines') {
      const heading = `<div style="font-size:11px;font-weight:700;text-transform:uppercase;color:${accent};margin-bottom:6px">${esc(sec.label)}</div>`
      if (cfg.medicines_style === 'list') {
        const list = rx.medicines
          .map((m, i) => `<div style="padding:5px 0;border-bottom:1px dashed #cbd5e1"><b>${i + 1}. ${esc(m.form)} ${esc(m.name)}</b> ${esc(m.strength)}<div style="font-size:12px;color:#475569">${[m.dose, m.frequency, m.duration, m.instructions].filter(Boolean).map(esc).join(' · ')}</div></div>`)
          .join('')
        parts.push(`<div style="margin-bottom:12px">${heading}${list || '<p style="color:#667">No medicines listed.</p>'}</div>`)
      } else {
        const rows = rx.medicines
          .map((m, i) => `<tr style="border-bottom:1px solid #e3eaef"><td style="padding:6px">${i + 1}</td><td style="padding:6px"><b>${esc(m.form)} ${esc(m.name)}</b> ${esc(m.strength)}</td><td style="padding:6px">${esc(m.dose)}</td><td style="padding:6px">${esc(m.frequency)}</td><td style="padding:6px">${esc(m.duration)}</td><td style="padding:6px">${esc(m.instructions)}</td></tr>`)
          .join('')
        const tbl = `<table style="width:100%;border-collapse:collapse;font-size:13px"><thead><tr style="background:${accent};color:#fff;text-align:left"><th style="padding:6px">#</th><th style="padding:6px">Medicine</th><th style="padding:6px">Dose</th><th style="padding:6px">Frequency</th><th style="padding:6px">Duration</th><th style="padding:6px">Instructions</th></tr></thead><tbody>${rows}</tbody></table>`
        parts.push(`<div style="margin-bottom:12px">${heading}${rx.medicines.length ? tbl : '<p style="color:#667">No medicines listed.</p>'}</div>`)
      }
    } else if (sec.id === 'investigations' && rx.investigations.length) {
      parts.push(`<div style="margin-bottom:10px"><div style="font-size:11px;font-weight:700;text-transform:uppercase;color:${accent}">${esc(sec.label)}</div><div style="font-size:14px">${rx.investigations.map(esc).join(', ')}</div></div>`)
    } else if (sec.id === 'advice' && rx.advice) {
      parts.push(`<div style="margin-bottom:10px"><div style="font-size:11px;font-weight:700;text-transform:uppercase;color:${accent}">${esc(sec.label)}</div><div style="font-size:14px">${esc(rx.advice)}</div></div>`)
    } else if (sec.id === 'follow_up' && rx.follow_up) {
      parts.push(`<div style="margin-bottom:10px"><div style="font-size:11px;font-weight:700;text-transform:uppercase;color:${accent}">${esc(sec.label)}</div><div style="font-size:14px">${esc(rx.follow_up)}</div></div>`)
    } else if (sec.id === 'signature') {
      const sig = cfg.signature_text || (fb ? d.name : '') || 'Authorized Signature'
      parts.push(`<div style="text-align:right;margin-top:20px"><div style="display:inline-block;border-top:1px solid #64748b;padding-top:4px;min-width:160px;text-align:center;font-size:13px">${esc(sig)}${sec.label ? `<div style="font-size:11px;color:#64748b">${esc(sec.label)}</div>` : ''}</div></div>`)
    }
  }
  if (cfg.footer_note) {
    parts.push(`<div style="margin-top:12px;text-align:center;font-size:12px;color:#475569;border-top:1px dashed #cbd5e1;padding-top:6px">${esc(cfg.footer_note)}</div>`)
  }
  return `<div style="font-family:${font};color:#0f172a">${parts.join('')}</div>`
}

export function buildPreviewHtml(rx: Prescription, template: TemplateName, customConfig?: CustomTemplateConfig) {
  const body =
    template === 'plain'
      ? plain(rx)
      : template === 'custom'
        ? customPreview(rx, customConfig ?? DEFAULT_CUSTOM_TEMPLATE)
        : structured(rx, template === 'modern')
  return `<!doctype html><html><body style="margin:0;background:#eef2f5;padding:24px">
  <div style="max-width:720px;margin:0 auto;background:#fff;padding:36px 40px;box-shadow:0 4px 24px rgba(0,0,0,.08);border-radius:4px;font-family:system-ui,sans-serif">${body}
  <p style="margin-top:32px;font-size:11px;color:#889;border-top:1px dashed #cdd;padding-top:8px">Demo preview · AI-generated draft — verify against the original.</p></div></body></html>`
}
