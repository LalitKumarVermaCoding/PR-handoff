"""FastAPI app: PR → explanation → reviewer handoff."""
from __future__ import annotations

import asyncio
import re
import time
import uuid
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .analyzer import analyze_pr
from .bitbucket import BitbucketClient, BitbucketError
from .catalog import ENDPOINTS
from .config import settings
from .handoff import render_html, render_markdown
from .url_parser import InvalidPrUrl, parse_pr_url

app = FastAPI(title="PR Handoff", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_KEEP = 50
REPORTS: "OrderedDict[str, dict]" = OrderedDict()
JOBS: dict[str, dict] = {}


class AnalyzeIn(BaseModel):
    pr_url: str
    token: str | None = None  # optional per-request token (never stored)
    use_llm: bool = True


def _keep(report: dict):
    REPORTS[report["id"]] = report
    while len(REPORTS) > MAX_KEEP:
        REPORTS.popitem(last=False)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/config")
def config():
    return {
        "bitbucket_base_url": settings.bitbucket_base_url or None,
        "server_token_configured": bool(settings.bitbucket_token or (settings.bitbucket_username and settings.bitbucket_password)),
        "llm_provider": settings.llm_provider,
        "llm_enabled": settings.llm_enabled,
        "llm_model": settings.anthropic_model if settings.llm_provider == "anthropic" else settings.openai_model if settings.llm_provider == "openai" else None,
    }


@app.post("/api/analyze")
async def start_analysis(body: AnalyzeIn):
    try:
        parse_pr_url(body.pr_url)
    except InvalidPrUrl as e:
        raise HTTPException(400, str(e))
    job_id = uuid.uuid4().hex[:12]
    job = {"id": job_id, "status": "running", "steps": [], "report_id": None, "error": None, "started": time.time()}
    JOBS[job_id] = job

    async def run():
        try:
            report = await analyze_pr(body.pr_url, token=body.token, use_llm=body.use_llm, progress=job["steps"].append)
            _keep(report)
            job.update(status="done", report_id=report["id"])
        except (BitbucketError, InvalidPrUrl) as e:
            job.update(status="error", error=str(e))
        except Exception as e:  # pragma: no cover
            job.update(status="error", error=f"{type(e).__name__}: {e}")

    asyncio.create_task(run())
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")
    return {k: v for k, v in job.items() if k != "started"} | {"elapsed": round(time.time() - job["started"], 1)}


@app.get("/api/reports/{report_id}")
def get_report(report_id: str):
    r = REPORTS.get(report_id)
    if not r:
        raise HTTPException(404, "Report expired — run the analysis again.")
    return r


def _filename(r: dict, ext: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", (r["pr"]["title"] or "").strip())[:50].strip("-")
    return f"PR-{r['pr']['id']}-{slug or 'handoff'}-handoff.{ext}"


@app.get("/api/reports/{report_id}/handoff.md")
def handoff_md(report_id: str, download: bool = True):
    r = get_report(report_id)
    headers = {"Content-Disposition": f'attachment; filename="{_filename(r, "md")}"'} if download else {}
    return PlainTextResponse(render_markdown(r), media_type="text/markdown; charset=utf-8", headers=headers)


@app.get("/api/reports/{report_id}/handoff.html")
def handoff_html(report_id: str, download: bool = False):
    r = get_report(report_id)
    headers = {"Content-Disposition": f'attachment; filename="{_filename(r, "html")}"'} if download else {}
    return HTMLResponse(render_html(r), headers=headers)


@app.get("/api/bitbucket/endpoints")
def endpoints():
    return ENDPOINTS


class ProbeIn(BaseModel):
    pr_url: str
    token: str | None = None


@app.post("/api/bitbucket/probe")
async def probe(body: ProbeIn):
    """Hit each read-only PR endpoint and report status + top-level fields — shows what *your* server offers."""
    try:
        ref = parse_pr_url(body.pr_url)
    except InvalidPrUrl as e:
        raise HTTPException(400, str(e))
    results = []
    async with BitbucketClient(ref, token=body.token) as bb:
        pr = await bb._get(bb.pr_api, optional=True)
        head = (pr or {}).get("fromRef", {}).get("latestCommit")
        targets = [
            ("application-properties", f"{bb.base}/rest/api/latest/application-properties"),
            ("pull-request", bb.pr_api),
            ("changes", f"{bb.pr_api}/changes?limit=5"),
            ("diff (whole PR, json)", f"{bb.pr_api}/diff?contextLines=0"),
            ("diff (.diff text)", f"{bb.pr_api}.diff"),
            ("patch (.patch text)", f"{bb.pr_api}.patch"),
            ("merge status", f"{bb.pr_api}/merge"),
            ("merge-base", f"{bb.pr_api}/merge-base"),
            ("commits", f"{bb.pr_api}/commits?limit=5"),
            ("activities", f"{bb.pr_api}/activities?limit=5"),
            ("participants", f"{bb.pr_api}/participants"),
            ("blocker-comments", f"{bb.pr_api}/blocker-comments?limit=5"),
        ]
        if head:
            targets.append(("build-status", f"{bb.base}/rest/build-status/1.0/commits/{head}"))
        for name, url in targets:
            t0 = time.time()
            try:
                resp = await bb._client.get(url)
                info = {"name": name, "url": url.replace(bb.base, ""), "status": resp.status_code, "ms": int((time.time() - t0) * 1000)}
                ctype = resp.headers.get("content-type", "")
                if "json" in ctype:
                    data = resp.json()
                    info["fields"] = sorted(data.keys())[:25] if isinstance(data, dict) else ["(list)"]
                else:
                    info["preview"] = resp.text[:200]
            except Exception as e:
                info = {"name": name, "url": url.replace(bb.base, ""), "status": "error", "error": str(e)[:200]}
            results.append(info)
    return {"base_url": ref.base_url, "results": results}


# Serve the built React app (frontend/dist) when present, so one process is enough in prod.
_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _DIST.exists():
    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return Response(status_code=404)
        f = (_DIST / full_path).resolve()
        ok = full_path and f.is_file() and f.is_relative_to(_DIST.resolve())
        return FileResponse(f if ok else _DIST / "index.html")
