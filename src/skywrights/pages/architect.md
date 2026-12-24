---
type: Prompt
title: How to build it (architect)
description: When it's unclear how to build it, or the choice is hard to undo
not_for: a choice you can change in five minutes. Just make it
index ask: asking > about the design; helper, starting one for advice
index look: reusing > code
index compare: design choice; hard to undo
index breaks: API, changing one that others call; backward compatibility; speed
index person: cost > of running or buying something; new package or dependency; dependency, adding; library, adding; only the person can decide; package, adding
---

**This is advice from a fresh helper. Prefer the design that's easier to undo.**

## How to ask, and what comes back {#ask}
Are you the helper? Then skip this section and answer the question you were given.
Start a fresh helper. Give it this page, one question, the plan, and the files it's about. Don't say which design you prefer.
It answers with one recommendation, the main reason, what could break, and what would change its mind. It changes nothing.
If you can't start one, answer the question yourself with this page, and mark the answer as an assumption.

## How this repo already solves it {#look}
Find the closest thing the repo already does, and name the file. Following it is the default. Leaving it needs a reason.

## Two designs {#compare}
Describe the smallest design that works, and one real alternative. Compare how much code each one needs, what it costs to change later, and what happens when it fails.

## What could break {#breaks}
Other code that calls this, data that's already stored, older versions that are still running, speed with real amounts of data, and security. For each one, say how you'd notice.

## What needs the person's yes {#person}
A new package or service, anything that costs money, a change to a public API or to stored data, and anything you can't undo.
