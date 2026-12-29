import assert from 'node:assert/strict'
import { test } from 'node:test'
import { findQuote } from '../src/lib/findQuote.ts'

// Page, quote, and the text that should be highlighted (null: nothing).
const CASES = [
  ['Incubate 15 min. Wash. Incubate 5 min.', '5 min', '5 min', 32],
  ['Add 150 µL buffer, then 50 µL sample', '50 µL', '50 µL', 24],
  ['An indirect or a direct ELISA', 'direct', 'direct', 17],
  ['Dilute 0.5 mL, then 5 mL', '5 mL', '5 mL', 20],
  ['Store at -20 °C', '20 °C', null],
  ['Read at\n  450\u00a0nm now', 'read at 450 nm', 'Read at\n  450\u00a0nm', 0],
  ['Add anti-\nrabbit IgG', 'anti-rabbit IgG', 'anti-\nrabbit IgG', 4],
  ['Add an anti-\nbody', 'antibody', 'anti-\nbody', 7],
  ['Keep at 2-\n8 °C', '2-8 °C', '2-\n8 °C', 8],
  ['The \ufb01nal wash', 'final wash', '\ufb01nal wash', 4],
  ['0.05% Tween\u2122 20 in PBS', 'Tween 20', 'Tween\u2122 20', 6],
  ['100 \u03bcL per well', '100 \u00b5L', '100 \u03bcL', 0],
  ['(a+b)*[c] costs $5', '(a+b)*[c]', '(a+b)*[c]', 0],
  ['Some text', '', null],
  ['Some text - here', '-', null],
  ['Some text', 'other', null],
]

for (const [page, quote, expected, start] of CASES) {
  test(`${JSON.stringify(quote)} in ${JSON.stringify(page)}`, () => {
    const found = findQuote(page, quote)
    assert.equal(found && page.slice(found.start, found.end), expected)
    if (found) assert.equal(found.start, start)
  })
}
