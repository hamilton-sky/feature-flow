---
type: Prompt
title: When to start a second agent
description: When one agent alone may miss something, or is stuck
not_for: a clear change you can plan and build alone. Most work needs one agent
index one-writer: helper > editing files; two agents editing the same files; handing off half-done work; builder for each layer; parallel builders
index search: helper > to search the code; code you don't understand; scout; parallel research
index causes: helper > to find a cause; competing causes; fix failed twice
index reviewer: second reviewer; reviewer > from another model; different model; Codex and Claude together
index ask: helper > how to ask; subagent; multi-agent; prompt for a helper
---

**One agent writes the code. Helpers only read and report.**
Every helper costs time and tokens. More agents don't mean better code.

## One writer, always {#one-writer}
Never let two agents edit the same files. Never split one change by layer, such as one agent for the server and one for the screen. Never hand a half-done change to another agent.
Helpers change nothing. You decide, and you write.

## Search before you plan {#search}
You're about to change code you don't understand? Start up to 3 read-only helpers, each with one question, such as "where is X checked?" or "what calls Y?". Each answers with file and line, and nothing else.
Can you answer it with a few searches yourself? Then skip the helpers.

## A fix failed twice {#causes}
After `debug:stop`, start 2 or 3 helpers. Give each a different cause to prove or rule out. Each reports what it ran and what it saw.
You pick the cause, and you fix it.

## A second reviewer from another model {#reviewer}
Finished work always gets a fresh reviewer: `skywrights get review`.
A change that touches stored data, sign-in, permissions or money, or spans many files, also gets a second reviewer from another model: Codex if you are Claude, Claude if you are Codex. Two models together catch more than two reviews by the same model.
No other model to call? Say so when you hand back.

## How to ask a helper {#ask}
Give it the page to read (`skywrights get NAME`), one question, the plan and the files. Leave out your opinion and your guess.
Ask for the answer, the main reason, and what would change its mind. Ask it to change nothing.
Can't start helpers? Do the step yourself, one question at a time, and say so.

**Which agents, in what order?** `skywrights get agents/flows`
