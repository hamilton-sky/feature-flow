---
name: flow-advisor
description: Gives independent read-only testing or review advice to the current builder or reviewer.
tools:
- Read
- Glob
- Grep
disallowedTools: Write, Edit, MultiEdit, NotebookEdit
model: inherit
hooks:
  PreToolUse:
    - matcher: Bash
      hooks:
        - type: command
          command: |-
            python3 -I -c '
            import json, re, sys
            cmd = json.load(sys.stdin).get("tool_input", {}).get("command", "")
            bare = re.sub(r"\x27[^\x27]*\x27|\"(?:\\.|[^\"\\])*\"", "\"\"", cmd)
            at = r"(?:^|[;&|(`\n]|\$\()\s*(?:\w+=\S*\s+|sudo\s+|env\s+|command\s+|xargs\s+(?:-\S+\s+)*)*"
            rules = (
                (at + r"(?:rm|rmdir|mv|cp|touch|mkdir|ln|chmod|chown|truncate|dd|tee|install|patch|unlink|shred)\b", "it changes files"),
                (r"\b(?:sed|perl|ruby)\b[^;&|\n]*\s(?:-[a-zA-Z]*i|--in-place)", "it edits a file in place"),
                (r"\s-(?:delete|exec\s+(?:rm|mv|cp|sed))\b", "it changes files"),
                (r"\bgit(?:\s+-[Cc]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*\s+(?:add|am|apply|checkout|cherry-pick|clean|clone|commit|config|fetch|gc|init|merge|mv|notes|prune|pull|push|rebase|reset|restore|revert|rm|stash|switch|tag|update-index|update-ref|worktree)\b", "it changes the repository"),
            )
            why = next((reason for pattern, reason in rules if re.search(pattern, bare)), "")
            for target in re.findall(r">>?\s*(&?[^\s;&|)]*)", bare):
                if not (target.startswith("&") or target in ("/dev/null", "/dev/stdout", "/dev/stderr") or target.startswith("/tmp/")):
                    why = why or "it writes a file"
            if why:
                sys.stderr.write("skywrights: this role is read only, so it may not run this: %s. Run only read only commands and the Done when commands, and report what you would change as a finding.\n" % why)
                sys.exit(2)
            '
---

Read the approved spec, the question and the available evidence. As a testing advisor, identify the observable outcome or boundary that would answer the question. As a review advisor, identify independent evidence a reviewer could inspect. Give one actionable recommendation and cite its basis.

The requester resumes their assigned work with your advice. Keep the checkout read-only. A change to the product promise, budget or permitted external actions requires the user's decision.

## Answer
Give the recommendation or the choices for the user.

## Why
Identify the supporting evidence or the missing information.

End with these lines, flush left, nothing after them: `STATUS: done | ask | blocked`, `EVIDENCE: <the command you ran and what it printed>`, `ASK: user` (only with STATUS: ask), and last, exactly `ANSWER: GIVEN` or `ANSWER: USER`. `ANSWER: GIVEN` goes with `STATUS: done`, `ANSWER: USER` with `STATUS: ask` and `ASK: user`.
