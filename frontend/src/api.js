async function req(path, opts = {}) {
  const res = await fetch(path, {
    headers: { 'content-type': 'application/json' },
    ...opts,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`)
  return data
}

export const api = {
  config: () => req('/api/config'),
  endpoints: () => req('/api/bitbucket/endpoints'),
  probe: (pr_url, token) => req('/api/bitbucket/probe', { method: 'POST', body: JSON.stringify({ pr_url, token: token || null }) }),
  start: (pr_url, token, use_llm) =>
    req('/api/analyze', { method: 'POST', body: JSON.stringify({ pr_url, token: token || null, use_llm }) }),
  job: (id) => req(`/api/jobs/${id}`),
  report: (id) => req(`/api/reports/${id}`),
}

export async function runAnalysis(prUrl, token, useLlm, onStep) {
  const { job_id } = await api.start(prUrl, token, useLlm)
  for (;;) {
    await new Promise((r) => setTimeout(r, 700))
    const job = await api.job(job_id)
    onStep?.(job.steps)
    if (job.status === 'done') return api.report(job.report_id)
    if (job.status === 'error') throw new Error(job.error)
  }
}
