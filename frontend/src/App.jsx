import { useEffect, useState } from 'react'
import { api, runAnalysis } from './api.js'
import Summary from './components/Summary.jsx'
import FileList from './components/FileList.jsx'
import FileDetail from './components/FileDetail.jsx'
import Conflicts from './components/Conflicts.jsx'
import Endpoints from './components/Endpoints.jsx'

const DEMO_URL = 'http://localhost:7990/projects/PAY/repos/payments-service/pull-requests/42/overview'

export default function App() {
  const [url, setUrl] = useState('')
  const [token, setToken] = useState('')
  const [useLlm, setUseLlm] = useState(true)
  const [cfg, setCfg] = useState(null)
  const [busy, setBusy] = useState(false)
  const [steps, setSteps] = useState([])
  const [error, setError] = useState('')
  const [report, setReport] = useState(null)
  const [tab, setTab] = useState('overview')
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    api.config().then(setCfg).catch(() => setCfg(null))
  }, [])

  async function analyze(e) {
    e?.preventDefault()
    setBusy(true)
    setError('')
    setSteps([])
    setReport(null)
    try {
      const r = await runAnalysis(url, token, useLlm, setSteps)
      setReport(r)
      setSelected(r.files[0]?.path ?? null)
      setTab(r.stats.conflicted_files ? 'conflicts' : 'overview')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const file = report?.files.find((f) => f.path === selected)
  const tabs = [
    ['overview', 'Overview'],
    ['files', `Files (${report?.stats.files ?? 0})`],
    ...(report?.stats.conflicted_files ? [['conflicts', `Conflicts (${report.stats.conflicted_files})`]] : []),
    ['handoff', 'Handoff'],
  ]

  return (
    <div className="app">
      <header className="top">
        <div className="brand">PR Handoff</div>
        <nav>
          <button className={`link ${tab === 'api' ? 'on' : ''}`} onClick={() => setTab('api')}>
            Bitbucket API
          </button>
        </nav>
      </header>

      <form className="bar" onSubmit={analyze}>
        <input
          className="url"
          placeholder="Bitbucket PR link"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          required
        />
        <input
          className="token"
          type="password"
          placeholder={cfg?.server_token_configured ? 'Token (optional)' : 'Access token'}
          value={token}
          onChange={(e) => setToken(e.target.value)}
        />
        <label className="chk" title={cfg?.llm_enabled ? cfg.llm_model : 'No LLM configured'}>
          <input type="checkbox" checked={useLlm && !!cfg?.llm_enabled} disabled={!cfg?.llm_enabled} onChange={(e) => setUseLlm(e.target.checked)} />
          AI
        </label>
        <button className="primary" disabled={busy}>
          {busy ? 'Analysing…' : 'Analyse'}
        </button>
        <button type="button" className="ghost" onClick={() => setUrl(DEMO_URL)}>
          Demo
        </button>
      </form>

      {busy && (
        <div className="progress">
          {steps.map((s, i) => (
            <span key={i} className={i === steps.length - 1 ? 'cur' : 'done'}>
              {s}
            </span>
          ))}
        </div>
      )}
      {error && <div className="error">{error}</div>}

      {tab === 'api' && <Endpoints url={url} token={token} onClose={() => setTab(report ? 'overview' : '')} />}

      {report && tab !== 'api' && (
        <>
          <div className="prhead">
            <h1>
              #{report.pr.id} {report.pr.title}
            </h1>
            <div className="meta">
              <code>{report.pr.source_branch}</code> → <code>{report.pr.target_branch}</code> · {report.pr.author} ·{' '}
              {report.pr.state} · <a href={report.pr.url} target="_blank" rel="noreferrer">Open in Bitbucket</a>
            </div>
          </div>
          <div className="tabs">
            {tabs.map(([k, label]) => (
              <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>
                {label}
              </button>
            ))}
          </div>

          {tab === 'overview' && <Summary report={report} onOpenFile={(p) => { setSelected(p); setTab('files') }} />}
          {tab === 'files' && (
            <div className="split">
              <FileList files={report.files} selected={selected} onSelect={setSelected} />
              {file && <FileDetail file={file} />}
            </div>
          )}
          {tab === 'conflicts' && <Conflicts report={report} />}
          {tab === 'handoff' && (
            <div className="handoff">
              <div className="actions">
                <a className="primary btn" href={`/api/reports/${report.id}/handoff.md`}>Download .md</a>
                <a className="btn" href={`/api/reports/${report.id}/handoff.html?download=true`}>Download .html</a>
                <a className="btn" href={`/api/reports/${report.id}/handoff.html`} target="_blank" rel="noreferrer">Open</a>
              </div>
              <iframe title="handoff" src={`/api/reports/${report.id}/handoff.html`} />
            </div>
          )}
        </>
      )}
    </div>
  )
}
