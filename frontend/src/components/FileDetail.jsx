import { useState } from 'react'
import { Badge, Block, Diff, Inline } from './Code.jsx'

export default function FileDetail({ file: f }) {
  const [view, setView] = useState('diff')
  const reps = f.replacements.filter((r) => r.kind === 'replaced')
  const sym = f.symbols
  return (
    <section className="detail">
      <h2>
        <Badge type={f.type} /> <code>{f.path}</code>
      </h2>
      {f.src_path && <div className="muted small">from <code>{f.src_path}</code></div>}
      {f.explanation && <p><Inline text={f.explanation} /></p>}

      <div className="chips">
        {sym.added.map((s) => <span key={'a' + s} className="chip add">+ {s}</span>)}
        {sym.removed.map((s) => <span key={'r' + s} className="chip rem">− {s}</span>)}
        {sym.modified.map((s) => <span key={'m' + s} className="chip">~ {s}</span>)}
      </div>

      {f.conflict && (
        <div className="callout warn small">⚠ {f.conflict.summary} See the Conflicts tab.</div>
      )}

      <div className="seg">
        <button className={view === 'diff' ? 'on' : ''} onClick={() => setView('diff')}>Diff</button>
        {reps.length > 0 && f.type !== 'ADD' && (
          <button className={view === 'rep' ? 'on' : ''} onClick={() => setView('rep')}>Replaced ({reps.length})</button>
        )}
        {f.source && <button className={view === 'src' ? 'on' : ''} onClick={() => setView('src')}>Source</button>}
      </div>

      {view === 'diff' && <Diff hunks={f.hunks} />}
      {view === 'rep' &&
        reps.map((r, i) => (
          <div key={i} className="rep">
            <div className="muted small">line {r.old_start} → {r.new_start}</div>
            <div className="two">
              <div><div className="lbl rem">Before</div><Block lines={r.old_lines} /></div>
              <div><div className="lbl add">After</div><Block lines={r.new_lines} /></div>
            </div>
          </div>
        ))}
      {view === 'src' && (
        <>
          <div className="muted small">{f.source_label}</div>
          <pre className="block src">{f.source}</pre>
        </>
      )}
      {f.source_note && <div className="muted small">{f.source_note}</div>}
    </section>
  )
}
