import assert from 'node:assert/strict'
import test from 'node:test'
import { syncDocumentBlocksEdit, syncStructuredEditToBlocks } from './rx-sync.ts'
import type { Prescription } from './types.ts'

const baseRx = (): Prescription => ({
  date: '12/10/22',
  raw_header: ['THE WHITE TUSK', 'Smile Designing | Teeth Whitening'],
  patient: { name: 'Mr. Sachin Sansare', age: '28', sex: 'm', weight: null, id_label: 'UHID/IP No.', id_no: '10193' },
  doctor: { name: 'Dr. Ananya', qualification: 'MDS', registration_no: null, clinic: 'THE WHITE TUSK', address: null, phone: '+91 8108112511' },
  clinical_findings: ['C/o: toothache'],
  diagnosis: 'Pulpitis',
  medicines: [
    { name: 'Augmentin', strength: '625mg', form: 'Tab.', dose: null, frequency: '1 - 0 - 1', duration: '5days', route: null, instructions: 'after meals', uncertain: false },
    { name: 'Enzoflam', strength: null, form: 'Tab.', dose: null, frequency: '1 - 0 - 1', duration: '5days', route: null, instructions: 'after meals', uncertain: false },
  ],
  investigations: ['X-ray'],
  advice: 'Hexigel gum paint massage',
  follow_up: 'After 5 days',
  raw_transcription: null,
  document_blocks: [
    { text: 'THE WHITE TUSK', align: 'right', size: 'lg', bold: true, indent: 0, group: null },
    { text: 'Mr. Sachin Sansare', align: 'right', size: 'md', bold: false, indent: 0, group: null },
    { text: 'C/o: toothache', align: 'left', size: 'md', bold: false, indent: 0, group: null },
    { text: 'Tab. Augmentin 625mg', align: 'left', size: 'md', bold: false, indent: 1, group: 'after meals' },
    { text: '1 - 0 - 1 x 5days', align: 'left', size: 'md', bold: false, indent: 2, group: 'after meals' },
    { text: 'Tab. Enzoflam', align: 'left', size: 'md', bold: false, indent: 1, group: 'after meals' },
    { text: '1 - 0 - 1 x 5days', align: 'left', size: 'md', bold: false, indent: 2, group: 'after meals' },
    { text: 'Adv: Hexigel gum paint massage', align: 'left', size: 'md', bold: false, indent: 0, group: null },
  ],
  legibility: 'medium',
  unreadable_notes: [],
})

test('editing document_blocks updates Classic/Modern structured fields accurately', () => {
  const rx0 = baseRx()

  // Edit medicine strength in As-written layout -> updates medicines[0].strength
  const blocks1 = rx0.document_blocks.map((b, i) => (i === 3 ? { ...b, text: 'Tab. Augmentin 375mg' } : b))
  const rx1 = syncDocumentBlocksEdit(rx0, blocks1)
  assert.equal(rx1.medicines[0].strength, '375mg')
  assert.equal(rx1.medicines[0].name, 'Augmentin')

  // Edit duration on Medicine #1's indented line -> updates ONLY medicines[0].duration, NOT medicines[1]
  const blocks2 = rx1.document_blocks.map((b, i) => (i === 4 ? { ...b, text: '1 - 0 - 1 x 7days' } : b))
  const rx2 = syncDocumentBlocksEdit(rx1, blocks2)
  assert.equal(rx2.medicines[0].duration, '7days')
  assert.equal(rx2.medicines[1].duration, '5days')

  // Edit patient name in As-written layout -> updates patient.name
  const blocks3 = rx2.document_blocks.map((b, i) => (i === 1 ? { ...b, text: 'Mr. Rohit Sansare' } : b))
  const rx3 = syncDocumentBlocksEdit(rx2, blocks3)
  assert.equal(rx3.patient.name, 'Mr. Rohit Sansare')

  // Edit group label -> updates instructions
  const blocks4 = rx3.document_blocks.map((b, i) => (i === 3 ? { ...b, group: 'before meals' } : b))
  const rx4 = syncDocumentBlocksEdit(rx3, blocks4)
  assert.equal(rx4.medicines[0].instructions, 'before meals')
})

test('editing structured fields updates document_blocks for Exact template', () => {
  const rx0 = baseRx()
  const next = {
    ...rx0,
    patient: { ...rx0.patient, name: 'Mr. Vikram Sansare' },
    medicines: rx0.medicines.map((m, i) => (i === 0 ? { ...m, strength: '500mg' } : m)),
  }
  const synced = syncStructuredEditToBlocks(rx0, next)
  assert.equal(synced.document_blocks[1].text, 'Mr. Vikram Sansare')
  assert.equal(synced.document_blocks[3].text, 'Tab. Augmentin 500mg')
})
