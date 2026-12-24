---
type: Prompt
title: Plan a change
description: Before you change code
not_for: a small fix. Read plan:skip
index skip: plan > skipping; small fix; typo; large feature > planning
index read-first: commands for build and test; guessing > a file name or command
index ask: asking > the person; assumption, writing down an; goal unclear
index parts: plan > what goes in it; scope > setting
index done-when: done when > writing
index risks: done when > questions every plan answers; old page still open; two things at the same time; what counts as one event; editing what was created; grouping or sorting, testing each key
index smallest: change too big; splitting the work; overengineering; refactoring code nearby; two goals in one task
index approval: approval of a plan; plan > waiting for a yes
---

**Don't build anything until the plan is approved.**

## Plan only where it pays {#skip}
A clear fix of up to 3 files needs no plan, unless a file is protected or it touches stored data, sign-in, permissions, money or secrets. Say in one line what you'll change, and do it. If it grows, stop and plan.
More than one story, a new screen or an unclear goal? Plan with consultants: `skywrights get agents/flows:feature`.

## Read first: the code and commands.md {#read-first}
Read the code, `skywrights/commands.md` and the docs. Never guess a file name or command.

## Ask the person, once and all together {#ask}
Ask only what the code and docs can't tell you, in one message, each question with the answer you'd choose.
No answer yet? Write your assumption in the plan, marked.

## The five parts of a plan {#parts}
Save it as `skywrights/plans/NAME.md`:
1. **Goal:** what someone can do afterwards, in a sentence or two.
2. **Done when:** a numbered list. See the next two sections.
3. **Files:** every file you'll change, tests included, each its own bullet: the name in backticks, a colon, and what changes. Name protected files, setup files such as `conftest.py`, and removed tests one by one. If an old test forbids what's asked, say what it will expect instead. A skipped test or silenced warning needs a reason.
4. **Not included:** what you're leaving out.
5. **The way you chose,** one you rejected, and why.

## "Done when" lines a stranger can check {#done-when}
Each line names a command or steps, and what they should show. Include one for something that must still work, and one for an empty or wrong input. "Works well" isn't a line. "Loads 1,000 orders in under 2 seconds" is.

## Questions every plan answers {#risks}
Each one that applies becomes a "Done when" line. The others go under **Not included**, with why.
- **Old page:** someone opens a page, the data changes, then they click.
- **At the same time:** two people or two clicks at once.
- **One event:** what counts as one search, visit or try? A typed letter isn't a search.
- **Edit after create:** can the user keep, change or remove everything create took?
- **Every key:** each grouping, sort or filter has its own test.

## The smallest change that reaches the goal {#smallest}
Two goals need two plans. Don't tidy code nearby. More than ten "Done when" lines? Split it.

## Get the yes, and wait for it {#approval}
Open a pull request with only the plan, starting with the choice that matters most to the person. Their merge is the yes. Never merge or approve it yourself.
Silence isn't a yes. If the plan has to change, ask again.

**Stored data changes too?** `skywrights get plan/migration`
**Sign-in, permissions, private links, payments or input from outside?** Read `skywrights get review/security` now.
**Hand back:** where the plan is, the goal in one sentence, and your assumptions.
