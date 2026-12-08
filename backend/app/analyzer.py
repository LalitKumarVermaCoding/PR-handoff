"""Orchestrates one PR analysis: fetch → diff → conflicts → explain."""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

from . import diff_analysis as da
from .bitbucket import BitbucketClient
from .config import settings
from .explainer import explain
from .url_parser import parse_pr_url


def _ts(ms: int | None) -> str | None:
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat(timespec="seconds")


def _user(u: dict | None) -> str:
    u = u or {}
    return u.get("displayName") or u.get("name") or u.get("slug") or "unknown"


def _path(p: dict | None) -> str | None:
    if not p:
        return None
    return p.get("toString") or "/".join(p.get("components") or []) or None


async def analyze_pr(pr_url: str, token: str | None = None, use_llm: bool = True, progress=None) -> dict[str, Any]:
    def step(msg: str):
        if progress:
            progress(msg)

    ref = parse_pr_url(pr_url)
    async with BitbucketClient(ref, token=token) as bb:
        step("Reading pull request")
        props, pr, merge, commits, activities = await asyncio.gather(
            bb.application_properties(), bb.pull_request(), bb.merge_status(), bb.commits(), bb.activities()
        )
        step("Listing changed files")
        changes = await bb.changes(max_items=settings.max_files)

        pr_head = pr["fromRef"]["latestCommit"]
        target_head = pr["toRef"]["latestCommit"]

        # Common ancestor: dedicated endpoint → diff's fromHash → parent of oldest PR commit.
        merge_base = None
        mb = await bb.merge_base()
        if mb and mb.get("id"):
            merge_base = mb["id"]

        step(f"Fetching diffs for {len(changes)} files")
        diffs = await asyncio.gather(
            *[bb.file_diff(_path(c["path"]), _path(c.get("srcPath")), settings.context_lines) for c in changes]
        )
        if not merge_base:
            for d in diffs:
                if d and d.get("fromHash"):
                    merge_base = d["fromHash"]
                    break
        if not merge_base and commits:
            parents = commits[-1].get("parents") or []
            merge_base = parents[0]["id"] if parents else None

        merge_info = {
            "can_merge": (merge or {}).get("canMerge"),
            "conflicted": bool((merge or {}).get("conflicted")),
            "outcome": (merge or {}).get("outcome"),
            "vetoes": [v.get("summaryMessage") or v.get("detailedMessage") for v in (merge or {}).get("vetoes") or []],
        }
        file_level_conflicts = any(c.get("conflict") for c in changes)

        step("Analysing files and conflicts")

        async def build_file(change: dict, diff_json: dict | None) -> dict[str, Any]:
            path = _path(change["path"])
            src_path = _path(change.get("srcPath"))
            ctype = change.get("type", "MODIFY")
            parsed = da.parse_bitbucket_diff(diff_json)
            f: dict[str, Any] = {
                "path": path,
                "src_path": src_path,
                "type": ctype,
                "category": da.file_category(path),
                "language": da.language_for(path),
                "binary": parsed["binary"],
                "truncated": parsed["truncated"],
                "source_note": None,
                "conflict": None,
            }

            old_path = src_path or path
            need_before = ctype in ("DELETE",) or not parsed["hunks"]
            need_after = ctype != "DELETE"
            before = after = None
            if not parsed["binary"]:
                tasks = []
                tasks.append(bb.raw_file(path, pr_head) if need_after else _none())
                tasks.append(bb.raw_file(old_path, merge_base) if (need_before and merge_base and ctype != "ADD") else _none())
                after, before = await asyncio.gather(*tasks)

            # If Bitbucket gave no diff (or truncated) but we have contents, diff locally.
            if (not parsed["hunks"] or parsed["truncated"]) and not parsed["binary"] and (before is not None or after is not None):
                if parsed["truncated"] and before is None and merge_base and ctype != "ADD":
                    before = await bb.raw_file(old_path, merge_base)
                hunks = da.diff_from_texts(before, after, settings.context_lines)
                if hunks:
                    parsed["hunks"] = hunks
                    parsed["added"] = sum(1 for h in hunks for l in h["lines"] if l["type"] == "added")
                    parsed["removed"] = sum(1 for h in hunks for l in h["lines"] if l["type"] == "removed")
                    f["source_note"] = "Diff computed locally from file contents (Bitbucket diff was empty or truncated)."

            f["added"], f["removed"] = parsed["added"], parsed["removed"]
            f["hunks"] = parsed["hunks"]
            f["unified"] = da.to_unified(None if ctype == "ADD" else old_path, None if ctype == "DELETE" else path, parsed["hunks"])
            f["replacements"] = da.find_replacements(parsed["hunks"])
            f["symbols"] = da.touched_symbols(parsed["hunks"])

            # ---- conflicts
            conflict = change.get("conflict")
            legacy = parsed["conflict_lines"]
            suspect = merge_info["conflicted"] and not file_level_conflicts and ctype in ("MODIFY", "MOVE")
            if (conflict or legacy or suspect) and merge_base and not parsed["binary"]:
                base_txt, target_txt, pr_txt = await asyncio.gather(
                    bb.raw_file(old_path, merge_base), bb.raw_file(old_path, target_head), _value(after) if after is not None else bb.raw_file(path, pr_head)
                )
                if target_txt is None and ctype != "ADD":
                    # Target deleted the file while the PR edits it (or vice-versa).
                    f["conflict"] = {
                        "kind": "delete/modify",
                        "our_change": (conflict or {}).get("ourChange", {}).get("type"),
                        "their_change": (conflict or {}).get("theirChange", {}).get("type"),
                        "regions": [],
                        "summary": "The target branch removed or renamed this file, but the PR still changes it.",
                    }
                elif base_txt is not None and pr_txt is not None and target_txt is not None:
                    tw = da.three_way(base_txt, target_txt, pr_txt)
                    if tw["conflicts"] or conflict or legacy:
                        f["conflict"] = {
                            "kind": "content",
                            "our_change": (conflict or {}).get("ourChange", {}).get("type"),
                            "their_change": (conflict or {}).get("theirChange", {}).get("type"),
                            "regions": tw["conflicts"],
                            "clean_pr_changes": tw["clean_pr_changes"],
                            "clean_target_changes": tw["clean_target_changes"],
                            "merged_preview": da.merged_preview(base_txt, target_txt, pr_txt) if tw["conflicts"] else None,
                            "summary": f"{len(tw['conflicts'])} conflicting region(s): the target branch and this PR changed the same lines differently."
                            if tw["conflicts"]
                            else "Bitbucket flags this file, but a line-level merge found no overlapping edits (likely a whitespace/rename conflict).",
                        }
            elif conflict:
                f["conflict"] = {"kind": "unknown", "regions": [], "summary": "Bitbucket flags a conflict on this file."}

            # ---- full source for the handoff
            if settings.include_full_source and not parsed["binary"]:
                text = after if ctype != "DELETE" else before
                if text is not None and len(text.encode("utf-8", "ignore")) > settings.max_source_bytes:
                    f["source_note"] = f"Full source omitted ({len(text) // 1024} KB > limit)."
                    text = None
                f["source"] = text
                f["source_label"] = "Removed file (before)" if ctype == "DELETE" else "File after this PR"
            else:
                f["source"] = None
                if parsed["binary"]:
                    f["source_note"] = "Binary file — content not shown."
            return f

        files = await asyncio.gather(*[build_file(c, d) for c, d in zip(changes, diffs)])

    by_type: dict[str, int] = {}
    by_cat: dict[str, int] = {}
    for f in files:
        by_type[f["type"]] = by_type.get(f["type"], 0) + 1
        by_cat[f["category"]] = by_cat.get(f["category"], 0) + 1

    report: dict[str, Any] = {
        "id": uuid.uuid4().hex[:12],
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pr": {
            "url": ref.ui_url,
            "project": ref.project_key,
            "repo": ref.repo_slug,
            "id": ref.pr_id,
            "title": pr.get("title"),
            "description": pr.get("description") or "",
            "state": pr.get("state"),
            "author": _user((pr.get("author") or {}).get("user")),
            "reviewers": [{"name": _user(r.get("user")), "status": r.get("status")} for r in pr.get("reviewers") or []],
            "source_branch": pr["fromRef"].get("displayId"),
            "target_branch": pr["toRef"].get("displayId"),
            "source_commit": pr_head,
            "target_commit": target_head,
            "merge_base": merge_base,
            "created": _ts(pr.get("createdDate")),
            "updated": _ts(pr.get("updatedDate")),
        },
        "bitbucket": {"version": (props or {}).get("version"), "name": (props or {}).get("displayName")},
        "merge": merge_info,
        "commits": [
            {
                "id": c.get("displayId") or c.get("id", "")[:11],
                "message": c.get("message", ""),
                "author": _user(c.get("author")),
                "date": _ts(c.get("authorTimestamp")),
            }
            for c in commits
        ],
        "comments": [
            {
                "author": _user(a.get("user")),
                "text": (a.get("comment") or {}).get("text", ""),
                "path": (a.get("commentAnchor") or {}).get("path"),
            }
            for a in activities
            if a.get("action") == "COMMENTED" and a.get("comment")
        ][:50],
        "stats": {
            "files": len(files),
            "added": sum(f["added"] for f in files),
            "removed": sum(f["removed"] for f in files),
            "by_type": by_type,
            "by_category": by_cat,
            "conflicted_files": sum(1 for f in files if f["conflict"]),
            "truncated_listing": len(changes) >= settings.max_files,
        },
        "files": list(files),
        "api_calls": bb.calls,
    }
    step("Explaining the change")
    report["explanation"] = await explain(report, use_llm=use_llm)
    for f in report["files"]:
        f["explanation"] = report["explanation"].get("files", {}).get(f["path"], "")
        if f["conflict"]:
            f["conflict"]["hint"] = report["explanation"].get("conflicts", {}).get(f["path"], "")
    return report


async def _none():
    return None


async def _value(v):
    return v
