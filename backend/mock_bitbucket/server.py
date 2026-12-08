"""A tiny fake Bitbucket Data Center so the tool can be demoed and tested offline.

Run:  uvicorn mock_bitbucket.server:app --port 7990
PR:   http://localhost:7990/projects/PAY/repos/payments-service/pull-requests/42/overview
"""
from __future__ import annotations

import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse

from app.diff_analysis import diff_from_texts, three_way

from . import sample_repo as S

BASE_ID = "1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d"
TARGET_ID = "7f3e2d1c0b9a88776655443322110ffeeddccbba"
PR_ID = "c0ffee11223344556677889900aabbccddeeff00"
SNAP = {BASE_ID: S.BASE, TARGET_ID: S.TARGET, PR_ID: S.PR}
PROJECT, REPO = "PAY", "payments-service"
NOW = int(time.time() * 1000)

app = FastAPI(title="Mock Bitbucket Data Center")
API = "/rest/api/latest/projects/{project}/repos/{repo}"
API10 = "/rest/api/1.0/projects/{project}/repos/{repo}"


def _check(project: str, repo: str, pr_id: int | None = None):
    if project.upper() != PROJECT or repo != REPO or (pr_id is not None and pr_id != S.PR_META["id"]):
        raise HTTPException(404, {"errors": [{"message": "Not found"}]})


def _user(name: str):
    slug = name.lower().replace(" ", ".")
    return {"name": slug, "displayName": name, "slug": slug, "emailAddress": f"{slug}@example.com"}


def _path(p: str):
    parts = p.split("/")
    return {"components": parts, "parent": "/".join(parts[:-1]), "name": parts[-1], "toString": p,
            "extension": parts[-1].rsplit(".", 1)[-1] if "." in parts[-1] else ""}


def _changes():
    base, pr, target = S.BASE, S.PR, S.TARGET
    renamed_old = set(S.RENAMES.values())
    out = []
    for p in sorted(set(base) | set(pr)):
        if p in S.RENAMES:
            out.append({"path": _path(p), "srcPath": _path(S.RENAMES[p]), "type": "MOVE"})
        elif p in renamed_old:
            continue
        elif p not in base:
            out.append({"path": _path(p), "type": "ADD"})
        elif p not in pr:
            out.append({"path": _path(p), "type": "DELETE"})
        elif base[p] != pr[p]:
            c = {"path": _path(p), "type": "MODIFY"}
            if p in target and target[p] != base[p] and three_way(base[p], target[p], pr[p])["conflicts"]:
                c["conflict"] = {"ourChange": {"path": _path(p), "type": "MODIFY"}, "theirChange": {"path": _path(p), "type": "MODIFY"}}
            out.append(c)
    for c in out:
        c.update({"contentId": "x", "nodeType": "FILE", "executable": False, "properties": {"gitChangeType": c["type"]}})
    return out


def _pr_json():
    m = S.PR_META
    ref = lambda name, commit: {"id": f"refs/heads/{name}", "displayId": name, "latestCommit": commit,
                                "repository": {"slug": REPO, "project": {"key": PROJECT}}}
    return {
        "id": m["id"], "version": m["version"], "title": m["title"], "description": m["description"], "state": m["state"],
        "open": True, "closed": False, "createdDate": NOW - 3 * 86400000, "updatedDate": NOW - 3600000,
        "fromRef": ref(m["source_branch"], PR_ID), "toRef": ref(m["target_branch"], TARGET_ID),
        "author": {"user": _user(m["author"]), "role": "AUTHOR", "approved": False, "status": "UNAPPROVED"},
        "reviewers": [{"user": _user(n), "role": "REVIEWER", "approved": s == "APPROVED", "status": s} for n, s in m["reviewers"]],
        "links": {"self": [{"href": f"http://localhost:7990/projects/{PROJECT}/repos/{REPO}/pull-requests/{m['id']}"}]},
    }


def _bb_diff(src: str | None, dst: str | None, old: str | None, new: str | None, ctx: int):
    hunks = []
    for h in diff_from_texts(old, new, ctx):
        segs: list[dict] = []
        for ln in h["lines"]:
            t = {"added": "ADDED", "removed": "REMOVED"}.get(ln["type"], "CONTEXT")
            if not segs or segs[-1]["type"] != t:
                segs.append({"type": t, "lines": [], "truncated": False})
            segs[-1]["lines"].append({"source": ln["old"] or 0, "destination": ln["new"] or 0, "line": ln["text"], "truncated": False})
        hunks.append({"sourceLine": h["old_start"], "sourceSpan": h["old_span"], "destinationLine": h["new_start"],
                      "destinationSpan": h["new_span"], "segments": segs, "truncated": False})
    return {"fromHash": BASE_ID, "toHash": PR_ID, "contextLines": ctx, "whitespace": "SHOW",
            "diffs": [{"source": _path(src) if src else None, "destination": _path(dst) if dst else None, "hunks": hunks, "truncated": False}],
            "truncated": False}


def _paged(values, request: Request):
    start = int(request.query_params.get("start", 0))
    limit = int(request.query_params.get("limit", 25))
    page = values[start:start + limit]
    last = start + limit >= len(values)
    return {"size": len(page), "limit": limit, "start": start, "isLastPage": last, "values": page,
            **({} if last else {"nextPageStart": start + limit})}


@app.get("/rest/api/latest/application-properties")
@app.get("/rest/api/1.0/application-properties")
def props():
    return {"version": "8.19.1", "buildNumber": "8019001", "buildDate": str(NOW), "displayName": "Bitbucket (mock)"}


for prefix in (API, API10):

    @app.get(prefix + "/pull-requests/{pr_id}")
    def pr(project: str, repo: str, pr_id: int):
        _check(project, repo, pr_id)
        return _pr_json()

    @app.get(prefix + "/pull-requests/{pr_id}/changes")
    def changes(project: str, repo: str, pr_id: int, request: Request):
        _check(project, repo, pr_id)
        return _paged(_changes(), request) | {"fromHash": BASE_ID, "toHash": PR_ID}

    @app.get(prefix + "/pull-requests/{pr_id}/diff/{path:path}")
    def diff(project: str, repo: str, pr_id: int, path: str, srcPath: str | None = None, contextLines: int = 10):
        _check(project, repo, pr_id)
        old_path = srcPath or path
        old, new = S.BASE.get(old_path), S.PR.get(path)
        if old is None and new is None:
            raise HTTPException(404, {"errors": [{"message": f"{path} not in diff"}]})
        return _bb_diff(old_path if old is not None else None, path if new is not None else None, old, new, contextLines)

    @app.get(prefix + "/pull-requests/{pr_id}/merge")
    def merge(project: str, repo: str, pr_id: int):
        _check(project, repo, pr_id)
        conflicted = any(c.get("conflict") for c in _changes())
        return {"canMerge": False, "conflicted": conflicted, "outcome": "CONFLICTED" if conflicted else "CLEAN",
                "vetoes": [{"summaryMessage": "Requires 1 more approval", "detailedMessage": "You need 1 more approval."}]}

    @app.get(prefix + "/pull-requests/{pr_id}/merge-base")
    def merge_base(project: str, repo: str, pr_id: int):
        _check(project, repo, pr_id)
        return {"id": BASE_ID, "displayId": BASE_ID[:11], "message": "Release 2.4"}

    @app.get(prefix + "/pull-requests/{pr_id}/commits")
    def commits(project: str, repo: str, pr_id: int, request: Request):
        _check(project, repo, pr_id)
        msgs = S.PR_META["commits"]
        ids = [f"{i:02d}" + PR_ID[2:] for i in range(len(msgs))]
        vals = []
        for i, msg in reversed(list(enumerate(msgs))):  # newest first, like Bitbucket
            parent = ids[i - 1] if i else BASE_ID
            vals.append({"id": ids[i] if i < len(msgs) - 1 else PR_ID, "displayId": (ids[i] if i < len(msgs) - 1 else PR_ID)[:11],
                         "message": msg, "author": _user(S.PR_META["author"]), "authorTimestamp": NOW - (len(msgs) - i) * 3600000,
                         "parents": [{"id": parent}]})
        return _paged(vals, request)

    @app.get(prefix + "/pull-requests/{pr_id}/activities")
    def activities(project: str, repo: str, pr_id: int, request: Request):
        _check(project, repo, pr_id)
        vals = [{"id": i, "action": "COMMENTED", "user": _user(a), "comment": {"id": i, "text": t},
                 "commentAnchor": {"path": p, "line": 4, "lineType": "ADDED"}} for i, (a, t, p) in enumerate(S.PR_META["comments"])]
        vals.append({"id": 99, "action": "OPENED", "user": _user(S.PR_META["author"])})
        return _paged(vals, request)

    @app.get(prefix + "/raw/{path:path}")
    def raw(project: str, repo: str, path: str, at: str = PR_ID):
        _check(project, repo)
        snap = SNAP.get(at)
        if snap is None or path not in snap:
            raise HTTPException(404, {"errors": [{"message": f"{path} not found at {at[:11]}"}]})
        return PlainTextResponse(snap[path])
