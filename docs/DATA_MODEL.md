# Data Model & Schema — Rx Digitizer

## 1. SQLite Table: `jobs`

Defined in `app/db.py` via SQLModel.

| Column | Type | Nullable | Description |
| --- | --- | --- | --- |
| `id` | `str` (UUID4) | No | Primary key generated server-side |
| `status` | `str` | No | `queued`, `preprocessing`, `extracting`, `ready`, or `failed` |
| `original_key` | `str` | No | Storage object key for sanitized original upload |
| `processed_key` | `str` | Yes | Storage object key for primary preprocessed page JPEG |
| `page_count` | `int` | No | Number of processed pages (1 for images, 1–3 for PDFs) |
| `original_name` | `str` | No | Sanitized display filename (never used for filesystem paths) |
| `mime` | `str` | No | Validated MIME type from magic bytes |
| `extracted_json` | `JSON` | Yes | Immutable raw validated model output (audit baseline) |
| `edited_json` | `JSON` | Yes | Mutable user-edited copy; initialized from `extracted_json` |
| `template` | `str` | No | Selected template (`plain`, `classic`, or `modern`; default `plain`) |
| `error` | `str` | Yes | Short, non-PHI failure message |
| `backend` | `str` | Yes | Extractor backend used (`ollama`, `openai_compat`, `gemini`, `fake`) |
| `model` | `str` | Yes | Model identifier used for extraction |
| `duration_ms` | `int` | Yes | End-to-end pipeline duration in milliseconds |
| `created_at` | `datetime` | No | UTC timestamp when job was created |
| `updated_at` | `datetime` | No | UTC timestamp of last status or edit update |

Keeping `extracted_json` and `edited_json` separate preserves an audit trail of the original AI draft vs. human corrections.

## 2. `Prescription` Schema (Pydantic v2)

Defined in `app/schemas.py`. Every scalar field is nullable (`str | None = None`) so partial or sparse prescriptions validate and render cleanly without blanks.

### `Prescription`
| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `date` | `str \| None` | `None` | Prescription date as written |
| `raw_header` | `list[str]` | `[]` | Verbatim clinic/hospital/university header lines |
| `patient` | `Patient` | `Patient()` | Patient demographic fields |
| `doctor` | `Doctor` | `Doctor()` | Prescriber and clinic details |
| `clinical_findings` | `list[str]` | `[]` | Verbatim clinical lines (`C/o`, `O/E`, `BP`, `PR`, etc.) |
| `diagnosis` | `str \| None` | `None` | Clinical diagnosis or impression |
| `medicines` | `list[Medicine]` | `[]` | Prescribed medication line items |
| `investigations` | `list[str]` | `[]` | Ordered lab tests or imaging |
| `advice` | `str \| None` | `None` | General instructions or lifestyle advice |
| `follow_up` | `str \| None` | `None` | Follow-up schedule or instructions |
| `raw_transcription` | `str \| None` | `None` | Verbatim line-by-line body text preserving exact wording and order |
| `document_blocks` | `list[DocumentBlock]` | `[]` | Ordered visual lines preserving `align`, `size`, `bold`, `indent`, and `group` |
| `legibility` | `'high' \| 'medium' \| 'low'` | `'medium'` | Overall page legibility assessment |
| `unreadable_notes` | `list[str]` | `[]` | Notes describing unreadable or ambiguous segments |

### `Patient`
| Field | Type | Description |
| --- | --- | --- |
| `name` | `str \| None` | Patient full name |
| `age` | `str \| None` | Patient age as written (e.g. `19`, `34 yrs`) |
| `sex` | `str \| None` | Patient sex (e.g. `M`, `F`) |
| `weight` | `str \| None` | Patient weight (e.g. `68 kg`) |
| `id_label` | `str \| None` | Printed ID field label (e.g. `UHID/IP No.`) |
| `id_no` | `str \| None` | Patient UHID / IP No. / MRN identifier |

### `DocumentBlock`
| Field | Type | Description |
| --- | --- | --- |
| `text` | `str` | Verbatim line text (`""` for visual spacer) |
| `align` | `'left' \| 'center' \| 'right'` | Horizontal text alignment |
| `size` | `'xs' \| 'sm' \| 'md' \| 'lg'` | Relative visual text size |
| `bold` | `bool` | Bold emphasis flag |
| `indent` | `int` | Indentation level (`0`–`6`) |
| `group` | `str \| None` | Margin curly-bracket `{` label shared by consecutive lines (e.g. `after meals`) |

### `Doctor`
| Field | Type | Description |
| --- | --- | --- |
| `name` | `str \| None` | Prescribing doctor's name |
| `qualification` | `str \| None` | Degrees/qualifications (e.g. `MBBS, MD`) |
| `registration_no` | `str \| None` | Medical council registration number |
| `clinic` | `str \| None` | Clinic or hospital name |
| `address` | `str \| None` | Clinic address |
| `phone` | `str \| None` | Clinic or doctor contact number |

### `Medicine`
| Field | Type | Description |
| --- | --- | --- |
| `name` | `str \| None` | Drug name (transcribed verbatim, never guessed) |
| `strength` | `str \| None` | Strength (e.g. `500 mg`) |
| `form` | `str \| None` | Dosage form (`Tablet`, `Syrup`, `Injection`) |
| `dose` | `str \| None` | Single-dose quantity (`1 tablet`, `5 ml`) |
| `frequency` | `str \| None` | Dosing frequency (e.g. `twice daily (BD)`) |
| `duration` | `str \| None` | Treatment duration (e.g. `5 days`) |
| `route` | `str \| None` | Route of administration (`Oral`, `Topical`) |
| `instructions` | `str \| None` | Timing/special instructions (`After food`, `SOS`) |
| `uncertain` | `bool` | `true` if any portion could not be read confidently |
