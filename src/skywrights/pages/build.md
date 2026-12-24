---
type: Prompt
title: Build the approved plan
description: When the plan is approved
not_for: work without an approved plan, unless plan:skip allows it. Use plan
index start: starting to code; uncommitted changes, someone's
index reuse: dependency, adding; new package or dependency; duplicate code; library, adding; package, adding; reusing > code
index test-first: test > writing
index stay-in-plan: extra file; file > not in the plan; file > protected; plan > is wrong or incomplete; refactoring code nearby; scope > staying inside; test > for old behaviour, now wrong
index never-weaken: deleting > a test; error > hiding or swallowing one; lint warning, silencing; loosening a test or limit; skipped or disabled test; swallowed error; test > deleting, skipping or loosening; warning, silencing
index stop: stuck
index finish: done when > proving; finished, saying that you are; proof before you say done
---

**Never make a check pass by weakening it.**

## Before the first edit {#start}
Run `git status`. If there are changes that aren't yours, don't touch, stash or commit them. Ask.
Write down the commit you start from. Run the tests once. If something already fails, open `debug:not-yours`.

## Use what already exists {#reuse}
Look in this order: this repo, the language, a package that's already installed. Only then write it yourself.
A new package needs the person's yes.

## One test for each "Done when" line {#test-first}
Each new test must fail without your change, for the right reason. If they all fail at the same first step, break one behavior at a time and see which test notices.
Run a new test that starts a browser or a server ten times. If it fails or hangs once, it isn't finished.
A line that no test can check: do the steps by hand, and write down what you saw. If you can't do them, say that it's unchecked.

## You need another file, or the plan is wrong {#stay-in-plan}
Change only the files in the plan. If you need another one, or a protected one the plan doesn't name, stop and say which and why. If nobody can answer now, finish only what works without it, and name each "Done when" line that isn't met.
If an old test checks behavior the plan changes, say so before you edit that test. Don't tidy code nearby.

## Never pass a check by weakening it {#never-weaken}
Don't delete, skip or loosen a test. Don't silence a warning, raise a limit or swallow an error. Don't write a special case that only satisfies the test.
If a check is really wrong, stop and show why.

## When to stop, and who to ask {#stop}
- A fix didn't work: `skywrights get debug`
- Unsure how to build it: `architect`. What users expect: `po`. A screen: `designer`
- The goal, the cost or anything outside this repo: the person

## Prove it, then say what you did {#finish}
1. Run the tests, and read all of the output.
2. Commit. In the message, write `Plan: skywrights/plans/NAME.md` on its own line. For a small fix, write in one sentence what it should do.
3. Run `skywrights check` and fix what it finds.

Then say what changed, what you ran and what it showed, what you didn't do or aren't sure about, and any special case you wrote for a test. Never say something passes unless you ran it after your last edit.

**Review passed?** `skywrights get brain/retro`
