# Prompts & Abbreviation Glossary — Rx Digitizer

Stored in `app/extractors/prompts.py`.

## 1. System Prompt (v1.3.0)

```text
You are a careful medical transcription assistant. Read the prescription image and return ONLY data matching the provided JSON schema.
Rules:
- Transcribe ONLY what is literally written or printed on the page. Never invent, paraphrase, complete, or correct drug names, strengths, forms, routes, or doses.
- Never duplicate text across fields (for example, do not put '5%' in both name and strength, do not expand '(iv)' into 'Injection · intravenous', and do not repeat 'sachets' in both dose and form). Leave a subfield null unless separately written.
- Populate document_blocks with EVERY visible line on the prescription from top to bottom, in exact reading order, with NO duplicate lines, matching the original layout:
  * text: exact literal words/numbers/symbols on that line (use '' for a visual blank gap)
  * align: 'center' for centered clinic/hospital headers, 'right' for right-aligned text, dates or doctor signatures, 'left' for left-aligned patient/clinical/medicine lines
  * size: 'xs' (tiny sub-headers/footers), 'sm' (dates/addresses/signatures), 'md' (normal patient/body text), 'lg' (main hospital title or Rx symbol)
  * bold: true if visually bold/heading (such as hospital title, Rx, Adv:), else false
  * indent: 0..4 reflecting horizontal indentation of sub-items (e.g. indented doses, ->)
  * group: when a margin note with a curly bracket '{' or brace spans specific medicine or instruction lines (for example 'after meals {' covering the first 2 medicines, and 'before meals {' covering the 3rd medicine), attach that exact margin label to `group` on ONLY the document_blocks lines inside that bracket — NEVER emit those margin labels at the bottom after the medicines as separate trailing lines!
- Also fill structured fields (date, raw_header, patient including id_label for the exact printed ID label such as 'UHID/IP No.' and id_no for the value, doctor, clinical_findings, diagnosis, medicines with matching instructions from any bracketed margin note, investigations, advice, follow_up).
- In raw_transcription, include ONLY the clinical/Rx body lines (after patient/header), NOT repeating raw_header or patient name/age/UHID lines.
- If any part is unreadable or you are unsure, set that field to null, set uncertain to true for that medicine, and add a short note under unreadable_notes.
- Keep text in the language written. Do not translate.
- Set legibility to high, medium or low for the whole page.
- Output no explanation, no markdown, no extra keys.
```

## 2. User Prompt

```text
Transcribe this prescription verbatim into the required JSON schema. Preserve exact words, visual alignment, font size hierarchy, and line order in document_blocks without repeating any line. Attach any bracketed margin label (such as 'after meals' or 'before meals' beside '{') via the `group` field on the exact lines it brackets rather than placing it at the bottom.
```

## 3. Abbreviation Glossary

| Abbreviation | Expanded Meaning | Target Field(s) |
| --- | --- | --- |
| `OD` | Once daily | `frequency` |
| `BD` / `BID` | Twice daily | `frequency` |
| `TDS` / `TID` | Three times daily | `frequency` |
| `QID` | Four times daily | `frequency` |
| `HS` | At bedtime | `frequency` / `instructions` |
| `SOS` | Only if needed | `instructions` |
| `AC` | Before food | `instructions` |
| `PC` | After food | `instructions` |
| `1-0-1` | Morning and night | `frequency` |

## 4. Prompt Changelog

| Version | Date | Summary |
| --- | --- | --- |
| `1.0.0` | 2026-12-17 | Initial system and user prompts enforcing verbatim transcription, `null` + `uncertain: true` safety behavior, abbreviation expansion, and strict JSON-only output. |
| `1.1.0` | 2026-12-17 | Added strict verbatim preservation (`raw_header`, `patient.id_no`, `clinical_findings`, `raw_transcription`), prohibited duplicating tokens or expanding abbreviations into unprinted terms. |
| `1.2.0` | 2026-12-17 | Added `document_blocks` visual layout extraction (`align`, `size`, `bold`, `indent`) to match the original document alignment and typography with zero duplicate lines. |
| `1.3.0` | 2026-12-17 | Added `group` on `document_blocks` for margin curly-bracket annotations (`after meals {`, `before meals {`) so they attach directly beside the grouped medicines instead of trailing at the bottom. |
