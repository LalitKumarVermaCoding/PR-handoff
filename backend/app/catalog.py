"""What the Bitbucket Data Center REST API offers for a pull request (read-only).

`used=True` means this tool calls it. The /api/probe route hits each endpoint
against a real PR so you can see what your server version supports.
Paths are relative to {base}/rest/api/latest/projects/{key}/repos/{repo}
unless they start with /rest.
"""

ENDPOINTS = [
    {"group": "Pull request", "path": "/pull-requests/{id}", "used": True,
     "what": "Title, description, state, author, reviewers (+approval status), fromRef/toRef with latestCommit, version, dates."},
    {"group": "Pull request", "path": "/pull-requests/{id}/changes", "used": True,
     "what": "Changed files (paged): path, srcPath for renames, type ADD/MODIFY/DELETE/MOVE/COPY, and per-file `conflict` {ourChange, theirChange} on 7.x+."},
    {"group": "Pull request", "path": "/pull-requests/{id}/diff/{path}", "used": True,
     "what": "Structured diff for one file: hunks → segments (ADDED/REMOVED/CONTEXT) → lines with source/destination numbers. Params: contextLines, srcPath, whitespace, withComments. On 6.x lines may carry conflictMarker OURS/THEIRS/MARKER."},
    {"group": "Pull request", "path": "/pull-requests/{id}.diff", "used": False,
     "what": "Whole PR as plain-text unified diff (newer versions). Handy for piping into other tools."},
    {"group": "Pull request", "path": "/pull-requests/{id}.patch", "used": False,
     "what": "PR as git format-patch text (newer versions)."},
    {"group": "Pull request", "path": "/pull-requests/{id}/merge", "used": True,
     "what": "Dry-run merge check (GET): canMerge, conflicted, outcome CLEAN/CONFLICTED/UNKNOWN, vetoes from merge checks (approvals, builds, tasks)."},
    {"group": "Pull request", "path": "/pull-requests/{id}/merge-base", "used": True,
     "what": "Common ancestor commit of source and target (newer versions). Used as the 'base' for 3-way conflict analysis."},
    {"group": "Pull request", "path": "/pull-requests/{id}/commits", "used": True,
     "what": "Commits in the PR (paged): id, message, author, timestamps, parents."},
    {"group": "Pull request", "path": "/pull-requests/{id}/activities", "used": True,
     "what": "Timeline: comments (with file/line anchors), approvals, rescopes, merges."},
    {"group": "Pull request", "path": "/pull-requests/{id}/blocker-comments", "used": False,
     "what": "Open tasks / blocker comments (7.2+)."},
    {"group": "Pull request", "path": "/pull-requests/{id}/participants", "used": False,
     "what": "Participants and reviewers with role and approval status."},
    {"group": "Pull request", "path": "/rest/git/latest/projects/{key}/repos/{repo}/pull-requests/{id}/rebase", "used": False,
     "what": "Whether the PR can be rebased onto the target (git REST plugin)."},
    {"group": "Repository", "path": "/raw/{path}?at={commit}", "used": True,
     "what": "Raw file content at any commit — used to fetch base / target / PR versions of files."},
    {"group": "Repository", "path": "/browse/{path}?at={commit}", "used": True,
     "what": "File content as JSON lines (paged). Fallback when /raw is blocked."},
    {"group": "Repository", "path": "/compare/changes?from=&to=", "used": False,
     "what": "Changed files between any two refs/commits."},
    {"group": "Repository", "path": "/compare/diff?from=&to=", "used": False,
     "what": "Structured diff between any two refs/commits."},
    {"group": "Repository", "path": "/commits/{commitId}/diff", "used": False,
     "what": "Diff for a single commit."},
    {"group": "Repository", "path": "/commits?since=&until=", "used": False,
     "what": "Commit range between two refs."},
    {"group": "Builds", "path": "/rest/build-status/1.0/commits/{commitId}", "used": False,
     "what": "CI build results reported against the PR head commit."},
    {"group": "Server", "path": "/rest/api/latest/application-properties", "used": True,
     "what": "Bitbucket version and build number (decides which features exist)."},
]
