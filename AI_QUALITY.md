# AutoGuard development quality guide

This file tells coding assistants which local writing, design and code-review tools to use when updating AutoGuard. You do not need to run these commands to use AutoGuard. Keep this file with the source project so future assistants can follow the same checks.

These checks review source files during development. They do not run inside AutoGuard, connect to MT5 or place trades. Scanner findings need source review before any fix; a score alone does not establish a bug.

Assistants: follow the user's request and the project's `AGENTS.md`; apply the tools below where relevant. This guide does not replace AutoGuard's trading requirements.

## Installed tools

The personal Codex folder on this PC is `C:/Users/Mark Benjie/.codex`. Paths below are relative to that folder.

| Task | Read first |
| --- | --- |
| Writing and documentation | `skills/no-ai-slop/SKILL.md` |
| Frontend art direction and visual checks | `skills/taste-skill/SKILL.md` |
| Product UX, interface refinement and design review | `skills/impeccable/SKILL.md` |
| Structural code review | `skills/slop-detector/SKILL.md` |

Use plain, specific prose. Preserve the user's meaning and voice. For UI work, preserve the existing brand and behavior unless a redesign is requested, and inspect the rendered result. Read both design skills when both apply; resolve conflicting style defaults using the brief and project conventions.

## Code checks

For supported code changes, use the project runner on the changed files or the smallest useful folder. Run these examples from the AutoGuard project folder:

```powershell
python tools/quality_check.py src/tracker/live_replay.py
python tools/quality_check.py src/tracker/dashboard/sizing.js
python tools/quality_check.py src/tracker
```

From another folder, use the script's quoted absolute path. Targets still resolve relative to the AutoGuard project root:

```powershell
python "C:/Users/Mark Benjie/Downloads/v1 autoguard/tools/quality_check.py" src/tracker/live_replay.py
```

With no target, the runner scans `src`. Reports and stderr logs go to a unique
`build-output/quality/<UTC timestamp>/` directory. Read `summary.json` and the raw
reports. Exit 0 means both scanners produced reports with measured files; it does
not mean there are no findings. Exit 2 means a tool failed or a target was
unsupported/unmeasured. Invalid arguments also exit 2. Skipped optional engines
remain visible in each report and the summary even when the exit is 0.
aislop exit 1 with a valid scan report means its findings failed its policy;
the runner preserves that exit code and sets `policy_failed`, separately from
a tool execution error. Review the findings before acting on them.

The runner discovers tools under `%USERPROFILE%/.codex/tools/quality`; use
`--tool-root <folder>` for another installation. It requires Python 3.10+ and Node
compatible with the installed aislop (currently Node 20+). It installs nothing,
does not invoke repair agents or hooks, and disables both tools' telemetry.
Missing tool installations are reported as errors, not passing checks.

### Why the raw commands failed

- aislop 0.20.0 accepts a directory, not a file. The runner scans the project root
  with an exact `--include` path so a single-file check retains project context.
- slop-detector 3.13.0 opens a cache under the user profile by default; Codex's
  project sandbox denies that write. `.slopconfig.yaml` disables that cache and
  the runner uses `scan --read-only --no-history` to avoid history/impact writes.
- Upstream `review <file>` scans the entire parent folder. This downloaded project
  also has no Git history, so introduced/inherited labels cannot establish what
  changed. The runner uses exact file scans or explicitly requested folder scans
  and makes no Git attribution claim. Do not initialize Git merely for a score.

`.aislopignore` and `.slopconfig.yaml` exclude runtime account data, generated
output and bundled libraries. Direct requests for those paths are rejected.
The default slop directory scan excludes tests; explicit test targets enable its
test scanning. Python and dashboard JavaScript have deterministic coverage;
JavaScript may use the documented regex fallback if tree-sitter is unavailable.
aislop can also check C# heuristically; slop-detector has no C# analyzer.
Neither tool establishes MQL5, PowerShell, batch, HTML, CSS or Apps Script
correctness. Use manual review and the appropriate compiler/project checks.
Missing Ruff means aislop's Python format/lint engines are skipped; its other
engines and slop-detector still run. Optional ML without a configured model is
unavailable, not a passing ML check. Do not install dependencies to hide these
limitations as a side effect of a normal task.

Verify the integration with `python -m unittest discover -s tests -p test_quality_check.py`.
These tools are development checks. They do not belong in the trading runtime or
AutoGuard delivery ZIP; no launcher/EA rebuild is required for this integration.

Verified on 2 November 2026: eight integration tests passed; both scanners
produced reports for Python files, a Python folder and dashboard JavaScript.
JavaScript used tree-sitter AST mode in this installation. C# produced an aislop
report while slop-detector was explicitly unsupported. MQL5 reported no measured
coverage. The JavaScript `AutoGuardUI` undefined-name finding was checked against
`dashboard/ui-refresh.js` and its load in `index.html`: it is an existing shared
browser global, so that diagnostic alone does not establish a runtime defect.
Remaining optional gaps are Ruff and a configured ML model. Scanner stderr also
contains a nonfatal Python location warning on this machine; inspect the exit
code and JSON rather than treating that warning as the scan result.
The runner's remaining heuristic findings concern optional JSON-field defaults
and the branching report classifier (complexity 11). These were reviewed against
the source; retain the explicit error/coverage handling rather than removing it
to improve a score.

Check findings against the source before changing code. Remove confirmed dead code, unused imports, redundant logic, placeholders and stale comments within the task's scope. Preserve required behavior and run the project's relevant tests or build checks. Report unsupported languages, unavailable tools and checks that failed.

Keep dependencies, generated files and unrelated cleanup outside the change. Do not delete code to satisfy a heuristic score, install hooks, launch repair agents or upload private code without task authorization. Claim only checks actually performed.

## Keep the handoff clean

Keep one current statement of each rule. Remove repetition, obsolete instructions and filler when updating guidance; preserve active requirements. Finish with what changed, what was verified and any unresolved issue.
