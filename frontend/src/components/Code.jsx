// Small shared renderers.

export function Inline({ text }) {
  // turn `code` spans into <code>
  const parts = (text || '').split('`')
  return parts.map((p, i) => (i % 2 ? <code key={i}>{p}</code> : <span key={i}>{p}</span>))
}

export function Badge({ type }) {
  const label = { ADD: 'Added', MODIFY: 'Modified', DELETE: 'Deleted', MOVE: 'Renamed', COPY: 'Copied' }[type] || type
  return <span className={`badge ${type}`}>{label}</span>
}

export function Diff({ hunks }) {
  if (!hunks?.length) return <div className="muted">No text diff.</div>
  return (
    <div className="diff">
      {hunks.map((h, i) => (
        <div key={i}>
          <div className="hh">
            @@ -{h.old_start},{h.old_span} +{h.new_start},{h.new_span} @@ {h.context}
          </div>
          {h.lines.map((l, j) => (
            <div key={j} className={`dl ${l.type}`}>
              <span className="ln">{l.old ?? ''}</span>
              <span className="ln">{l.new ?? ''}</span>
              <span className="sg">{l.type === 'added' ? '+' : l.type === 'removed' ? '-' : ' '}</span>
              <span className="tx">{l.text}</span>
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}

export function Block({ lines, empty = '(nothing)' }) {
  return <pre className="block">{lines?.length ? lines.join('\n') : empty}</pre>
}
