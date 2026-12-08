import { Badge, Inline } from './Code.jsx'

export default function Summary({ report, onOpenFile }) {
  const { explanation: ex, stats, merge, pr } = report
  const conflicted = merge.conflicted || stats.conflicted_files > 0
  return (
    <div className="grid">
      <section className="card wide">
        <h2>Intent</h2>
        <p className="intent"><Inline text={ex.overall_intent} /></p>
        {ex.summary_points?.length > 0 && (
          <ul>{ex.summary_points.map((p, i) => <li key={i}><Inline text={p} /></li>)}</ul>
        )}
        <div className="muted small">via {ex.provider}{ex.llm_error ? ` · AI failed: ${ex.llm_error}` : ''}</div>
      </section>

      <section className={`card ${conflicted ? 'warn' : merge.can_merge ? 'ok' : ''}`}>
        <h2>Merge</h2>
        <div className="big">{conflicted ? 'Conflicted' : merge.can_merge ? 'Clean' : merge.outcome || 'Unknown'}</div>
        {merge.vetoes.filter(Boolean).map((v, i) => <div key={i} className="small">• {v}</div>)}
        <div className="stats">
          <span>{stats.files} files</span>
          <span className="add">+{stats.added}</span>
          <span className="rem">−{stats.removed}</span>
        </div>
        <div className="small muted">base <code>{(pr.merge_base || '?').slice(0, 11)}</code></div>
      </section>

      {ex.risk_notes?.length > 0 && (
        <section className="card">
          <h2>Risks</h2>
          <ul>{ex.risk_notes.map((r, i) => <li key={i}><Inline text={r} /></li>)}</ul>
        </section>
      )}

      <section className="card">
        <h2>Checklist</h2>
        <ul className="check">{ex.review_checklist.map((c, i) => <li key={i}><Inline text={c} /></li>)}</ul>
      </section>

      <section className="card wide">
        <h2>Files</h2>
        <table>
          <tbody>
            {report.files.map((f) => (
              <tr key={f.path} onClick={() => onOpenFile(f.path)} className="clickable">
                <td><Badge type={f.type} /></td>
                <td><code>{f.path}</code>{f.conflict && <span className="warnmark"> ⚠</span>}</td>
                <td className="add num">+{f.added}</td>
                <td className="rem num">−{f.removed}</td>
                <td className="small"><Inline text={f.explanation} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {report.comments.length > 0 && (
        <section className="card wide">
          <h2>Comments</h2>
          {report.comments.map((c, i) => (
            <div key={i} className="small"><b>{c.author}</b>{c.path && <> · <code>{c.path}</code></>}: {c.text}</div>
          ))}
        </section>
      )}
    </div>
  )
}
