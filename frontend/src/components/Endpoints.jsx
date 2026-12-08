import { useEffect, useState } from 'react'
import { api } from '../api.js'

export default function Endpoints({ url, token }) {
  const [list, setList] = useState([])
  const [probe, setProbe] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => {
    api.endpoints().then(setList)
  }, [])

  async function run() {
    setBusy(true)
    setErr('')
    try {
      setProbe(await api.probe(url, token))
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid">
      <section className="card wide">
        <h2>What the Bitbucket DC API offers</h2>
        <table>
          <tbody>
            {list.map((e) => (
              <tr key={e.path}>
                <td className="small muted">{e.group}</td>
                <td><code>{e.path}</code></td>
                <td>{e.used ? <span className="chip add">used</span> : ''}</td>
                <td className="small">{e.what}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="card wide">
        <h2>Probe your server</h2>
        <p className="small muted">Uses the PR link above.</p>
        <button className="primary" onClick={run} disabled={!url || busy}>{busy ? 'Probing…' : 'Probe'}</button>
        {err && <div className="error">{err}</div>}
        {probe && (
          <table>
            <tbody>
              {probe.results.map((r) => (
                <tr key={r.name}>
                  <td><span className={`chip ${r.status === 200 ? 'add' : 'rem'}`}>{r.status}</span></td>
                  <td>{r.name}</td>
                  <td className="small"><code>{r.url}</code></td>
                  <td className="small muted">{r.fields ? r.fields.join(', ') : r.preview || r.error || ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}
