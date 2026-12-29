/**
 * Finds a draft's quote in its page. It follows contains_quote in the backend's
 * configurations/text.py, so a quote the rules accept can also be highlighted.
 */

const DASHES = /[\u2010-\u2015\u2212\u00ad]/
const DROPPED = /[\u200b-\u200d\u2060\ufeff\u2122\u2120\u00ae]/

interface Folded {
  text: string
  /** For each character of `text`, where it comes from in the original. */
  from: number[]
}

function foldCharacter(character: string): string {
  if (DROPPED.test(character)) return ''
  if (DASHES.test(character)) return '-'
  if (/[\u00ba\u02da]/.test(character)) return '°'
  if (/[\u2018\u2019]/.test(character)) return "'"
  if (/[\u201c\u201d]/.test(character)) return '"'
  if (character === '×') return 'x'
  return character.normalize('NFKC').toLowerCase()
}

function fold(original: string): Folded {
  let text = ''
  const from: number[] = []
  let position = 0
  for (const character of original) {
    for (const folded of foldCharacter(character)) {
      const space = /\s/.test(folded)
      // One space for any run of them, and none after a hyphen that breaks a word.
      const skip = space && (!text || text.endsWith(' ') || /[\p{L}\p{N}_]-$/u.test(text.slice(-3)))
      if (!skip) {
        text += space ? ' ' : folded
        for (let i = 0; i < folded.length; i++) from.push(position)
      }
    }
    position += character.length
  }
  return { text, from }
}

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&')

/** Whole words and numbers only: not "5 min" in "15 min", or "direct" in "indirect". */
function pattern(quote: string): RegExp {
  const body = quote.replace(/-$/, '')
  // A hyphen between letters may come from a line break, so it is optional.
  const source = body
    .replace(/(?<=\p{L})-(?=\p{L})/gu, '')
    .split(/(?<=\p{L})(?=\p{L})/u)
    .map(escape)
    .join('-?')
  let before = ''
  if (/^\p{Nd}/u.test(body)) before = '(?<!\\p{Nd})(?<!\\p{Nd}[.,])(?<![\\s(]-)(?<!^-)'
  else if (/^\p{L}/u.test(body)) before = '(?<!\\p{L})'
  let after = ''
  if (body !== quote) after = '(?=-)'
  else if (/\p{Nd}$/u.test(body)) after = '(?!\\p{Nd})(?![.,]\\p{Nd})'
  else if (/\p{L}$/u.test(body)) after = '(?!\\p{L})'
  return new RegExp(before + source + after, 'u')
}

/** Where the quote is in the page's text, or null if it isn't there. */
export function findQuote(text: string, quote: string): { start: number; end: number } | null {
  const folded = fold(quote).text.trim()
  if (!folded.replace(/-/g, '')) return null
  const page = fold(text)
  const match = pattern(folded).exec(page.text)
  if (!match) return null
  const start = page.from[match.index]
  const last = page.from[match.index + match[0].length - 1]
  if (start === undefined || last === undefined) return null
  return { start, end: last + String.fromCodePoint(text.codePointAt(last) ?? 0).length }
}
