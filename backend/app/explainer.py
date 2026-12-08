"""Explain what the PR author is trying to do.

Two layers:
  1. A deterministic, offline explanation built from the diff (always available).
  2. An optional LLM explanation (Anthropic or any OpenAI-compatible endpoint,
     e.g. an internal gateway / Azure OpenAI / Ollama) that replaces the prose
     when configured. If the LLM call fails we keep layer 1 and record the error.
"""
from __future__ import annotations

import json
import re
from typing import Any

import httpx

from .config import settings


# --------------------------------------------------------------------------- heuristic

def _short(line: str, n: int = 80) -> str:
    line = line.strip()
    return line if len(line) <= n else line[: n - 1] + "…"


def _file_explanation(f: dict) -> str:
    t = f["type"]
    s = f["symbols"]
    parts: list[str] = []
    noun = {"test": "test file", "config": "config file", "docs": "documentation file", "lockfile": "lockfile"}.get(f["category"], "file")
    if f["binary"]:
        return {"ADD": f"Adds binary {noun}.", "DELETE": f"Deletes binary {noun}."}.get(t, f"Changes binary {noun}.")
    if t == "ADD":
        parts.append(f"New {noun} ({f['added']} lines).")
        if s["added"]:
            parts.append("Defines " + ", ".join(f"`{x}`" for x in s["added"][:8]) + ".")
    elif t == "DELETE":
        parts.append(f"Deletes this {noun} ({f['removed']} lines).")
        if s["removed"]:
            parts.append("It contained " + ", ".join(f"`{x}`" for x in s["removed"][:8]) + " — check nothing still calls these.")
    else:
        if t in ("MOVE", "COPY") and f.get("src_path"):
            parts.append(f"{'Renamed/moved' if t == 'MOVE' else 'Copied'} from `{f['src_path']}`.")
        if f["added"] or f["removed"]:
            places = len(f["replacements"])
            parts.append(f"+{f['added']} / −{f['removed']} lines in {places} place{'s' if places != 1 else ''}.")
        if s["added"]:
            parts.append("Adds " + ", ".join(f"`{x}`" for x in s["added"][:6]) + ".")
        if s["removed"]:
            parts.append("Removes " + ", ".join(f"`{x}`" for x in s["removed"][:6]) + ".")
        if s["modified"]:
            parts.append("Edits " + ", ".join(f"`{x}`" for x in s["modified"][:6]) + ".")
        singles = [r for r in f["replacements"] if r["kind"] == "replaced" and len(r["old_lines"]) == 1 and len(r["new_lines"]) == 1]
        for r in singles[:3]:
            parts.append(f"Replaces `{_short(r['old_lines'][0])}` with `{_short(r['new_lines'][0])}`.")
    if f.get("conflict"):
        parts.append("⚠ Conflicts with the target branch.")
    return " ".join(parts)


def _conflict_hint(f: dict, target_branch: str) -> str:
    c = f["conflict"]
    if c["kind"] == "delete/modify":
        return f"`{target_branch}` deleted or moved this file while the PR edits it. Decide whether the PR's edits should move to the new location or be dropped."
    hints = []
    for i, r in enumerate(c.get("regions", [])[:5], 1):
        tgt = "; ".join(_short(x, 60) for x in r["target"][:2]) or "(removed the lines)"
        pr = "; ".join(_short(x, 60) for x in r["pr"][:2]) or "(removed the lines)"
        hints.append(f"Region {i} (base line {r['base_start']}): `{target_branch}` now has `{tgt}`, the PR wants `{pr}`.")
    hints.append("The author must rebase/merge and pick one side or combine both.")
    return " ".join(hints)


def heuristic_explanation(report: dict) -> dict[str, Any]:
    pr = report["pr"]
    files = report["files"]
    stats = report["stats"]
    cats = stats["by_category"]

    desc = (pr.get("description") or "").strip()
    first_para = re.split(r"\n\s*\n", desc)[0].strip() if desc else ""
    intent = pr.get("title") or "Untitled PR"
    if first_para:
        intent += f" — {first_para[:400]}"
    elif report["commits"]:
        msgs = [c["message"].splitlines()[0] for c in report["commits"][:5]]
        intent += " — commits: " + "; ".join(msgs)

    points = []
    for kind, label in (("ADD", "added"), ("MODIFY", "modified"), ("DELETE", "deleted"), ("MOVE", "moved/renamed"), ("COPY", "copied")):
        if stats["by_type"].get(kind):
            names = [f"`{f['path'].rsplit('/', 1)[-1]}`" for f in files if f["type"] == kind][:6]
            points.append(f"{stats['by_type'][kind]} file(s) {label}: {', '.join(names)}")
    new_syms = sorted({s for f in files for s in f["symbols"]["added"]})
    gone_syms = sorted({s for f in files for s in f["symbols"]["removed"]})
    if new_syms:
        points.append("New code units: " + ", ".join(f"`{s}`" for s in new_syms[:10]))
    if gone_syms:
        points.append("Removed code units: " + ", ".join(f"`{s}`" for s in gone_syms[:10]))

    risks = []
    if report["merge"]["conflicted"] or stats["conflicted_files"]:
        risks.append(f"Merge conflicts in {stats['conflicted_files']} file(s) — PR cannot merge cleanly into `{pr['target_branch']}`.")
    for v in report["merge"]["vetoes"]:
        if v:
            risks.append(f"Merge check: {v}")
    if cats.get("source") and not cats.get("test"):
        risks.append("Source code changed but no test files were touched.")
    if cats.get("config"):
        risks.append("Configuration files changed — confirm values per environment.")
    if stats["by_type"].get("DELETE"):
        risks.append("Files are deleted — search for remaining references.")
    if stats["added"] + stats["removed"] > 800:
        risks.append(f"Large PR ({stats['added'] + stats['removed']} changed lines) — consider asking for a split.")
    if any(f["truncated"] for f in files) or stats["truncated_listing"]:
        risks.append("Some diffs were truncated by Bitbucket limits.")

    checklist = [
        "Does the change match the PR title/description and linked ticket?",
        "Are new code paths covered by tests?",
        "Are error cases and edge inputs handled?",
    ]
    if stats["conflicted_files"]:
        checklist.insert(0, "Conflicts resolved, and the resolution keeps the target branch's newer intent?")
    if gone_syms:
        checklist.append("Nothing still references the removed functions/classes?")
    if cats.get("config"):
        checklist.append("Config changes are safe for every environment (dev/UAT/prod)?")

    return {
        "provider": "heuristic",
        "overall_intent": intent,
        "summary_points": points,
        "risk_notes": risks,
        "review_checklist": checklist,
        "files": {f["path"]: _file_explanation(f) for f in files},
        "conflicts": {f["path"]: _conflict_hint(f, pr["target_branch"]) for f in files if f.get("conflict")},
    }


# --------------------------------------------------------------------------- LLM

_SYSTEM = (
    "You are a senior engineer preparing a code review handoff. Explain what the PR author is trying to achieve, "
    "in plain language a reviewer can act on. Be concrete and grounded in the diff; never invent behaviour that "
    "is not in the code. For conflicts, say what the target branch has, what the PR wants, and what a correct "
    "resolution must keep. Reply with JSON only."
)

_SCHEMA = """Return exactly this JSON shape:
{
  "overall_intent": "2-4 sentences: what the author is trying to do and why",
  "summary_points": ["key change", "..."],
  "risk_notes": ["risk or thing that could break", "..."],
  "review_checklist": ["specific thing the reviewer should verify", "..."],
  "files": {"<path>": "1-3 sentences: what changed in this file and why"},
  "conflicts": {"<path>": "what target has vs what PR wants, and how to resolve"}
}"""


def _build_prompt(report: dict) -> str:
    pr = report["pr"]
    budget = settings.llm_max_prompt_chars
    head = [
        f"PR #{pr['id']}: {pr['title']}",
        f"Branch: {pr['source_branch']} -> {pr['target_branch']}",
        f"Author: {pr['author']}",
        f"Description:\n{(pr['description'] or '(none)')[:4000]}",
        "Commits:\n" + "\n".join(f"- {c['message'].splitlines()[0] if c['message'] else ''}" for c in report["commits"][:40]),
        f"Merge status: conflicted={report['merge']['conflicted']} vetoes={report['merge']['vetoes']}",
    ]
    if report["comments"]:
        head.append("Reviewer comments so far:\n" + "\n".join(f"- {c['author']}: {c['text'][:200]}" for c in report["comments"][:15]))
    body: list[str] = []
    used = sum(len(x) for x in head)
    per_file = max(1500, (budget - used) // max(1, len(report["files"])))
    for f in report["files"]:
        chunk = [f"\n### {f['type']} {f['path']}" + (f" (from {f['src_path']})" if f.get("src_path") else "")]
        diff = f["unified"]
        if len(diff) > per_file:
            diff = diff[:per_file] + "\n... (diff truncated)"
        chunk.append(diff)
        if f.get("conflict"):
            for i, r in enumerate(f["conflict"].get("regions", [])[:6], 1):
                chunk.append(
                    f"CONFLICT {i} at base line {r['base_start']}:\n"
                    f"BASE:\n{chr(10).join(r['base'][:30])}\nTARGET BRANCH:\n{chr(10).join(r['target'][:30])}\nPR:\n{chr(10).join(r['pr'][:30])}"
                )
            if f["conflict"]["kind"] == "delete/modify":
                chunk.append("CONFLICT: target branch deleted/moved this file, PR modifies it.")
        text = "\n".join(chunk)
        if used + len(text) > budget:
            body.append(f"\n(+{len(report['files']) - len(body)} more files omitted for length)")
            break
        body.append(text)
        used += len(text)
    return "\n\n".join(head) + "\n\nDIFFS:" + "".join(body) + "\n\n" + _SCHEMA


def _extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("LLM reply had no JSON object")
    return json.loads(text[start : end + 1])


async def _call_anthropic(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=settings.llm_timeout) as c:
        r = await c.post(
            f"{settings.anthropic_base_url}/v1/messages",
            headers={"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={
                "model": settings.anthropic_model,
                "max_tokens": 8000,
                "system": _SYSTEM,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")


async def _call_openai(prompt: str) -> str:
    headers = {"content-type": "application/json"}
    if settings.openai_api_key:
        headers["authorization"] = f"Bearer {settings.openai_api_key}"
        headers["api-key"] = settings.openai_api_key  # Azure OpenAI style
    async with httpx.AsyncClient(timeout=settings.llm_timeout) as c:
        r = await c.post(
            f"{settings.openai_base_url}/chat/completions",
            headers=headers,
            json={
                "model": settings.openai_model,
                "temperature": 0.2,
                "messages": [{"role": "system", "content": _SYSTEM}, {"role": "user", "content": prompt}],
            },
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


async def explain(report: dict, use_llm: bool = True) -> dict[str, Any]:
    base = heuristic_explanation(report)
    if not (use_llm and settings.llm_enabled):
        return base
    try:
        prompt = _build_prompt(report)
        raw = await (_call_anthropic(prompt) if settings.llm_provider == "anthropic" else _call_openai(prompt))
        data = _extract_json(raw)
    except Exception as e:  # keep the offline explanation
        base["llm_error"] = f"{type(e).__name__}: {e}"[:500]
        return base
    merged = dict(base)
    merged["provider"] = f"{settings.llm_provider}:{settings.anthropic_model if settings.llm_provider == 'anthropic' else settings.openai_model}"
    for key in ("overall_intent", "summary_points", "risk_notes", "review_checklist"):
        if data.get(key):
            merged[key] = data[key]
    # Keep heuristic facts (stats, symbols) and prepend the LLM's reasoning per file.
    merged["files"] = {p: (data.get("files", {}).get(p) or txt) for p, txt in base["files"].items()}
    merged["conflicts"] = {p: (data.get("conflicts", {}).get(p) or txt) for p, txt in base["conflicts"].items()}
    merged["facts"] = base["files"]
    return merged
