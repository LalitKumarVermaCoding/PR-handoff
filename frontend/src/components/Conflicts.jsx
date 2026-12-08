import { useState } from 'react'
import { Block, Inline } from './Code.jsx'

export default function Conflicts({ report }) {
  const files = report.files.filter((f) => f.conflict)
  const { target_branch: tb, source_branch: sb } = report.pr
  return (
    <div className="conflicts">
      <div className="legend small muted">
        Base = common ancestor · Target = <code>{tb}</code> now · PR = <code>{sb}</code>
      </div>
      {files.map((f) => <ConflictFile key={f.path} f={f} tb={tb} />)}
    </div>
  )
}

function ConflictFile({ f, tb }) {
  const [showMerged, setShowMerged] = useState(false)
  const c = f.conflict
  return (
    <section className="card">
      <h2>⚠ <code>{f.path}</code></h2>
      <p className="small">{c.summary}</p>
      {c.hint && <div className="callout warn small"><Inline text={c.hint} /></div>}
      {c.regions.map((r, i) => (
        <div key={i} className="region">
          <div className="muted small">Region {i + 1} · base line {r.base_start}</div>
          <div className="three">
            <div><div className="lbl">Base</div><Block lines={r.base} /></div>
            <div><div className="lbl tgt">Target ({tb})</div><Block lines={r.target} empty="(deleted)" /></div>
            <div><div className="lbl add">PR wants</div><Block lines={r.pr} empty="(deleted)" /></div>
          </div>
        </div>
      ))}
      {c.merged_preview && (
        <>
          <button className="link" onClick={() => setShowMerged(!showMerged)}>
            {showMerged ? 'Hide' : 'Show'} merged file with markers
          </button>
          {showMerged && <pre className="block src">{c.merged_preview}</pre>}
        </>
      )}
    </section>
  )
}
