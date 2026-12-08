"""Turn Bitbucket diff JSON into something a reviewer can read:
hunks, +/- stats, "X was replaced with Y" pairs, touched symbols, and a 3-way
conflict breakdown (base vs target branch vs PR branch).
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

# --------------------------------------------------------------------------- diff parsing

_SEG_TYPE = {"ADDED": "added", "REMOVED": "removed", "CONTEXT": "context"}


def parse_bitbucket_diff(diff_json: dict | None) -> dict[str, Any]:
    """Normalise a Bitbucket `diffs[0]` payload into hunks of typed lines."""
    out: dict[str, Any] = {"hunks": [], "binary": False, "truncated": False, "added": 0, "removed": 0, "conflict_lines": []}
    if not diff_json:
        return out
    diffs = diff_json.get("diffs") or []
    if not diffs:
        return out
    d = diffs[0]
    out["binary"] = bool(d.get("binary"))
    out["truncated"] = bool(d.get("truncated") or diff_json.get("truncated"))
    for h in d.get("hunks") or []:
        hunk = {
            "old_start": h.get("sourceLine", 0),
            "old_span": h.get("sourceSpan", 0),
            "new_start": h.get("destinationLine", 0),
            "new_span": h.get("destinationSpan", 0),
            "context": h.get("context", ""),
            "lines": [],
        }
        for seg in h.get("segments") or []:
            kind = _SEG_TYPE.get(seg.get("type", "CONTEXT"), "context")
            for ln in seg.get("lines") or []:
                line = {
                    "type": kind,
                    "old": ln.get("source") if kind != "added" else None,
                    "new": ln.get("destination") if kind != "removed" else None,
                    "text": ln.get("line", ""),
                }
                if ln.get("conflictMarker"):  # Bitbucket Server 6.x 3-way diff only
                    line["conflict"] = ln["conflictMarker"]
                    out["conflict_lines"].append(line)
                hunk["lines"].append(line)
                if kind == "added":
                    out["added"] += 1
                elif kind == "removed":
                    out["removed"] += 1
        out["hunks"].append(hunk)
    return out


def to_unified(path_old: str | None, path_new: str | None, hunks: list[dict]) -> str:
    """Render parsed hunks back to a classic unified diff (for the handoff doc)."""
    lines = [f"--- {'a/' + path_old if path_old else '/dev/null'}", f"+++ {'b/' + path_new if path_new else '/dev/null'}"]
    for h in hunks:
        lines.append(f"@@ -{h['old_start']},{h['old_span']} +{h['new_start']},{h['new_span']} @@ {h.get('context') or ''}".rstrip())
        for ln in h["lines"]:
            prefix = {"added": "+", "removed": "-"}.get(ln["type"], " ")
            lines.append(prefix + ln["text"])
    return "\n".join(lines)


def diff_from_texts(old: str | None, new: str | None, context: int = 3) -> list[dict]:
    """Build hunks locally (used when Bitbucket's diff is missing/truncated, and by the mock server)."""
    a = (old or "").splitlines()
    b = (new or "").splitlines()
    hunks = []
    for group in SequenceMatcher(None, a, b, autojunk=False).get_grouped_opcodes(context):
        i1, i2, j1, j2 = group[0][1], group[-1][2], group[0][3], group[-1][4]
        hunk = {"old_start": i1 + 1, "old_span": i2 - i1, "new_start": j1 + 1, "new_span": j2 - j1, "context": "", "lines": []}
        for tag, a1, a2, b1, b2 in group:
            if tag == "equal":
                for k in range(a2 - a1):
                    hunk["lines"].append({"type": "context", "old": a1 + k + 1, "new": b1 + k + 1, "text": a[a1 + k]})
                continue
            if tag in ("replace", "delete"):
                for k in range(a1, a2):
                    hunk["lines"].append({"type": "removed", "old": k + 1, "new": None, "text": a[k]})
            if tag in ("replace", "insert"):
                for k in range(b1, b2):
                    hunk["lines"].append({"type": "added", "old": None, "new": k + 1, "text": b[k]})
        hunks.append(hunk)
    return hunks


# --------------------------------------------------------------------------- replacements

def find_replacements(hunks: list[dict]) -> list[dict]:
    """Group each run of changed lines into: replaced / added / removed blocks."""
    blocks: list[dict] = []
    for h in hunks:
        removed: list[dict] = []
        added: list[dict] = []

        def flush():
            if not removed and not added:
                return
            kind = "replaced" if removed and added else ("removed" if removed else "added")
            blocks.append(
                {
                    "kind": kind,
                    "old_start": removed[0]["old"] if removed else None,
                    "new_start": added[0]["new"] if added else None,
                    "old_lines": [l["text"] for l in removed],
                    "new_lines": [l["text"] for l in added],
                }
            )
            removed.clear()
            added.clear()

        for ln in h["lines"]:
            if ln["type"] == "removed":
                if added:  # removed after added → new block
                    flush()
                removed.append(ln)
            elif ln["type"] == "added":
                added.append(ln)
            else:
                flush()
        flush()
    return blocks


# --------------------------------------------------------------------------- symbols

_SYMBOL_PATTERNS = [
    re.compile(r"^\s*(?:async\s+)?def\s+(?P<name>[A-Za-z_]\w*)\s*\("),  # python
    re.compile(r"^\s*class\s+(?P<name>[A-Za-z_]\w*)"),  # python/java/ts/kotlin/c#
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(?P<name>[A-Za-z_$][\w$]*)\s*\("),  # js/ts
    re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+(?P<name>[A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"),
    re.compile(r"^\s*(?:export\s+)?(?:interface|type|enum)\s+(?P<name>[A-Za-z_$][\w$]*)"),
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?(?P<name>[A-Za-z_]\w*)\s*\("),  # go
    re.compile(r"^\s*(?:fun|fn)\s+(?:<[^>]*>\s*)?(?P<name>[A-Za-z_]\w*)\s*[(<]"),  # kotlin/rust
    re.compile(
        r"^\s*(?:@\w+\s+)*(?:(?:public|private|protected|internal|static|final|abstract|override|virtual|synchronized|async)\s+)+"
        r"(?:[\w<>\[\],.?]+\s+)?(?P<name>[A-Za-z_]\w*)\s*\([^;]*$"
    ),  # java/c#
    re.compile(r"^\s*create\s+(?:or\s+replace\s+)?(?:table|view|procedure|function|index)\s+(?P<name>[\w.\"`]+)", re.I),  # sql
]
_NOT_SYMBOLS = {"if", "for", "while", "switch", "return", "catch", "new", "else"}


def _symbol(line: str) -> str | None:
    for pat in _SYMBOL_PATTERNS:
        m = pat.match(line)
        if m and m.group("name") not in _NOT_SYMBOLS:
            return m.group("name")
    return None


def touched_symbols(hunks: list[dict]) -> dict[str, list[str]]:
    """Which functions/classes were added, removed or edited (by signature or by enclosing hunk header)."""
    added, removed, edited = set(), set(), set()
    for h in hunks:
        enclosing = _symbol(h.get("context") or "")
        for ln in h["lines"]:
            name = _symbol(ln["text"])
            if ln["type"] == "context":
                if name:
                    enclosing = name  # nearest definition above the next change
                continue
            if name:
                (added if ln["type"] == "added" else removed).add(name)
                if ln["type"] == "added":
                    enclosing = name
            elif ln["text"].strip() and enclosing:
                edited.add(enclosing)
    both = added & removed  # signature changed, same name
    return {
        "added": sorted(added - both),
        "removed": sorted(removed - both),
        "modified": sorted((edited | both) - (added - both) - (removed - both)),
    }


# --------------------------------------------------------------------------- 3-way conflict analysis

def _sync_regions(base: list[str], a: list[str], b: list[str]):
    am = SequenceMatcher(None, base, a, autojunk=False).get_matching_blocks()
    bm = SequenceMatcher(None, base, b, autojunk=False).get_matching_blocks()
    ia = ib = 0
    out = []
    while ia < len(am) and ib < len(bm):
        abase, amatch, alen = am[ia]
        bbase, bmatch, blen = bm[ib]
        lo, hi = max(abase, bbase), min(abase + alen, bbase + blen)
        if lo < hi:
            asub = amatch + (lo - abase)
            bsub = bmatch + (lo - bbase)
            out.append((lo, hi, asub, asub + (hi - lo), bsub, bsub + (hi - lo)))
        if abase + alen < bbase + blen:
            ia += 1
        else:
            ib += 1
    out.append((len(base), len(base), len(a), len(a), len(b), len(b)))
    return out


def three_way(base_text: str | None, target_text: str | None, pr_text: str | None, context: int = 3) -> dict[str, Any]:
    """diff3-style merge of base → target (theirs, already merged) and base → PR (incoming).

    Returns conflict regions (both sides changed the same lines differently) plus
    the regions that merge cleanly, so the reviewer sees exactly what is replaced with what.
    """
    base = (base_text or "").splitlines()
    target = (target_text or "").splitlines()
    pr = (pr_text or "").splitlines()
    conflicts, clean_pr, clean_target, same = [], 0, 0, 0
    iz = ia = ib = 0
    for zmatch, zend, amatch, aend, bmatch, bend in _sync_regions(base, target, pr):
        if amatch - ia or bmatch - ib:
            t_chunk, p_chunk, b_chunk = target[ia:amatch], pr[ib:bmatch], base[iz:zmatch]
            if t_chunk == p_chunk:
                same += 1
            elif t_chunk == b_chunk:
                clean_pr += 1
            elif p_chunk == b_chunk:
                clean_target += 1
            else:
                conflicts.append(
                    {
                        "base_start": iz + 1,
                        "target_start": ia + 1,
                        "pr_start": ib + 1,
                        "base": b_chunk,
                        "target": t_chunk,
                        "pr": p_chunk,
                        "context_before": base[max(0, iz - context):iz],
                        "context_after": base[zmatch:zmatch + context],
                    }
                )
        ia, ib, iz = amatch, bmatch, zmatch
        if zend > zmatch:
            iz, ia, ib = zend, aend, bend
    return {
        "conflicts": conflicts,
        "clean_pr_changes": clean_pr,
        "clean_target_changes": clean_target,
        "identical_changes": same,
    }


def merged_preview(base_text: str, target_text: str, pr_text: str) -> str:
    """Git-style merged file with <<<<<<< markers, so reviewers can see it as git would."""
    base, target, pr = base_text.splitlines(), target_text.splitlines(), pr_text.splitlines()
    out: list[str] = []
    iz = ia = ib = 0
    for zmatch, zend, amatch, aend, bmatch, bend in _sync_regions(base, target, pr):
        t_chunk, p_chunk, b_chunk = target[ia:amatch], pr[ib:bmatch], base[iz:zmatch]
        if t_chunk or p_chunk or b_chunk:
            if t_chunk == p_chunk or p_chunk == b_chunk:
                out.extend(t_chunk)
            elif t_chunk == b_chunk:
                out.extend(p_chunk)
            else:
                out.append("<<<<<<< target branch")
                out.extend(t_chunk)
                out.append("||||||| common ancestor")
                out.extend(b_chunk)
                out.append("=======")
                out.extend(p_chunk)
                out.append(">>>>>>> pull request")
        out.extend(base[zmatch:zend])
        iz, ia, ib = zend, aend, bend
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- misc

_LANG_BY_EXT = {
    "py": "python", "js": "javascript", "jsx": "jsx", "ts": "typescript", "tsx": "tsx", "java": "java",
    "kt": "kotlin", "kts": "kotlin", "go": "go", "rs": "rust", "cs": "csharp", "rb": "ruby", "php": "php",
    "swift": "swift", "m": "objectivec", "scala": "scala", "sql": "sql", "sh": "bash", "yml": "yaml",
    "yaml": "yaml", "json": "json", "xml": "xml", "html": "html", "css": "css", "scss": "scss",
    "md": "markdown", "gradle": "groovy", "groovy": "groovy", "tf": "hcl", "properties": "properties",
    "dart": "dart", "c": "c", "h": "c", "cpp": "cpp", "hpp": "cpp", "vue": "vue",
}


def language_for(path: str) -> str:
    name = path.rsplit("/", 1)[-1].lower()
    if name == "dockerfile":
        return "dockerfile"
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    return _LANG_BY_EXT.get(ext, "")


def file_category(path: str) -> str:
    p = path.lower()
    name = p.rsplit("/", 1)[-1]
    if re.search(r"(^|/)(tests?|__tests__|spec)(/|$)", p) or re.search(r"(test_|_test\.|\.test\.|\.spec\.|tests?\.)", name):
        return "test"
    if name.endswith(".lock") or name in {"package-lock.json", "yarn.lock", "poetry.lock", "pnpm-lock.yaml"}:
        return "lockfile"
    if name.endswith((".md", ".rst", ".txt", ".adoc")) or p.startswith("docs/"):
        return "docs"
    if name.endswith((".yml", ".yaml", ".json", ".toml", ".ini", ".properties", ".env", ".xml", ".cfg", ".conf", ".tf")) or name in {
        "dockerfile", "makefile", "pom.xml", "build.gradle", "package.json", "requirements.txt"
    }:
        return "config"
    return "source"
