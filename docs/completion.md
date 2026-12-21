# When Feature Flow can report success

Interactive and CI/CD runs use the same engineering and verification rules. Interactive execution can explain a decision and request approval. CI/CD returns a structured status and preserves progress. Follow the status and exit code in [the CI guide](ci.md). A zero exit from a project command alone cannot establish that a required test ran.

![Request, planning and verification paths](diagrams/delivery.svg)

[Edit the delivery diagram](diagrams/delivery.dot)

## Which decisions are independent?

| Decision | Responsibility |
|---|---|
| Scope, commands and acceptance criteria | The repository and approved request define the work and the runnable checks. |
| Route and review obligations | Assessment chooses direct work, diagnosis, planning or discovery. Discovery can raise risk. It preserves obligations established earlier. Renew review and approval if an assessment requires a stronger plan. |
| Profile and mode | A mode selects defaults. Older profiles remain supported presets. The ticket level can require additional scrutiny after the diff is known. |
| Cadence and scheduling | Serial, batch and lane execution distribute work. The effective gate cadence determines when to verify. It cannot erase a required ticket check. |
| Agent and provider | The engine names the role. The [launcher](model-routing.md) resolves a model and interprets its response. |

Use [PROCEED, INFORM, ASK, DEFER and BLOCK](routing.md) for engineering decisions. Reuse existing code and tests where possible. Explain significant in-scope refactors, record optional debt as a follow-up and obtain approval for contract changes or expanded scope. CI must stop on a mandatory question or missing prerequisite.

Resume, `doctor` and `reset` are engine commands: the lean engine and the full install read and write the same `.feature-flow/state/` files, so a run can be resumed with either (an engine run lays out its runner under `$FEATURE_FLOW_HOME/engine/`, which the trust check pins like any other). The [integration contract](integration-contract.md) has the exit codes.

## What happens on resume?

![Resume and verification outcomes](diagrams/resume.svg)

[Edit the resume diagram](diagrams/resume.dot)

- A ticket status records progress. A new digest-approved run requires conductor evidence for each completed ticket. A legacy stand-alone run can retain unchanged historical tickets already complete at its original baseline. Newly resolved tickets must have passed through the conductor. Reopen a ticket that was marked complete manually.
- Ticket checks follow the effective gate cadence, including when an older workflow omits checks that its default cadence would have deferred. Earlier ticket behavior is rechecked on the integrated revision when later work changes it. A deferred review remains due until it passes. Story review stays at the story boundary.
- Reuse of a full gate requires matching clean revision and inputs. Inputs include the effective commands, relevant path selection, a digest of the inherited environment excluding transient session values, and a bounded fingerprint of ignored files. When local inputs exceed the cache budget the engine verifies again. External services cannot be fingerprinted from Git.
- Configured acceptance runs again at the completion boundary. A timeout, startup error, malformed result or missing execution evidence stops the run. A confirmed product assertion can justify a correction. See the [verification contract](verification-contract.md).
- Retries within the same approved ticket keep its original limits. An exact approval excludes adding tickets, including acceptance and feature-review fixes. Review a revised plan before starting new work. Stand-alone conductor workflows without an exact approval can still create bounded fix tickets under their existing rules.
- For automatic CI evaluation, read the path in the result's `eval` field. The output lives under `.feature-flow/state/eval/<feature>/`. Explicit manual evaluation still uses the plan folder unless overridden.

## Protecting local work

Reset checks selected ticket files for uncommitted changes before rewriting them. Reset also refuses tickets marked assume-unchanged or skip-worktree. It preserves the approval binding and mandatory engineering decisions. Cleanup only removes recognized, feature-owned brainstorm files. Preview it without `--yes`.

Reviewers cannot read a builder's Answer. A mandatory Done when condition must be independently observable through an approved check or accessible result. The engine rejects explicit Answer-only requirements before building. Review equivalent wording during plan review too.

A successful historical test-first proof records the exact test commit, tested revision and proof inputs. Reopening after a merge can reuse that red result only when its history and test entries still match. A fresh green command is required. Unknown checkpoint attribution stops the run without reopening an unrelated ticket. Retained review findings include the reviewed revision and survive a reset.

Unattended runs through `feature-flow run --ci` use one lane. In manual parallel runs, reset identifies ignored paths separately. Ignored files can include private user data. Preserve them outside the lane before retrying cleanup.

Keep the entire `.feature-flow/state/` directory private. It can contain raw local diagnostics, prompts and resume credentials. Share the result or retrospective after checking its contents. Masking recognizes common token formats and credential assignments. It cannot identify every project-specific secret or sanitize arbitrary agent commits.

To render the editable sources, run `dot -Tsvg docs/diagrams/delivery.dot -o docs/diagrams/delivery.svg` and repeat with `resume`.
