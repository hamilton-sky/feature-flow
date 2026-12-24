---
type: Prompt
title: Find out why something fails
description: When a fix didn't work, or you don't know why something fails
not_for: a new feature that isn't built yet. Use plan
index reproduce: bug > can't make it happen; crash; error > you don't understand; failure > first steps; test > fails
index sometimes: CI fails but it works here; environment variable, missing; failure > only in CI; failure > only sometimes; flaky test; intermittent failure; retry, adding a; time zone; timeout; works on my machine
index not-yours: failure > before your change; main branch already red; unrelated failure
index cause: bug > finding the cause; root cause; wrong value
index fix: bug > fixing; regression test
index stop: failure > after two fixes; failure > moves somewhere else; stuck; tried twice already
---

**Don't change code until you can say why it fails.**

## Make it fail again {#reproduce}
Run the exact command that failed and read the whole output, from the first error. Then find the smallest case that still fails.
If you can't make it fail, say so and don't change code.

## It fails only sometimes, or only in CI {#sometimes}
Run it at least five times and count.
- **Only sometimes:** look for a fixed wait, a shared file or port, the order of the tests, the clock, or two things running at once.
- **Only in CI:** compare the versions, the environment variables, the time zone, upper and lower case in file names, and files that exist only on your machine.

A retry or a longer wait hides the cause. Wait for the thing you need instead.

## It was failing before you came {#not-yours}
Prove it: run the same test on the commit you started from, in a separate folder (`git worktree add`). Set it up like your own folder first, and check that the message is the same.
If it fails there too, it isn't yours. Don't fix it, skip it or delete it in this change. Finish your own work, then report the test and the commit. The check will still be red, so the person decides what comes first.

## Find the cause, one idea at a time {#cause}
Look at your own change first: `git diff` from where you started. Search the brain's pitfalls: `skywrights search` with 1 to 3 words. Then find similar code that works and list the differences.
Say what you think the cause is, and what you'd see if you're right. Test that one idea. Undo it if it didn't help.

## Fix the cause, and keep it fixed {#fix}
Add a test that fails because of the cause. Fix the cause, not the place where it shows. Run the first command again, then `skywrights check`. If it failed one time in N, run it 5 × N times.
Did the cause take more than one try to find? Write it down: `skywrights get brain:write`.

## After two failed fixes, stop {#stop}
Count from the moment you opened this page. After two fixes that don't work, stop. Write down each idea, what you changed and what you saw. Undo what didn't help.
If the failure moves somewhere else each time, the design is the problem: `skywrights get architect`. Otherwise start cause helpers (`agents:causes`), or ask the person.

**Hand back:** the cause in one sentence, the test that proves it, and what you ran.
