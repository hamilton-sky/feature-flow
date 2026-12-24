---
type: Prompt
title: Look back on a finished change
description: When the review passed, or when you stopped a change: what you learned, and how it went
not_for: work that is still going. Finish it, or stop it, first
index when: retro; looking back; change finished; hand back, before you
index lessons: lesson learned > where it goes; book, improving the; proposal for the book; surprise during the work
index eval: eval file; measuring a change; tokens and time, recording; evals folder
index read: evals > reading them; is the brain worth it; is the book worth it
---

**Two minutes, three questions, one file. Not a diary.**

## When {#when}
After the review passed, before you hand back. Also when you stopped a change, because that teaches the most.

## Three questions, and where each answer goes {#lessons}
1. What surprised you?
2. What cost the most time?
3. What would have saved it?

Put each answer in one place:
- **True only for this repo:** a brain page (`skywrights get brain:write`), in the same pull request.
- **True for every repo:** a change to the book. Open an issue at https://github.com/hamilton-sky/skywrights/issues with the page, the line you'd change, and what happened. Don't edit the book in your repo.
- **True for nobody else:** leave it out.

## One eval file for each change {#eval}
Write `skywrights/evals/DATE-NAME.json`, where NAME is the plan's name, or a short name for a small fix:

```
{
  "task": "zero-results",
  "date": "2026-12-24",
  "agent": "claude-opus-5-6",
  "plan": "skywrights/plans/zero-results.md",
  "minutes": 23,
  "tokens": 599000,
  "sent_back": 0,
  "review": {"blocker": 0, "major": 1, "minor": 2},
  "book": ["plan", "debug"],
  "brain": ["skywrights/brain/gotchas/browser-tests-hang.md"],
  "lessons": ["skywrights/brain/decisions/old-admin-page.md"]
}
```

- `sent_back`: how often the check or the reviewer sent the work back.
- `book` and `brain`: the pages you opened. `lessons`: the pages you wrote or changed.
- A number you don't know is `null`. Never guess one.

One file for each change, so two pull requests never change the same file.

## Reading them later {#read}
After about ten files, a person can see whether changes that opened the brain were sent back less, and which pages were never opened. A page nobody opens in ten changes is a candidate to delete.
