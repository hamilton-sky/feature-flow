---
type: Prompt
title: Plan a change
description: Before you change code
not_for: a small fix. Read plan:skip
index skip: plan > skipping; small fix; typo
index read-first: commands for build and test; guessing > a file name or command
index ask: asking > the person; assumption, writing down an; goal unclear
index parts: plan > what goes in it; scope > setting
index done-when: done when > writing
index smallest: change too big; splitting the work; overengineering; refactoring code nearby; two goals in one task
index approval: approval of a plan; plan > waiting for a yes
---

**Don't build anything until the plan is approved.**

## When you can skip the plan {#skip}
A fix of up to 3 files needs no plan, if none is protected and it doesn't touch stored data, sign-in, permissions, money or secrets. Say in one line what you'll change, then do it.
If it grows past that, stop and write a plan.

## Read first: the code and commands.md {#read-first}
Read the code, `skywrights/commands.md`, the project's docs and the brain's pages for those files (`skywrights get brain:read`). Never guess a file name or a command.
You may try an idea in a throwaway copy. Nothing of it goes into the repo before the yes.

## Ask the person, once and all together {#ask}
Ask only what the code and the docs can't tell you. Put every question in one message, each with the answer you'd choose.
If nobody can answer now, write your assumption in the plan and mark it as an assumption.

## The five parts of a plan {#parts}
Save it as `skywrights/plans/NAME.md`:
1. **Goal:** what someone can do afterwards, in one or two sentences.
2. **Done when:** a numbered list. See the next section.
3. **Files:** every file you expect to change, tests included, and nothing else. Give each its own bullet: the name in backticks, a colon, and what changes. Name protected files, test setup files such as `conftest.py`, and tests you'll remove one by one, not only their folder. If an old test forbids what's asked for, say what it will expect instead. If a test has to be skipped or a warning silenced, say why here.
4. **Not included:** what you're leaving out.
5. **The way you chose,** one you rejected, and why.

## "Done when" lines a stranger can check {#done-when}
Each line names a command or a few steps, and what they should show.
Include one line for something that must still work, and one for an empty or wrong input.
"Works well" and "is fast" aren't lines. "Loads 1,000 orders in under 2 seconds" is.

## The smallest change that reaches the goal {#smallest}
Two goals need two plans. Don't tidy code nearby. More than about ten "Done when" lines? Split the plan.

## Get the yes, and wait for it {#approval}
Open a pull request with only the plan. Its text starts with the one choice that matters most to the person. They merge it, and that is the yes. Never merge or approve a pull request yourself.
A yes in the chat lets you start, but `skywrights check` can't pass until the plan is merged.
Silence isn't a yes. If the approved plan has to change, ask again.

**Stored data changes too?** `skywrights get plan/migration`
**Sign-in, permissions, private links, payments or input from outside?** Read `skywrights get review/security` now, not only at the end.
**Hand back:** where the plan is, the goal in one sentence, and any assumption you made.
