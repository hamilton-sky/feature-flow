---
type: Prompt
title: Sky-flows, five flows of agents
description: When you pick which agents work on a job, and in what order
not_for: choosing a design. Use architect
index fix: flow > quick fix; small change, which flow
index unclear: flow > unclear change; where the code does it
index feature: flow > large feature; large feature; consultants; product owner, designer and architect together; story by story
index stuck: flow > stuck bug; bug still there after two fixes
index risky: flow > risky change; two reviewers; stored data, sign-in or money, which flow
---

**Pick the first flow whose "when" fits. Start low, and move up as soon as a condition fails.**
In every flow you write all the code. The others only read and report: `agents:one-writer`.

## 1. Quick fix {#fix}
**When:** it's clear, up to 3 files, nothing protected, and no stored data, sign-in, permissions, money or secrets.
**Flow:** you → `plan:skip` → build → `skywrights check` → a fresh reviewer (`review`).
**Leave it when:** it grows past 3 files or touches any of those. Go to flow 2, 3 or 5.

## 2. Unclear change {#unclear}
**When:** you don't know where or how the code does it now.
**Flow:** up to 3 search helpers (`agents:search`) → you write the plan (`plan`) → the person's yes → you build (`build`) → check → a fresh reviewer.
**Leave it when:** the plan has more than one story or an open question about users, screens or design. Go to flow 3.

## 3. Large feature {#feature}
**When:** more than one story, a new screen, new stored data, or a goal that isn't clear.
**Flow:**
1. You draft the plan (`plan`).
2. For each question still open, one fresh consultant: `po` for what the user should get, `designer` for how a screen looks and what it says, `architect` for how to build it when it's hard to undo. They can run at the same time.
3. You finish the plan with their answers, and list the questions only the person can answer.
4. The person's yes.
5. You build story by story (`build`), with `skywrights check` after each.
6. A fresh reviewer for each story, and one at the end.

**Conditions:** no consultant without an open question, and at most 3. Stored data or security too? Add flow 5's reviewers.

## 4. Stuck bug {#stuck}
**When:** two fixes didn't work (`debug:stop`).
**Flow:** you write down each idea and what you saw → 2 or 3 cause helpers (`agents:causes`) → you pick one → you fix it with a test (`debug:fix`) → check → a fresh reviewer.
**Leave it when:** every cause is ruled out, or the failure moves each time. Then `skywrights get architect`, or ask the person.

## 5. Risky change {#risky}
**When:** stored data, sign-in, permissions, private links, payments, secrets, a new package, or input from outside.
**Flow:**
1. You plan with `plan/migration` or `review/security` open from the start.
2. The person's yes.
3. You build, with a dry run first for stored data, then check.
4. Two reviewers at the same time: a fresh one with `review` and `review/security`, and one from another model (`agents:reviewer`).
5. You fix every blocker and major. The person merges.

**Conditions:** never skip the second reviewer here.

**Hand back:** which flow you used, which helpers you started, and what each one changed in the plan or the code.
