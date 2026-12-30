import type { ReactNode } from 'react'

function cells(line: string) {
  const trimmed = line.trim()
  if (!trimmed.includes('|')) return []
  const parts = trimmed.split(/(?<!\\)\|/)
  if (!parts[0]) parts.shift()
  if (!parts[parts.length - 1]) parts.pop()
  return parts.map(value => value.trim().replace(/\\\|/g, '|'))
}

/** Preserve original text unless a complete, rectangular pipe table is present.
 * Only text nodes are used. Never interpret model output as HTML or links.
 */
export default function AnswerText({ text, label }: { text: string; label: string }) {
  if (!text.includes('|') || !text.includes('---') || /^(?:\s*)(?:```|~~~)/m.test(text)) return <p>{text}</p>
  const lines = text.split(/\r?\n/)
  const output: ReactNode[] = []
  let start = 0
  function paragraph(end: number) {
    const part = lines.slice(start, end).join('\n')
    if (part.trim()) output.push(<p key={'text-' + start}>{part}</p>)
  }
  for (let i = 1; i < lines.length - 1; i++) {
    const separator = cells(lines[i])
    if (separator.length < 2 || !separator.every(value => /^:?-{3,}:?$/.test(value))) continue
    const headers = cells(lines[i - 1])
    if (headers.length !== separator.length || !headers.every(Boolean)) continue
    let end = i + 1
    const rows = []
    for (; end < lines.length && lines[end].includes('|'); end++) {
      const row = cells(lines[end])
      if (row.length !== headers.length) break
      rows.push(row)
    }
    if (!rows.length || lines[end]?.includes('|')) continue
    paragraph(i - 1)
    output.push(<div className="answer-table" key={'table-' + i} tabIndex={0} role="region" aria-label={label}>
      <table>
        <thead><tr>{headers.map((header, n) => <th key={n} scope="col">{header}</th>)}</tr></thead>
        <tbody>{rows.map((row, m) => <tr key={m}>
          {row.map((value, n) => <td key={n}>{value}</td>)}
        </tr>)}</tbody>
      </table>
    </div>)
    start = end
    i = end
  }
  if (!output.length) return <p>{text}</p>
  paragraph(lines.length)
  return <>{output}</>
}
