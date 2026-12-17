# Rx Digitizer — Frontend Functional Specification (Context for v0)

> **Purpose of this document:** Complete functional specification of all screens, buttons, inputs, state transitions, validations, and backend API contracts for **Rx Digitizer**. Visual styling, layout aesthetics, and theme design are intentionally left open so v0 can design the UI freely.

---

## 1. Backend Connection & Integration Overview

- **Backend Base URL:** Same-origin `/api/*` and `/healthz` (recommended: configure a Next.js rewrite from `/api/:path*` and `/healthz` to the FastAPI backend `http://127.0.0.1:8000` so CORS stays same-origin).
- **Authentication:** Single-user MVP with **no login/auth**.
- **Initial Runtime Flags (from `GET /healthz`):**
  - `backend`: `"ollama" | "openai_compat" | "gemini"`
  - `model`: active model string
  - `extractor_reachable`: `boolean`
  - `storage_backend`: `"local" | "s3"`
  - `hosted_backend`: `boolean` (when `true`, show a persistent privacy notice that uploaded images leave the local machine)

---

## 2. Global Shell, Banners & Persistent Controls

### Top Banners (Always Visible)
1. **Medical Safety Disclaimer Banner:** Always visible across all screens: *"AI-generated draft — please verify every field against the original prescription before clinical or pharmacy use."*
2. **Hosted Backend Privacy Notice (Conditional):** Shown only when `hosted_backend === true` (e.g., `backend === "gemini"` or non-local `openai_compat`), indicating which external backend is active and that images leave the machine.

### Header Bar Controls
1. **App Brand / Home Button:** Clicking resets to the **Upload** view (`view = 'upload'`), stops polling/timers, clears active job state, and refreshes history.
2. **`+ New Upload` Button:** Visible whenever `view !== 'upload'`. Returns to the **Upload** view.
3. **`History` Button:** Opens the **History Drawer** and refreshes `GET /api/jobs`. Displays a numeric badge when `history.length > 0`.
4. **Theme Toggle Button (Light / Dark Mode):** Optional light/dark mode switch persisted in `localStorage` (`rx_theme`).

### Global Keyboard Shortcuts
- **`Ctrl + S` / `Cmd + S`:** Prevents browser Save dialog and immediately triggers `PATCH /api/jobs/{id}` when in the **Result** view.

### Global Toast Notification
- Displays transient error messages or action confirmations (e.g., `"Prescription deleted."`, upload size error, network errors) with a manual **Dismiss (`✕`)** button and auto-dismiss after ~4.5 seconds.

---

## 3. Application Views & State Machine

The workspace switches between 3 primary views:
1. **`upload`** — Initial landing screen with file upload & recent history strip.
2. **`processing`** — Active job progress stepper, elapsed timer, and error/retry state.
3. **`result`** — Side-by-side Original viewer + Edit/Preview/Download workspace.

---

## 4. View 1: Upload View (`view === 'upload'`)

### Controls & Inputs
1. **Drag-and-Drop Zone:**
   - Handles `dragover`, `dragleave`, `drop`. Dropping a file triggers upload immediately.
2. **`Choose file` Button (File Picker):**
   - `<input type="file" accept=".jpg,.jpeg,.png,.webp,.pdf,image/jpeg,image/png,image/webp,application/pdf" />`
3. **`Take photo` Button (Mobile Camera Capture):**
   - `<input type="file" accept="image/*" capture="environment" />`
4. **Supported Formats & Limit Info Text:**
   - Informs user: `JPEG`, `PNG`, `WEBP`, or `PDF` up to `MAX_UPLOAD_MB` (default `10 MB`).
5. **Client-Side Pre-Check Before Upload:**
   - If `file.size > maxUploadMb * 1024 * 1024`, block upload and show error toast without calling the API.
   - If `file.type.startsWith('image/')`, create a temporary `URL.createObjectURL(file)` for immediate display in the Processing view.
6. **Upload Action (`POST /api/jobs`):**
   - Sends `multipart/form-data` with field name `file`.
   - While uploading, show upload-in-progress state.
   - On `202 Accepted` `{ job_id }`, immediately transition to `openJob(job_id)` and refresh history.
   - On error (`400`, `413`, `415`), show server `message` in toast.

### Recent Prescriptions Strip (Below Drop Zone)
- **Loading State:** Skeleton placeholders while `GET /api/jobs` loads on initial mount.
- **Empty State:** Message indicating no prescriptions have been digitized yet.
- **Populated List (up to 6 most recent items):**
  - Each item is a clickable button displaying:
    - Thumbnail (`/api/jobs/{id}/original?page=0` when `status === 'ready'`, fallback icon otherwise)
    - `original_name`
    - Formatted `created_at` timestamp
    - `status` badge (`queued`, `preprocessing`, `extracting`, `ready`, `failed`)
  - Clicking an item opens that job (`GET /api/jobs/{id}`).
- **`View all` Button:** Visible when `history.length > 0`; opens the **History Drawer**.

---

## 5. View 2: Processing / Failed View (`view === 'processing'`)

### Left Column (Uploaded Document Display)
- Displays the local preview URL (`objectURL`) while uploading/queued, or falls back to `GET /api/jobs/{id}/original`.
- Shows an active processing/scanning indicator while `status !== 'failed'`.

### Right Column (Live Progress & Controls)
1. **Job Title & Filename:** Shows `original_name`.
2. **Elapsed Timer (`MM:SS`):** Computed every 1 s from `job.created_at` (UTC) until `ready` or `failed`.
3. **4-Step Status Stepper** (driven by polling `GET /api/jobs/{id}` every **1500 ms**):
   - Step 1: `queued` — *Uploaded & Queued*
   - Step 2: `preprocessing` — *Cleaning Image*
   - Step 3: `extracting` — *Reading Prescription*
   - Step 4: `ready` — *Ready for Review*
4. **`Cancel` Button (shown while processing):**
   - Stops polling & elapsed timer, revokes object URL, calls `DELETE /api/jobs/{id}`, clears `currentJob`, and returns to `upload` view.
5. **Failed State Alert (shown when `status === 'failed'`):**
   - Displays non-PHI `job.error` message.
   - **`Retry Extraction` Button:** Calls `POST /api/jobs/{id}/retry` (`202 Accepted`), then restarts polling and timer.
   - **`Upload Another` Button:** Resets back to `upload` view.

---

## 6. View 3: Result View (`view === 'result'`)

### Responsive Pane Switcher (Mobile / Small Screens)
- Two toggle buttons: **`Original`** and **`Digital Prescription`** to switch between the left and right panes on narrow viewports.

### Left Pane: Original Prescription Viewer
1. **Toolbar Controls:**
   - **Multi-Page Navigation** (shown only when `currentJob.page_count > 1`, e.g., multi-page PDFs):
     - **`‹` Previous Page Button** (disabled at page `0`)
     - **Page Indicator** (`{activePage + 1}/{page_count}`)
     - **`›` Next Page Button** (disabled at `page_count - 1`)
     - Switching pages resets pan/zoom/rotation and loads `/api/jobs/{id}/original?page={activePage}`.
   - **`−` Zoom Out Button:** Decrements scale by `0.25` (min `0.5`).
   - **`+` Zoom In Button:** Increments scale by `0.25` (max `4.0`).
   - **`↻` Rotate Button:** Rotates image `+90°` modulo `360°`.
   - **`Fit` Toggle Button:** Toggles fit-to-width mode and resets pan/scale to `1`.
   - **`Reset` Button:** Resets `scale = 1`, `rotate = 0`, `x = 0`, `y = 0`, `fitWidth = false`.
2. **Interactive Canvas:**
   - Displays `/api/jobs/{id}/original` (or `/api/jobs/{id}/original?page={activePage}` when `mime === 'application/pdf'` or `page_count > 1`).
   - **Mouse Wheel:** Zooms in/out (`±0.15` step, clamped `0.5`–`4.0`).
   - **Pointer Drag:** Pans the image (`translate(x, y)`).

### Right Pane: Toolbar & Tabs
1. **View Tabs:**
   - **`Edit` Tab:** Shows all editable prescription fields.
   - **`Preview` Tab:** Flushes any pending debounced save (`PATCH`) first, increments cache-buster version, and loads `/api/jobs/{id}/preview?template={template}&v={version}` inside an `<iframe>`.
2. **Autosave Status Indicator:**
   - Shows `"Saving…"`, `"Saved"`, or `"Save failed"`.
   - Any input change triggers a **600 ms debounced** `PATCH /api/jobs/{id}`.
3. **Template Selector (`<select>`):**
   - Options:
     - `plain` — **Exact (As Written)** *(default for new jobs)*
     - `classic` — **Classic template**
     - `modern` — **Modern template**
   - Changing template immediately saves via `PATCH /api/jobs/{id}` and refreshes the Preview iframe.
4. **Download Dropdown Button (`Download`):**
   - Flushes any pending save (`PATCH`) first, then triggers file download via:
     - **PDF Document (`PDF`):** `GET /api/jobs/{id}/download?format=pdf&template={template}`
     - **Word Document (`DOCX`):** `GET /api/jobs/{id}/download?format=docx&template={template}`
     - **JPEG Image (`JPG`):** `GET /api/jobs/{id}/download?format=jpg&template={template}`

---

### Right Pane -> `Edit` Tab: All Fields & Controls

#### A. Legibility & Transcription Warnings
- **Page Legibility Selector (`rx.legibility`):** `high` | `medium` | `low`.
- **Unreadable Notes Banner (`rx.unreadable_notes`):** Read-only alert list displayed whenever `rx.unreadable_notes.length > 0`.

#### B. As-Written Layout (Exact Format) Section
Controls what renders in the **`plain` (Exact / As Written)** template:
- **`+ Add Line` Button:** Appends `{ text: "", align: "left", size: "md", bold: false, indent: 0 }` to `rx.document_blocks`.
- **If `rx.document_blocks.length > 0` (Line-by-Line Editor):**
  For each block in `rx.document_blocks`:
  - **Line Text Input (`blk.text`)** (blank string renders a visual vertical spacer)
  - **Alignment Selector (`blk.align`):** `left` | `center` | `right`
  - **Font Size Selector (`blk.size`):** `xs` | `sm` | `md` | `lg`
  - **`B` Bold Toggle Button (`blk.bold`):** `true` / `false`
  - **Indent Number Input (`blk.indent`):** integer `0`–`6`
  - **`↑` Move Up Button** (disabled on index `0`)
  - **`↓` Move Down Button** (disabled on last index)
  - **`×` Delete Line Button**
- **If `rx.document_blocks.length === 0` (Fallback Raw Textarea):**
  - **Raw Transcription Textarea (`rx.raw_transcription`):** Multi-line plain text.
- **Additional Verbatim Line Lists:**
  - **Header Lines Textarea (`rx.raw_header`):** Newline-separated string array.
  - **Clinical Findings Textarea (`rx.clinical_findings`):** Newline-separated string array (`C/o`, `O/E`, `BP`, `PR`, etc.).

#### C. Patient Section (`rx.patient` + `rx.date` + `rx.diagnosis`)
- **Name** (`rx.patient.name`)
- **Age** (`rx.patient.age`)
- **Sex** (`rx.patient.sex`)
- **ID Label** (`rx.patient.id_label`, e.g., `UHID/IP No.`)
- **ID Value** (`rx.patient.id_no`, e.g., `10193`)
- **Weight** (`rx.patient.weight`)
- **Date** (`rx.date`)
- **Diagnosis / Imp** (`rx.diagnosis`)

#### D. Doctor & Clinic Section (`rx.doctor`)
- **Doctor Name** (`rx.doctor.name`)
- **Qualification** (`rx.doctor.qualification`)
- **Registration No.** (`rx.doctor.registration_no`)
- **Clinic / Hospital** (`rx.doctor.clinic`)
- **Phone** (`rx.doctor.phone`)
- **Address** (`rx.doctor.address`)

#### E. Medications Section (`rx.medicines`)
- **`+ Add Medicine` Button:** Appends an empty medicine object (`uncertain: false`).
- **Empty State:** Message when `rx.medicines.length === 0`.
- **Per-Medicine Card (for each `med` in `rx.medicines`):**
  - **Index Label** (`#1`, `#2`, ...)
  - **Uncertain Badge (`Verify`):** Shown with warning indicator/tooltip when `med.uncertain === true` (card should visually highlight uncertain items).
  - **`Flag uncertain` Checkbox (`med.uncertain`):** Toggles boolean and autosaves.
  - **`↑` Move Up Button** (disabled on first item)
  - **`↓` Move Down Button** (disabled on last item)
  - **`Remove` Button:** Deletes medicine row and autosaves.
  - **Inputs:**
    - **Medicine Name** (`med.name`)
    - **Strength** (`med.strength`)
    - **Form** (`med.form`)
    - **Dose** (`med.dose`)
    - **Frequency** (`med.frequency`)
    - **Duration** (`med.duration`)
    - **Route** (`med.route`)
    - **Instructions** (`med.instructions`)

#### F. Investigations & Advice Section
- **Investigations Input (`rx.investigations`):** Comma-separated string parsed into `string[]`.
- **Advice Textarea (`rx.advice`)**
- **Follow-up Textarea (`rx.follow_up`)**

---

## 7. History Drawer & Delete Confirmation Modal

### History Drawer (Slide-Over Modal)
- **Trigger:** Header `History` button or `View all` button on Upload view; calls `GET /api/jobs`.
- **Close Button (`✕`)** and backdrop click dismiss the drawer.
- **Empty State:** Shown when `history.length === 0`.
- **History Item Row (for each job in `history`):**
  - **Open Job Click Target:** Displays thumbnail (`/api/jobs/{id}/original?page=0` if `ready`), `original_name`, formatted `created_at`, and `status` badge. Clicking loads `GET /api/jobs/{id}` and closes the drawer.
  - **Delete Button (Trash Icon):** Sets `confirmDeleteTarget = item` to open the confirmation modal (do NOT use `window.confirm`).

### In-Page Delete Confirmation Modal
- Shows target filename (`confirmDeleteTarget.original_name`) and warns of permanent removal.
- **`Cancel` Button / Backdrop Click:** Closes modal without deleting.
- **`Delete` Button:** Calls `DELETE /api/jobs/{id}`. If the deleted job is currently open, resets to `upload` view; otherwise refreshes `history` and shows `"Prescription deleted."` toast.

---

## 8. Exact TypeScript Interfaces & Payload Cleanup Rules

### Data Models
```ts
export type JobStatus = 'queued' | 'preprocessing' | 'extracting' | 'ready' | 'failed';
export type TemplateName = 'plain' | 'classic' | 'modern';
export type ExportFormat = 'pdf' | 'docx' | 'jpg';

export interface DocumentBlock {
  text: string;
  align: 'left' | 'center' | 'right';
  size: 'xs' | 'sm' | 'md' | 'lg';
  bold: boolean;
  indent: number; // 0 to 6
  group?: string | null;
}

export interface Patient {
  name: string | null;
  age: string | null;
  sex: string | null;
  weight: string | null;
  id_label: string | null;
  id_no: string | null;
}

export interface Doctor {
  name: string | null;
  qualification: string | null;
  registration_no: string | null;
  clinic: string | null;
  address: string | null;
  phone: string | null;
}

export interface Medicine {
  name: string | null;
  strength: string | null;
  form: string | null;
  dose: string | null;
  frequency: string | null;
  duration: string | null;
  route: string | null;
  instructions: string | null;
  uncertain: boolean;
}

export interface Prescription {
  date: string | null;
  raw_header: string[];
  patient: Patient;
  doctor: Doctor;
  clinical_findings: string[];
  diagnosis: string | null;
  medicines: Medicine[];
  investigations: string[];
  advice: string | null;
  follow_up: string | null;
  raw_transcription: string | null;
  document_blocks: DocumentBlock[];
  legibility: 'high' | 'medium' | 'low';
  unreadable_notes: string[];
}

export interface JobSummary {
  id: string;
  status: JobStatus;
  original_name: string;
  template: TemplateName;
  created_at: string;
  updated_at: string;
  page_count: number;
  error: string | null;
}

export interface JobDetail {
  id: string;
  status: JobStatus;
  original_name: string;
  mime: string;
  template: TemplateName;
  edited_json: Prescription | null;
  error: string | null;
  backend: string | null;
  model: string | null;
  duration_ms: number | null;
  page_count: number;
  hosted_backend: boolean;
  created_at: string;
  updated_at: string;
}

export interface HealthResponse {
  status: 'ok' | 'degraded';
  backend: string;
  model: string;
  extractor_reachable: boolean;
  storage_backend: 'local' | 's3';
  hosted_backend: boolean;
}

export interface ApiErrorResponse {
  code: string;
  message: string;
  job_id: string | null;
}
```

### Important Normalization Rules on `PATCH /api/jobs/{id}`
- Convert empty/whitespace-only scalar strings (`""`, `"   "`) to `null` before sending `edited_json` (except `document_blocks[].text`, which stays `string` so blank spacer lines remain `""`).
- Preserve internal line breaks inside `raw_transcription` (only trim trailing whitespace).
- Strip empty lines/items from `raw_header`, `clinical_findings`, `investigations`, and `unreadable_notes`.
- Clamp `document_blocks[].indent` between `0` and `6`.

---

## 9. Complete Backend Endpoint Reference

| Method & Endpoint | Request | Response | Error Codes |
| --- | --- | --- | --- |
| `GET /healthz` | — | `200` `HealthResponse` | — |
| `POST /api/jobs` | `multipart/form-data` (`file`) | `202` `{ job_id: string }` | `400` (`empty_file`, `corrupt_image`, `corrupt_pdf`, `encrypted_pdf`, `empty_pdf`), `413` (`file_too_large`), `415` (`unsupported_media_type`) |
| `GET /api/jobs?limit=50` | Query `limit` (`1..200`) | `200` `JobSummary[]` | `422` |
| `GET /api/jobs/{id}` | — | `200` `JobDetail` | `404` (`job_not_found`) |
| `PATCH /api/jobs/{id}` | `{ edited_json?: Prescription, template?: TemplateName }` | `200` `JobDetail` | `404` (`job_not_found`), `409` (`job_not_ready`), `422` |
| `POST /api/jobs/{id}/retry` | — | `202` `{ job_id: string }` | `404` (`job_not_found`), `409` (`job_in_progress`) |
| `DELETE /api/jobs/{id}` | — | `200` `{ deleted: true, job_id: string }` | `404` (`job_not_found`) |
| `GET /api/jobs/{id}/original` | Optional query `page=0\|1\|2` | `200` binary (`image/*` or `application/pdf`) | `404` (`job_not_found`, `page_not_found`, `original_not_found`) |
| `GET /api/jobs/{id}/preview` | Optional query `template=plain\|classic\|modern` | `200` `text/html` | `404` (`job_not_found`), `409` (`job_not_ready`) |
| `GET /api/jobs/{id}/download` | Query `format=pdf\|docx\|jpg`, optional `template=plain\|classic\|modern` | `200` file download (`Content-Disposition: attachment`) | `404` (`job_not_found`), `409` (`job_not_ready`), `422` |

---

## 10. Notes for Deploying / Connecting v0 Frontend to This Backend

- **CORS / Proxy Note:** By default, FastAPI (`app/main.py`) sets `CORSMiddleware(allow_origins=[])` for same-origin security. When using a separate Next.js app from v0 (e.g., on `http://localhost:3000`), either:
  1. Add Next.js `rewrites` in `next.config.*` forwarding `/api/:path*` and `/healthz` to `http://127.0.0.1:8000` *(recommended — keeps all requests same-origin, including iframe `/api/jobs/{id}/preview`)*, **or**
  2. Add your frontend origin to `allow_origins` in `app/main.py` (and adjust `X-Frame-Options` / `CSP` `frame-ancestors` if embedding the preview iframe cross-origin).
- **Timestamp Parsing:** SQLite timestamps may arrive with or without a trailing `Z` or timezone offset; treat timestamps without a timezone suffix as UTC (`Z`) before computing elapsed timers or local formatting.
- **Privacy Rule:** Never send patient names, medicine names, or prescription content to client-side analytics or `console.log` in production.
