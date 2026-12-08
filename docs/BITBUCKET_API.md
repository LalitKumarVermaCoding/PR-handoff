# What the Bitbucket Data Center REST API offers for a PR

All read-only `GET`s. Base: `{host}[/context]/rest/api/latest/projects/{KEY}/repos/{repo}`
(`latest` = `1.0`). Personal repos use project key `~USERNAME`.
Auth: `Authorization: Bearer <HTTP access token>` (or basic auth). Paged responses return
`values`, `isLastPage`, `nextPageStart` — pass `start` and `limit`.

Run **Bitbucket API → Probe** in the app to see which of these your server version answers.

| Endpoint | Gives you | Used |
|---|---|:-:|
| `/pull-requests/{id}` | title, description, state, author, reviewers + status, `fromRef`/`toRef` with `latestCommit`, `version` | ✓ |
| `/pull-requests/{id}/changes` | changed files: `path`, `srcPath` (renames), `type` ADD/MODIFY/DELETE/MOVE/COPY; on 7.x+ a per-file `conflict` `{ourChange, theirChange}` | ✓ |
| `/pull-requests/{id}/diff/{path}` | structured diff: `diffs[].hunks[].segments[]` (ADDED/REMOVED/CONTEXT) → `lines[]` with `source`/`destination` line numbers; params `contextLines`, `srcPath`, `whitespace`; response also has `fromHash`/`toHash` | ✓ |
| `/pull-requests/{id}.diff` / `.patch` | whole PR as plain unified diff / format-patch (newer versions) | |
| `/pull-requests/{id}/merge` | dry-run merge: `canMerge`, `conflicted`, `outcome` CLEAN/CONFLICTED, `vetoes` (approvals, builds, tasks) | ✓ |
| `/pull-requests/{id}/merge-base` | common-ancestor commit (newer versions) | ✓ |
| `/pull-requests/{id}/commits` | PR commits: message, author, `parents` | ✓ |
| `/pull-requests/{id}/activities` | comments with file/line anchors, approvals, rescopes | ✓ |
| `/pull-requests/{id}/participants` | reviewers/participants and approval state | |
| `/pull-requests/{id}/blocker-comments` | open tasks (7.2+) | |
| `/raw/{path}?at={commit}` | raw file content at any commit | ✓ |
| `/browse/{path}?at={commit}` | file content as JSON lines (fallback) | ✓ |
| `/compare/changes` · `/compare/diff` `?from=&to=` | files / diff between any two refs | |
| `/commits/{id}/diff` | diff of one commit | |
| `/rest/build-status/1.0/commits/{id}` | CI results for the PR head | |
| `/rest/api/latest/application-properties` | server version | ✓ |

## Conflicts — important version difference

* **6.x and earlier**: PR diff was 3-way; conflicting lines came back in the diff with
  `conflictMarker` = `OURS` / `THEIRS` / `MARKER`. The tool still reads these.
* **7.0+ (all current Data Center)**: PR diff is 2-way (PR head vs common ancestor) and
  **line-level conflict markers were removed**. You only get file-level conflict info
  (`changes[].conflict`) and `merge.conflicted`.

So to show *what is being replaced with what*, the tool fetches three versions of each
conflicted file with `/raw` — **base** (merge base), **target** (`toRef.latestCommit`) and
**PR** (`fromRef.latestCommit`) — and runs its own diff3 merge. Each conflict region shows
base → what the target branch has now → what the PR wants, plus a merged file with
`<<<<<<< / ||||||| / ======= / >>>>>>>` markers. If the server gives no file-level flags
but `merge.conflicted` is true, every modified file is checked this way.

Merge base lookup order: `/merge-base` → `fromHash` of the PR diff → parent of the oldest PR commit.
