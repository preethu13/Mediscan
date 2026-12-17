function rxApp(config) {
  return {
    hostedBackend: Boolean(config.hostedBackend),
    backendName: config.backendName || 'ollama',
    maxUploadMb: Number(config.maxUploadMb || 10),

    darkMode: false,
    view: 'upload', // 'upload' | 'processing' | 'result'
    mobilePane: 'result', // 'original' | 'result'
    rightTab: 'edit', // 'edit' | 'preview'
    dragOver: false,
    uploading: false,

    history: [],
    historyLoading: true,
    historyOpen: false,
    confirmDeleteTarget: null,

    currentJob: null,
    rx: null,
    template: 'plain',
    activePage: 0,
    previewVersion: 1,
    downloadMenuOpen: false,
    localPreviewUrl: null,

    saveState: 'idle', // 'idle' | 'saving' | 'saved' | 'error'
    saveTimer: null,
    pollTimer: null,
    elapsedTimer: null,
    elapsedSeconds: 0,

    toast: { visible: false, message: '', type: 'info', timer: null },

    viewer: {
      scale: 1,
      rotate: 0,
      x: 0,
      y: 0,
      fitWidth: false,
      panning: false,
      startX: 0,
      startY: 0,
    },

    processingSteps: [
      { key: 'queued', label: 'Uploaded & Queued', desc: 'File validated and stored safely.' },
      { key: 'preprocessing', label: 'Cleaning Image', desc: 'Deskewing and enhancing contrast for reading.' },
      { key: 'extracting', label: 'Reading Prescription', desc: 'Extracting medicines, doses, and notes.' },
      { key: 'ready', label: 'Ready for Review', desc: 'Verify uncertain fields and export.' },
    ],

    init() {
      const savedTheme = localStorage.getItem('rx_theme');
      if (savedTheme === 'dark' || (!savedTheme && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
        this.darkMode = true;
      }
      this.applyDarkMode();
      this.fetchHistory();
    },

    toggleDarkMode() {
      this.darkMode = !this.darkMode;
      localStorage.setItem('rx_theme', this.darkMode ? 'dark' : 'light');
      this.applyDarkMode();
    },

    applyDarkMode() {
      document.documentElement.classList.toggle('dark', this.darkMode);
    },

    showToast(message, type = 'info') {
      if (this.toast.timer) clearTimeout(this.toast.timer);
      this.toast.message = message;
      this.toast.type = type;
      this.toast.visible = true;
      this.toast.timer = setTimeout(() => {
        this.toast.visible = false;
      }, 4500);
    },

    get formattedElapsed() {
      const mins = String(Math.floor(this.elapsedSeconds / 60)).padStart(2, '0');
      const secs = String(this.elapsedSeconds % 60).padStart(2, '0');
      return `${mins}:${secs}`;
    },

    get saveStatusText() {
      if (this.saveState === 'saving') return 'Saving…';
      if (this.saveState === 'saved') return 'Saved';
      if (this.saveState === 'error') return 'Save failed';
      return '';
    },

    get originalViewerUrl() {
      if (!this.currentJob) return '';
      if (this.currentJob.mime === 'application/pdf' || this.currentJob.page_count > 1) {
        return `/api/jobs/${this.currentJob.id}/original?page=${this.activePage}`;
      }
      return `/api/jobs/${this.currentJob.id}/original`;
    },

    get previewUrl() {
      if (!this.currentJob || this.currentJob.status !== 'ready') return 'about:blank';
      return `/api/jobs/${this.currentJob.id}/preview?template=${encodeURIComponent(this.template)}&v=${this.previewVersion}`;
    },

    async fetchHistory() {
      this.historyLoading = true;
      try {
        const res = await fetch('/api/jobs');
        if (res.ok) {
          this.history = await res.json();
        }
      } catch (_) {
        // Silent fallback; user still sees upload zone
      } finally {
        this.historyLoading = false;
      }
    },

    openHistory() {
      this.historyOpen = true;
      this.fetchHistory();
    },

    handleDrop(event) {
      this.dragOver = false;
      const files = event.dataTransfer?.files;
      if (files && files.length > 0) {
        this.uploadFile(files[0]);
      }
    },

    handleFileInput(event) {
      const files = event.target?.files;
      if (files && files.length > 0) {
        this.uploadFile(files[0]);
      }
      event.target.value = '';
    },

    async uploadFile(file) {
      const maxBytes = this.maxUploadMb * 1024 * 1024;
      if (file.size > maxBytes) {
        this.showToast(`File exceeds the ${this.maxUploadMb} MB limit.`, 'error');
        return;
      }

      this.uploading = true;
      this.cleanupLocalPreview();
      if (file.type && file.type.startsWith('image/')) {
        this.localPreviewUrl = URL.createObjectURL(file);
      }

      try {
        const formData = new FormData();
        formData.append('file', file);
        const res = await fetch('/api/jobs', { method: 'POST', body: formData });
        const payload = await res.json();
        if (!res.ok) {
          this.showToast(payload.message || 'Upload failed.', 'error');
          this.cleanupLocalPreview();
          return;
        }
        await this.openJob(payload.job_id);
        this.fetchHistory();
      } catch (_) {
        this.showToast('Network error while uploading file.', 'error');
        this.cleanupLocalPreview();
      } finally {
        this.uploading = false;
      }
    },

    async openJob(jobId) {
      this.stopTimers();
      try {
        const res = await fetch(`/api/jobs/${jobId}`);
        const data = await res.json();
        if (!res.ok) {
          this.showToast(data.message || 'Could not open job.', 'error');
          return;
        }
        this.currentJob = data;
        this.template = data.template || 'plain';
        this.activePage = 0;
        this.resetViewer();

        if (data.status === 'ready') {
          this.rx = this.normalizePrescription(data.edited_json);
          this.saveState = 'saved';
          this.previewVersion += 1;
          this.view = 'result';
          this.rightTab = 'edit';
        } else {
          this.view = 'processing';
          this.startElapsedTimer(data.created_at);
          if (data.status !== 'failed') {
            this.startPolling(jobId);
          }
        }
      } catch (_) {
        this.showToast('Failed to load job details.', 'error');
      }
    },

    startPolling(jobId) {
      this.pollTimer = setInterval(async () => {
        try {
          const res = await fetch(`/api/jobs/${jobId}`);
          if (!res.ok) return;
          const data = await res.json();
          this.currentJob = data;
          if (data.status === 'ready') {
            this.stopTimers();
            this.cleanupLocalPreview();
            this.rx = this.normalizePrescription(data.edited_json);
            this.template = data.template || 'plain';
            this.saveState = 'saved';
            this.previewVersion += 1;
            this.view = 'result';
            this.fetchHistory();
          } else if (data.status === 'failed') {
            this.stopTimers();
            this.fetchHistory();
          }
        } catch (_) {
          // Keep polling on transient glitches
        }
      }, 1500);
    },

    parseUtcIso(iso) {
      if (!iso) return Date.now();
      const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(iso);
      return new Date(hasTz ? iso : `${iso}Z`).getTime();
    },

    startElapsedTimer(createdAtIso) {
      const createdMs = this.parseUtcIso(createdAtIso);
      const update = () => {
        this.elapsedSeconds = Math.max(0, Math.floor((Date.now() - createdMs) / 1000));
      };
      update();
      this.elapsedTimer = setInterval(update, 1000);
    },

    stopTimers() {
      if (this.pollTimer) {
        clearInterval(this.pollTimer);
        this.pollTimer = null;
      }
      if (this.elapsedTimer) {
        clearInterval(this.elapsedTimer);
        this.elapsedTimer = null;
      }
    },

    cleanupLocalPreview() {
      if (this.localPreviewUrl) {
        URL.revokeObjectURL(this.localPreviewUrl);
        this.localPreviewUrl = null;
      }
    },

    async cancelProcessing() {
      const jobId = this.currentJob?.id;
      this.stopTimers();
      this.cleanupLocalPreview();
      if (jobId) {
        try {
          await fetch(`/api/jobs/${jobId}`, { method: 'DELETE' });
        } catch (_) {}
      }
      this.currentJob = null;
      this.view = 'upload';
      this.fetchHistory();
    },

    async retryCurrentJob() {
      if (!this.currentJob) return;
      try {
        const res = await fetch(`/api/jobs/${this.currentJob.id}/retry`, { method: 'POST' });
        if (!res.ok) {
          const err = await res.json();
          this.showToast(err.message || 'Retry failed.', 'error');
          return;
        }
        await this.openJob(this.currentJob.id);
      } catch (_) {
        this.showToast('Network error while retrying job.', 'error');
      }
    },

    resetToUpload() {
      this.stopTimers();
      this.cleanupLocalPreview();
      this.currentJob = null;
      this.rx = null;
      this.saveState = 'idle';
      this.view = 'upload';
      this.fetchHistory();
    },

    normalizePrescription(raw) {
      const base = raw || {};
      return {
        date: base.date ?? '',
        raw_header: Array.isArray(base.raw_header) ? [...base.raw_header] : [],
        patient: {
          name: base.patient?.name ?? '',
          age: base.patient?.age ?? '',
          sex: base.patient?.sex ?? '',
          weight: base.patient?.weight ?? '',
          id_label: base.patient?.id_label ?? '',
          id_no: base.patient?.id_no ?? '',
        },
        doctor: {
          name: base.doctor?.name ?? '',
          qualification: base.doctor?.qualification ?? '',
          registration_no: base.doctor?.registration_no ?? '',
          clinic: base.doctor?.clinic ?? '',
          address: base.doctor?.address ?? '',
          phone: base.doctor?.phone ?? '',
        },
        clinical_findings: Array.isArray(base.clinical_findings) ? [...base.clinical_findings] : [],
        diagnosis: base.diagnosis ?? '',
        medicines: Array.isArray(base.medicines)
          ? base.medicines.map((m) => ({
              name: m.name ?? '',
              strength: m.strength ?? '',
              form: m.form ?? '',
              dose: m.dose ?? '',
              frequency: m.frequency ?? '',
              duration: m.duration ?? '',
              route: m.route ?? '',
              instructions: m.instructions ?? '',
              uncertain: Boolean(m.uncertain),
            }))
          : [],
        investigations: Array.isArray(base.investigations) ? [...base.investigations] : [],
        advice: base.advice ?? '',
        follow_up: base.follow_up ?? '',
        raw_transcription: base.raw_transcription ?? '',
        document_blocks: Array.isArray(base.document_blocks)
          ? base.document_blocks.map((b) => ({
              text: b.text ?? '',
              align: b.align || 'left',
              size: b.size || 'md',
              bold: Boolean(b.bold),
              indent: Number(b.indent || 0),
              group: b.group ?? '',
            }))
          : [],
        legibility: base.legibility || 'medium',
        unreadable_notes: Array.isArray(base.unreadable_notes) ? [...base.unreadable_notes] : [],
      };
    },

    cleanPayloadForApi(rxObj) {
      const cleanStr = (v) => (typeof v === 'string' && v.trim() !== '' ? v.trim() : null);
      return {
        date: cleanStr(rxObj.date),
        raw_header: (rxObj.raw_header || []).map((s) => s.trim()).filter(Boolean),
        patient: {
          name: cleanStr(rxObj.patient?.name),
          age: cleanStr(rxObj.patient?.age),
          sex: cleanStr(rxObj.patient?.sex),
          weight: cleanStr(rxObj.patient?.weight),
          id_label: cleanStr(rxObj.patient?.id_label),
          id_no: cleanStr(rxObj.patient?.id_no),
        },
        doctor: {
          name: cleanStr(rxObj.doctor?.name),
          qualification: cleanStr(rxObj.doctor?.qualification),
          registration_no: cleanStr(rxObj.doctor?.registration_no),
          clinic: cleanStr(rxObj.doctor?.clinic),
          address: cleanStr(rxObj.doctor?.address),
          phone: cleanStr(rxObj.doctor?.phone),
        },
        clinical_findings: (rxObj.clinical_findings || []).map((s) => s.trim()).filter(Boolean),
        diagnosis: cleanStr(rxObj.diagnosis),
        medicines: (rxObj.medicines || []).map((m) => ({
          name: cleanStr(m.name),
          strength: cleanStr(m.strength),
          form: cleanStr(m.form),
          dose: cleanStr(m.dose),
          frequency: cleanStr(m.frequency),
          duration: cleanStr(m.duration),
          route: cleanStr(m.route),
          instructions: cleanStr(m.instructions),
          uncertain: Boolean(m.uncertain),
        })),
        investigations: (rxObj.investigations || []).map((s) => s.trim()).filter(Boolean),
        advice: cleanStr(rxObj.advice),
        follow_up: cleanStr(rxObj.follow_up),
        raw_transcription:
          typeof rxObj.raw_transcription === 'string' && rxObj.raw_transcription.trim() !== ''
            ? rxObj.raw_transcription.replace(/\s+$/, '')
            : null,
        document_blocks: (rxObj.document_blocks || []).map((b) => ({
          text: typeof b.text === 'string' ? b.text : '',
          align: ['left', 'center', 'right'].includes(b.align) ? b.align : 'left',
          size: ['xs', 'sm', 'md', 'lg'].includes(b.size) ? b.size : 'md',
          bold: Boolean(b.bold),
          indent: Math.max(0, Math.min(6, Number(b.indent || 0))),
          group: cleanStr(b.group),
        })),
        legibility: rxObj.legibility || 'medium',
        unreadable_notes: (rxObj.unreadable_notes || []).map((s) => s.trim()).filter(Boolean),
      };
    },

    scheduleSave() {
      this.saveState = 'saving';
      if (this.saveTimer) clearTimeout(this.saveTimer);
      this.saveTimer = setTimeout(() => {
        this.saveEdits();
      }, 600);
    },

    async forceSave() {
      if (this.view !== 'result' || !this.currentJob || !this.rx) return;
      if (this.saveTimer) clearTimeout(this.saveTimer);
      await this.saveEdits();
    },

    async saveEdits() {
      if (!this.currentJob || !this.rx) return;
      this.saveState = 'saving';
      try {
        const res = await fetch(`/api/jobs/${this.currentJob.id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            edited_json: this.cleanPayloadForApi(this.rx),
            template: this.template,
          }),
        });
        if (!res.ok) {
          this.saveState = 'error';
          const err = await res.json();
          this.showToast(err.message || 'Failed to save changes.', 'error');
          return;
        }
        this.saveState = 'saved';
        this.previewVersion += 1;
      } catch (_) {
        this.saveState = 'error';
        this.showToast('Network error while saving changes.', 'error');
      }
    },

    async onTemplateChange() {
      if (!this.currentJob) return;
      await this.saveEdits();
      this.previewVersion += 1;
    },

    async switchToPreview() {
      if (this.saveTimer) {
        clearTimeout(this.saveTimer);
        await this.saveEdits();
      }
      this.previewVersion += 1;
      this.rightTab = 'preview';
    },

    async downloadFormat(format) {
      this.downloadMenuOpen = false;
      if (!this.currentJob) return;
      if (this.saveTimer) {
        clearTimeout(this.saveTimer);
        await this.saveEdits();
      }
      const url = `/api/jobs/${this.currentJob.id}/download?format=${encodeURIComponent(format)}&template=${encodeURIComponent(this.template)}`;
      window.location.href = url;
    },

    addMedicine() {
      if (!this.rx) return;
      this.rx.medicines.push({
        name: '',
        strength: '',
        form: '',
        dose: '',
        frequency: '',
        duration: '',
        route: '',
        instructions: '',
        uncertain: false,
      });
      this.scheduleSave();
    },

    removeMedicine(idx) {
      if (!this.rx) return;
      this.rx.medicines.splice(idx, 1);
      this.scheduleSave();
    },

    moveMedicine(idx, delta) {
      if (!this.rx) return;
      const next = idx + delta;
      if (next < 0 || next >= this.rx.medicines.length) return;
      const [item] = this.rx.medicines.splice(idx, 1);
      this.rx.medicines.splice(next, 0, item);
      this.scheduleSave();
    },

    updateInvestigations(rawText) {
      if (!this.rx) return;
      this.rx.investigations = rawText
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      this.scheduleSave();
    },

    updateLinesField(fieldName, rawText) {
      if (!this.rx) return;
      this.rx[fieldName] = rawText
        .split(/\r?\n/)
        .map((s) => s.trim())
        .filter(Boolean);
      this.scheduleSave();
    },

    addDocBlock() {
      if (!this.rx) return;
      if (!Array.isArray(this.rx.document_blocks)) {
        this.rx.document_blocks = [];
      }
      this.rx.document_blocks.push({
        text: '',
        align: 'left',
        size: 'md',
        bold: false,
        indent: 0,
        group: '',
      });
      this.scheduleSave();
    },

    removeDocBlock(idx) {
      if (!this.rx || !Array.isArray(this.rx.document_blocks)) return;
      this.rx.document_blocks.splice(idx, 1);
      this.scheduleSave();
    },

    moveDocBlock(idx, delta) {
      if (!this.rx || !Array.isArray(this.rx.document_blocks)) return;
      const next = idx + delta;
      if (next < 0 || next >= this.rx.document_blocks.length) return;
      const [item] = this.rx.document_blocks.splice(idx, 1);
      this.rx.document_blocks.splice(next, 0, item);
      this.scheduleSave();
    },

    async executeDelete() {
      const target = this.confirmDeleteTarget;
      this.confirmDeleteTarget = null;
      if (!target) return;
      try {
        const res = await fetch(`/api/jobs/${target.id}`, { method: 'DELETE' });
        if (!res.ok) {
          this.showToast('Failed to delete job.', 'error');
          return;
        }
        if (this.currentJob && this.currentJob.id === target.id) {
          this.resetToUpload();
        } else {
          await this.fetchHistory();
        }
        this.showToast('Prescription deleted.');
      } catch (_) {
        this.showToast('Network error while deleting job.', 'error');
      }
    },

    setPage(pageIdx) {
      if (!this.currentJob) return;
      if (pageIdx < 0 || pageIdx >= this.currentJob.page_count) return;
      this.activePage = pageIdx;
      this.resetViewer();
    },

    zoomIn() {
      this.viewer.scale = Math.min(4, +(this.viewer.scale + 0.25).toFixed(2));
    },

    zoomOut() {
      this.viewer.scale = Math.max(0.5, +(this.viewer.scale - 0.25).toFixed(2));
    },

    rotateViewer() {
      this.viewer.rotate = (this.viewer.rotate + 90) % 360;
    },

    toggleFitWidth() {
      this.viewer.fitWidth = !this.viewer.fitWidth;
      this.viewer.scale = 1;
      this.viewer.x = 0;
      this.viewer.y = 0;
    },

    resetViewer() {
      this.viewer.scale = 1;
      this.viewer.rotate = 0;
      this.viewer.x = 0;
      this.viewer.y = 0;
      this.viewer.fitWidth = false;
    },

    handleWheel(event) {
      const delta = event.deltaY < 0 ? 0.15 : -0.15;
      const next = +(this.viewer.scale + delta).toFixed(2);
      this.viewer.scale = Math.min(4, Math.max(0.5, next));
    },

    startPan(event) {
      this.viewer.panning = true;
      this.viewer.startX = event.clientX - this.viewer.x;
      this.viewer.startY = event.clientY - this.viewer.y;
    },

    onPan(event) {
      if (!this.viewer.panning) return;
      this.viewer.x = event.clientX - this.viewer.startX;
      this.viewer.y = event.clientY - this.viewer.startY;
    },

    endPan() {
      this.viewer.panning = false;
    },

    isStepDone(stepIdx) {
      const status = this.currentJob?.status || 'queued';
      const order = { queued: 0, preprocessing: 1, extracting: 2, ready: 3, failed: -1 };
      const currentIdx = order[status] ?? 0;
      return currentIdx > stepIdx || (status === 'ready' && stepIdx === 3);
    },

    stepCircleClass(stepIdx) {
      const status = this.currentJob?.status || 'queued';
      const order = { queued: 0, preprocessing: 1, extracting: 2, ready: 3, failed: -1 };
      const currentIdx = order[status] ?? 0;
      if (this.isStepDone(stepIdx)) {
        return 'bg-teal-700 text-white';
      }
      if (currentIdx === stepIdx && status !== 'failed') {
        return 'bg-teal-700/15 text-teal-700 dark:text-teal-300 ring-2 ring-teal-700 animate-pulse';
      }
      return 'bg-slate-200 dark:bg-slate-800 text-slate-500';
    },

    statusBadgeClass(status) {
      if (status === 'ready') return 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300';
      if (status === 'failed') return 'bg-red-100 text-red-800 dark:bg-red-900/50 dark:text-red-300';
      return 'bg-amber-100 text-amber-800 dark:bg-amber-900/50 dark:text-amber-300';
    },

    formatTime(iso) {
      if (!iso) return '';
      const date = new Date(this.parseUtcIso(iso));
      return date.toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    },
  };
}
