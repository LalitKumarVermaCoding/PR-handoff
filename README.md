# PR Handoff — Bitbucket Data Center

Paste a Bitbucket Data Center pull request link and you get:

- **Intent**: what the author is trying to do, from the title, description, commits and diff. An optional AI explanation can replace this text.
- **Per-file changes**: added, modified, deleted or renamed; +/- counts; functions and classes added, removed or edited; "X replaced with Y" blocks; the full diff and the full source.
- **Conflicts**: for each conflicting region, the **base** text, what the **target branch** has now, and what the **PR wants**. Also a merged file with git conflict markers.
- **Handoff document** for the reviewer, as Markdown and as self-contained HTML, including the source code.
- **Bitbucket API** page: lists what the DC REST API offers, with a **Probe** button that tests each endpoint on your server. See [docs/BITBUCKET_API.md](docs/BITBUCKET_API.md).

Python (FastAPI) backend, React + Vite frontend. It makes only read-only GET calls to Bitbucket.

## Run

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # set BITBUCKET_TOKEN (Read access), optional LLM settings
uvicorn app.main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm install
npm run dev                  # http://localhost:5173  (proxies /api → :8000)
```

Single process option: run `npm run build` in `frontend/`. The backend then serves `frontend/dist` at http://localhost:8000.

### Demo without Bitbucket

```bash
cd backend
uvicorn mock_bitbucket.server:app --port 7990
```

In the UI, click **Demo**, then **Analyse**. The mock PR #42 includes an added file, a deleted file, a rename, edits, and two real conflicts against `main`.

### Tests

```bash
cd backend && pytest -q
```

## Settings (backend/.env)

| Var | What |
|---|---|
| `BITBUCKET_TOKEN` | HTTP access token (Bearer). You can also paste a token per request in the UI; it is never stored. |
| `BITBUCKET_BASE_URL` | Only needed if the API host differs from the host in the PR link. |
| `BITBUCKET_VERIFY_SSL` | `true`, `false`, or a path to your corporate CA bundle. |
| `LLM_PROVIDER` | `none` (offline explanation), `anthropic`, or `openai` (any OpenAI-compatible endpoint: Azure, internal gateway, Ollama). |
| `MAX_FILES`, `MAX_SOURCE_BYTES`, `DIFF_CONTEXT_LINES` | Size limits. |

If the AI call fails, the offline explanation is used and the error is shown.

## Layout

```
backend/app/
  url_parser.py     PR link → host, project, repo, id (context paths, ~user repos, REST links)
  bitbucket.py      async REST client (paging, raw/browse fallback, clear auth errors)
  diff_analysis.py  diff parsing, replacements, symbols, diff3 conflict regions, merged preview
  analyzer.py       orchestration
  explainer.py      offline + LLM explanation
  handoff.py        Markdown / HTML handoff
  catalog.py        endpoint catalogue
  main.py           API: /api/analyze, /api/jobs/{id}, /api/reports/{id}[/handoff.md|.html], /api/bitbucket/*
backend/mock_bitbucket/   fake Bitbucket DC for demo + tests
frontend/src/             React UI
```
