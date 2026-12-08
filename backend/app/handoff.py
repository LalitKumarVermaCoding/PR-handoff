"""Render the reviewer handoff document (Markdown and self-contained HTML)."""
from __future__ import annotations

import html
from typing import Any

TYPE_LABEL = {"ADD": "Added", "MODIFY": "Modified", "DELETE": "Deleted", "MOVE": "Renamed", "COPY": "Copied"}


def _fence(text: str, lang: str = "") -> str:
    ticks = "```"
    while ticks in text:
        ticks += "`"
    return f"{ticks}{lang}\n{text.rstrip()}\n{ticks}"


def _anchor(path: str) -> str:
    return "f-" + "".join(ch if ch.isalnum() else "-" for ch in path.lower())


# =========================================================================== Markdown

def render_markdown(r: dict[str, Any]) -> str:
    pr, ex, st, mg = r["pr"], r["explanation"], r["stats"], r["merge"]
    out: list[str] = []
    a = out.append
    a(f"# Review handoff — PR #{pr['id']}: {pr['title']}")
    a("")
    a(f"**Link:** {pr['url']}  ")
    a(f"**Repo:** `{pr['project']}/{pr['repo']}` · **Branches:** `{pr['source_branch']}` → `{pr['target_branch']}`  ")
    a(f"**Author:** {pr['author']} · **State:** {pr['state']} · **Updated:** {pr['updated'] or '-'}  ")
    if pr["reviewers"]:
        a("**Reviewers:** " + ", ".join(f"{x['name']} ({x['status'].lower()})" for x in pr["reviewers"]) + "  ")
    a(f"**Commits:** PR head `{(pr['source_commit'] or '')[:11]}` · target head `{(pr['target_commit'] or '')[:11]}` · merge base `{(pr['merge_base'] or 'unknown')[:11]}`  ")
    a(f"**Generated:** {r['generated_at']} · explanation by `{ex['provider']}`")
    a("")
    a("## What the author is trying to do")
    a("")
    a(ex["overall_intent"])
    a("")
    if ex["summary_points"]:
        out.extend(f"- {p}" for p in ex["summary_points"])
        a("")
    a("## Merge status")
    a("")
    if mg["conflicted"] or st["conflicted_files"]:
        a(f"⚠ **Conflicted** — {st['conflicted_files']} file(s) conflict with `{pr['target_branch']}`. See [Conflicts](#conflicts).")
    elif mg["can_merge"]:
        a("✅ Can merge cleanly.")
    else:
        a(f"Outcome: `{mg['outcome'] or 'unknown'}`")
    for v in mg["vetoes"]:
        if v:
            a(f"- Merge check: {v}")
    a("")
    if ex["risk_notes"]:
        a("## Risks to check")
        a("")
        out.extend(f"- {x}" for x in ex["risk_notes"])
        a("")
    a("## Files changed")
    a("")
    a(f"{st['files']} files · +{st['added']} / −{st['removed']} lines")
    a("")
    a("| File | Change | + | − | Conflict |")
    a("|---|---|---:|---:|:---:|")
    for f in r["files"]:
        name = f["path"] + (f" ← {f['src_path']}" if f.get("src_path") else "")
        a(f"| [`{name}`](#{_anchor(f['path'])}) | {TYPE_LABEL.get(f['type'], f['type'])} | {f['added']} | {f['removed']} | {'⚠' if f['conflict'] else ''} |")
    a("")
    if r["commits"]:
        a("## Commits")
        a("")
        for c in r["commits"]:
            a(f"- `{c['id']}` {c['message'].splitlines()[0] if c['message'] else ''} — {c['author']}")
        a("")

    conflicted = [f for f in r["files"] if f["conflict"]]
    if conflicted:
        a("## Conflicts")
        a("")
        a(f"*Target* = current `{pr['target_branch']}`; *PR* = `{pr['source_branch']}`; *Base* = their common ancestor.")
        a("")
        for f in conflicted:
            c = f["conflict"]
            a(f"### ⚠ `{f['path']}`")
            a("")
            a(c["summary"])
            a("")
            if c.get("hint"):
                a(f"**What to do:** {c['hint']}")
                a("")
            for i, reg in enumerate(c.get("regions", []), 1):
                a(f"**Region {i}** — base line {reg['base_start']}, target line {reg['target_start']}, PR line {reg['pr_start']}")
                a("")
                a("Base (before both changes):")
                a(_fence("\n".join(reg["base"]) or "(nothing)", f["language"]))
                a(f"Target `{pr['target_branch']}` replaced it with:")
                a(_fence("\n".join(reg["target"]) or "(deleted)", f["language"]))
                a("PR wants to replace it with:")
                a(_fence("\n".join(reg["pr"]) or "(deleted)", f["language"]))
                a("")
            if c.get("merged_preview"):
                a("<details><summary>Merged file with conflict markers</summary>")
                a("")
                a(_fence(c["merged_preview"], f["language"]))
                a("")
                a("</details>")
                a("")

    a("## File-by-file")
    a("")
    for f in r["files"]:
        a(f'<a id="{_anchor(f["path"])}"></a>')
        a(f"### {TYPE_LABEL.get(f['type'], f['type'])}: `{f['path']}`")
        a("")
        if f.get("src_path"):
            a(f"From `{f['src_path']}`")
            a("")
        if f.get("explanation"):
            a(f"**Explanation:** {f['explanation']}")
            a("")
        reps = [x for x in f["replacements"] if x["kind"] == "replaced"]
        if reps and f["type"] != "ADD":
            a("**Replaced code:**")
            a("")
            for x in reps[:10]:
                a(f"- Line {x['old_start']} → {x['new_start']}:")
                a("")
                a(_fence("\n".join("- " + l for l in x["old_lines"][:25]) + "\n" + "\n".join("+ " + l for l in x["new_lines"][:25]), "diff"))
            a("")
        if f["hunks"]:
            a("<details><summary>Diff</summary>")
            a("")
            a(_fence(f["unified"], "diff"))
            a("")
            a("</details>")
            a("")
        if f.get("source"):
            a(f"<details><summary>Source — {f['source_label']}</summary>")
            a("")
            a(_fence(f["source"], f["language"]))
            a("")
            a("</details>")
            a("")
        if f.get("source_note"):
            a(f"_{f['source_note']}_")
            a("")

    a("## Reviewer checklist")
    a("")
    out.extend(f"- [ ] {x}" for x in ex["review_checklist"])
    a("")
    if r["comments"]:
        a("## Existing PR comments")
        a("")
        for c in r["comments"][:20]:
            loc = f" (`{c['path']}`)" if c.get("path") else ""
            a(f"- **{c['author']}**{loc}: {c['text'][:300]}")
        a("")
    a("## Appendix — Bitbucket endpoints called")
    a("")
    for call in r["api_calls"]:
        a(f"- `{call['status']}` `{call['url']}`")
    if ex.get("llm_error"):
        a("")
        a(f"_LLM explanation failed, offline explanation used: {ex['llm_error']}_")
    return "\n".join(out) + "\n"


# =========================================================================== HTML

_CSS = """
:root{--bg:#fff;--fg:#172b4d;--mut:#5e6c84;--line:#dfe1e6;--add:#e3fcef;--addfg:#006644;--rem:#ffebe6;--remfg:#bf2600;--warn:#fff7d6;--card:#f7f8f9}
*{box-sizing:border-box}body{font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;color:var(--fg);background:var(--bg);margin:0}
main{max-width:1100px;margin:0 auto;padding:32px 24px 80px}h1{font-size:24px;margin:0 0 8px}h2{font-size:18px;margin:32px 0 10px;border-bottom:1px solid var(--line);padding-bottom:6px}
h3{font-size:15px;margin:24px 0 8px}code{font:12.5px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--card);padding:1px 4px;border-radius:3px}
.meta{color:var(--mut)}.meta b{color:var(--fg)}.pill{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;font-weight:600;background:var(--card);border:1px solid var(--line)}
.ADD{background:var(--add);color:var(--addfg)}.DELETE{background:var(--rem);color:var(--remfg)}.MODIFY{background:#deebff;color:#0747a6}.MOVE,.COPY{background:#eae6ff;color:#403294}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left}th{color:var(--mut);font-weight:600}
.num{text-align:right;font-variant-numeric:tabular-nums}.callout{background:var(--card);border-left:4px solid #0052cc;padding:12px 14px;border-radius:4px}
.warn{background:var(--warn);border-left-color:#ff991f}.ok{border-left-color:#36b37e}
pre{background:var(--card);border:1px solid var(--line);border-radius:4px;padding:10px;overflow:auto;font:12.5px/1.45 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;margin:6px 0}
.diff{padding:0}.diff div{padding:0 10px;white-space:pre}.diff .a{background:var(--add)}.diff .r{background:var(--rem)}.diff .h{color:var(--mut);background:#f4f5f7}
.three{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.three h4{margin:6px 0 0;font-size:12px;color:var(--mut)}
details{margin:8px 0}summary{cursor:pointer;color:#0052cc}.file{border:1px solid var(--line);border-radius:6px;padding:4px 16px 12px;margin:14px 0}
@media print{details{display:block}details>*{display:block}}
"""


def _e(s: Any) -> str:
    return html.escape("" if s is None else str(s))


def _diff_html(f: dict) -> str:
    rows = []
    for h in f["hunks"]:
        rows.append(f'<div class="h">@@ -{h["old_start"]},{h["old_span"]} +{h["new_start"]},{h["new_span"]} @@ {_e(h.get("context"))}</div>')
        for ln in h["lines"]:
            cls, sign = {"added": ("a", "+"), "removed": ("r", "-")}.get(ln["type"], ("", " "))
            rows.append(f'<div class="{cls}">{sign}{_e(ln["text"])}</div>')
    return f'<pre class="diff">{"".join(rows)}</pre>'


def render_html(r: dict[str, Any]) -> str:
    pr, ex, st, mg = r["pr"], r["explanation"], r["stats"], r["merge"]
    h: list[str] = []
    a = h.append
    a(f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>")
    a(f"<title>Handoff PR #{pr['id']} — {_e(pr['title'])}</title><style>{_CSS}</style></head><body><main>")
    a(f"<h1>PR #{pr['id']}: {_e(pr['title'])}</h1>")
    a(f'<p class="meta"><a href="{_e(pr["url"])}">{_e(pr["url"])}</a><br>')
    a(f"<b>{_e(pr['project'])}/{_e(pr['repo'])}</b> · <code>{_e(pr['source_branch'])}</code> → <code>{_e(pr['target_branch'])}</code> · ")
    a(f"by <b>{_e(pr['author'])}</b> · {_e(pr['state'])} · updated {_e(pr['updated'])}<br>")
    if pr["reviewers"]:
        a("Reviewers: " + ", ".join(f"{_e(x['name'])} ({_e(x['status'].lower())})" for x in pr["reviewers"]) + "<br>")
    a(f"PR head <code>{_e((pr['source_commit'] or '')[:11])}</code> · target <code>{_e((pr['target_commit'] or '')[:11])}</code> · base <code>{_e((pr['merge_base'] or '?')[:11])}</code> · explained by <code>{_e(ex['provider'])}</code></p>")

    a("<h2>What the author is trying to do</h2>")
    a(f'<div class="callout"><p>{_e(ex["overall_intent"])}</p>')
    if ex["summary_points"]:
        a("<ul>" + "".join(f"<li>{_md_inline(p)}</li>" for p in ex["summary_points"]) + "</ul>")
    a("</div>")

    a("<h2>Merge status</h2>")
    if mg["conflicted"] or st["conflicted_files"]:
        a(f'<div class="callout warn"><b>Conflicted</b> — {st["conflicted_files"]} file(s) conflict with <code>{_e(pr["target_branch"])}</code>. <a href="#conflicts">See conflicts</a>.</div>')
    elif mg["can_merge"]:
        a('<div class="callout ok">Can merge cleanly.</div>')
    else:
        a(f'<div class="callout">Outcome: <code>{_e(mg["outcome"] or "unknown")}</code></div>')
    if [v for v in mg["vetoes"] if v]:
        a("<ul>" + "".join(f"<li>{_e(v)}</li>" for v in mg["vetoes"] if v) + "</ul>")

    if ex["risk_notes"]:
        a("<h2>Risks to check</h2><ul>" + "".join(f"<li>{_md_inline(x)}</li>" for x in ex["risk_notes"]) + "</ul>")

    a(f"<h2>Files changed</h2><p class='meta'>{st['files']} files · +{st['added']} / −{st['removed']}</p>")
    a("<table><tr><th>File</th><th>Change</th><th class='num'>+</th><th class='num'>−</th><th>Conflict</th></tr>")
    for f in r["files"]:
        src = f" <span class='meta'>← {_e(f['src_path'])}</span>" if f.get("src_path") else ""
        a(
            f"<tr><td><a href='#{_anchor(f['path'])}'><code>{_e(f['path'])}</code></a>{src}</td>"
            f"<td><span class='pill {f['type']}'>{TYPE_LABEL.get(f['type'], f['type'])}</span></td>"
            f"<td class='num'>{f['added']}</td><td class='num'>{f['removed']}</td><td>{'⚠' if f['conflict'] else ''}</td></tr>"
        )
    a("</table>")

    if r["commits"]:
        a("<h2>Commits</h2><ul>" + "".join(f"<li><code>{_e(c['id'])}</code> {_e(c['message'].splitlines()[0] if c['message'] else '')} <span class='meta'>— {_e(c['author'])}</span></li>" for c in r["commits"]) + "</ul>")

    conflicted = [f for f in r["files"] if f["conflict"]]
    if conflicted:
        a(f'<h2 id="conflicts">Conflicts</h2><p class="meta">Target = current <code>{_e(pr["target_branch"])}</code> · PR = <code>{_e(pr["source_branch"])}</code> · Base = common ancestor</p>')
        for f in conflicted:
            c = f["conflict"]
            a(f'<div class="file"><h3>⚠ <code>{_e(f["path"])}</code></h3><p>{_e(c["summary"])}</p>')
            if c.get("hint"):
                a(f'<div class="callout warn"><b>What to do:</b> {_md_inline(c["hint"])}</div>')
            for i, reg in enumerate(c.get("regions", []), 1):
                a(f"<p><b>Region {i}</b> <span class='meta'>base line {reg['base_start']} · target line {reg['target_start']} · PR line {reg['pr_start']}</span></p>")
                a('<div class="three">')
                for label, lines in (("Base (before)", reg["base"]), (f"Target {pr['target_branch']} has", reg["target"]), ("PR wants", reg["pr"])):
                    a(f"<div><h4>{_e(label)}</h4><pre>{_e(chr(10).join(lines) or '(nothing)')}</pre></div>")
                a("</div>")
            if c.get("merged_preview"):
                a(f"<details><summary>Merged file with conflict markers</summary><pre>{_e(c['merged_preview'])}</pre></details>")
            a("</div>")

    a("<h2>File-by-file</h2>")
    for f in r["files"]:
        a(f'<div class="file" id="{_anchor(f["path"])}"><h3><span class="pill {f["type"]}">{TYPE_LABEL.get(f["type"], f["type"])}</span> <code>{_e(f["path"])}</code></h3>')
        if f.get("src_path"):
            a(f"<p class='meta'>from <code>{_e(f['src_path'])}</code></p>")
        if f.get("explanation"):
            a(f"<p>{_md_inline(f['explanation'])}</p>")
        reps = [x for x in f["replacements"] if x["kind"] == "replaced"]
        if reps and f["type"] != "ADD":
            a("<details open><summary>Replaced code</summary>")
            for x in reps[:10]:
                rows = "".join(f'<div class="r">-{_e(l)}</div>' for l in x["old_lines"][:25]) + "".join(f'<div class="a">+{_e(l)}</div>' for l in x["new_lines"][:25])
                a(f"<p class='meta'>line {x['old_start']} → {x['new_start']}</p><pre class='diff'>{rows}</pre>")
            a("</details>")
        if f["hunks"]:
            a(f"<details><summary>Diff</summary>{_diff_html(f)}</details>")
        if f.get("source"):
            a(f"<details><summary>Source — {_e(f['source_label'])}</summary><pre>{_e(f['source'])}</pre></details>")
        if f.get("source_note"):
            a(f"<p class='meta'><i>{_e(f['source_note'])}</i></p>")
        a("</div>")

    a("<h2>Reviewer checklist</h2><ul>" + "".join(f"<li>☐ {_md_inline(x)}</li>" for x in ex["review_checklist"]) + "</ul>")
    if r["comments"]:
        a("<h2>Existing PR comments</h2><ul>" + "".join(
            f"<li><b>{_e(c['author'])}</b>{' (<code>' + _e(c['path']) + '</code>)' if c.get('path') else ''}: {_e(c['text'][:300])}</li>" for c in r["comments"][:20]
        ) + "</ul>")
    a("<h2>Appendix — Bitbucket endpoints called</h2><pre>" + _e("\n".join(f"{c['status']}  {c['url']}" for c in r["api_calls"])) + "</pre>")
    if ex.get("llm_error"):
        a(f"<p class='meta'><i>LLM explanation failed, offline explanation used: {_e(ex['llm_error'])}</i></p>")
    a("</main></body></html>")
    return "".join(h)


def _md_inline(s: str) -> str:
    """Escape, then turn `code` spans into <code>."""
    parts = _e(s).split("`")
    return "".join(f"<code>{p}</code>" if i % 2 else p for i, p in enumerate(parts))
