# UI Specification — Rx Digitizer

## 1. Visual Direction

- **Tone:** Clean, calm, clinical yet modern.
- **Palette:** Primary teal `#0F766E`, slate neutrals (`slate-50` through `slate-950`), amber `#F59E0B` for uncertain fields and safety warnings, white cards (`12 px` rounded corners, soft shadows).
- **Typography:** `Inter` webfont with system sans-serif fallback.
- **Themes:** Light and dark mode initialized from `prefers-color-scheme` and toggleable via the header button (persisted in `localStorage`).
- **Responsiveness & Accessibility:** Responsive from `360 px` upward, keyboard navigable (`Ctrl+S` / `Cmd+S` forces save), WCAG AA contrast, ARIA labels on icon controls and dialogs.

## 2. Shell & Persistent Banners

1. **AI Draft Disclaimer Banner:** Slim, always-visible amber banner at the top of every view reminding users to verify all fields against the original prescription before clinical or pharmacy use.
2. **Hosted Backend Privacy Notice:** Conditionally displayed when `BACKEND` sends images off-machine (`gemini` or non-local `openai_compat`).
3. **Header:** App logo/title (`℞ Rx Digitizer`), `+ New Upload` button (when viewing a job), `History` drawer button with count badge, and dark mode toggle.

## 3. Views & States

### Upload State
- Large drag-and-drop zone with active drag-over highlight.
- **Choose file** button (`JPEG`, `PNG`, `WEBP`, `PDF` up to `MAX_UPLOAD_MB`).
- **Take photo** button using `capture="environment"` for mobile cameras.
- **Recent Prescriptions** strip below with skeleton loaders while loading, empty state card when no history exists, and clickable cards with status badges.

### Processing State
- **Left column:** Local object-URL preview (or fetched original) with a continuous CSS scanning line animation.
- **Right column:** Live 4-step stepper (`Uploaded & Queued` → `Cleaning Image` → `Reading Prescription` → `Ready for Review`) driven by `1.5 s` polling of `GET /api/jobs/{id}`, elapsed timer (`MM:SS`), and **Cancel** button.
- **Failure state:** Displays non-PHI error message with **Retry Extraction** (`POST /api/jobs/{id}/retry`) and **Upload Another** buttons.

### Result State (Split View)
- On mobile (`< 1024 px`), a top segmented toggle switches between **Original** and **Digital Prescription**.
- **Left Pane (Original Viewer):**
  - Wheel zoom (`0.5×`–`4×`), zoom `+`/`−` buttons, pointer-drag pan, `90°` rotation, **Fit** to width toggle, and **Reset** button using CSS transforms.
  - Multi-page selector (`1/N`) when `page_count > 1` (e.g., multi-page PDFs).
- **Right Pane (Edit & Preview):**
  - **Tabs:** **Edit** and **Preview**.
  - **Toolbar:** Autosave indicator (`Saving…` / `Saved` / `Save failed`), template selector (`Classic` / `Modern`), and **Download** dropdown (`PDF`, `DOCX`, `JPEG`).
  - **Edit Form:** Legibility selector, flagged `unreadable_notes` banner, Patient fields, Doctor & Clinic fields, Date & Diagnosis, dynamic **Medications** list (add, remove, move up/down, `Flag uncertain` toggle with amber card highlight and tooltip), Investigations, Advice, and Follow-up. Edits debounce `600 ms` before `PATCH /api/jobs/{id}`.
  - **Preview Tab:** Embedded `<iframe>` loading `/api/jobs/{id}/preview?template=...` so preview matches exported output and highlights uncertain rows in yellow.

### History Drawer & Delete Confirmation
- Slide-over drawer showing thumbnail, sanitized filename, timestamp, and status badge.
- Clicking an item reopens the job; clicking the trash icon opens an in-page confirmation dialog before `DELETE /api/jobs/{id}`.
- Toast notifications report transient errors and delete confirmations cleanly.
