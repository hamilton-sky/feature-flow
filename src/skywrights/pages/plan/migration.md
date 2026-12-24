---
type: Prompt
title: Plan a change to stored data
description: When the change touches a database, stored data or a file format
not_for: test data or a cache you can throw away. Use plan
index: database change; schema change; type of a column, changing the
index old-data: cached or exported copies of data; column, changing or renaming; counting old rows; invalid old data; personal data; rows that don't fit
index safe-steps: backfill; batches, working in; dry run; migration > running it twice; rerunning a script; script > for stored data; script > stopped halfway
index order: backward compatibility; column > dropping or removing; column, changing or renaming; old version still running; downtime, releasing without; expand and contract; field, renaming a; migration > order of the release
index files: file > format, changing; old app version on phones; settings file > changing
index undo: backup; deleting > data; hard to undo; losing data; migration > undoing; point of no return; restoring a backup; rollback; undo a data change
index proof: migration > proving it worked
---

**Never run it on real data yourself, and never remove old data in the same release that stops using it.** The person starts both.

These parts go into your plan, next to the usual five.
Do you only add something empty, such as a new table or an optional column? Then three things are enough: what starts it, that the old code still runs on the same data, and the way back.

## What is stored today, and the rows that won't fit {#old-data}
Look at the real data before you design, with a query that only reads. If you can't reach it, ask the person to run the query.
Count all the rows, then count the odd ones: empty, duplicate, wrong type, too long, unknown value.
Say what happens to each odd kind. Don't guess a value and don't drop a row. Leave it as it is, list it, and let the person decide.
Real rows can hold personal data. The person makes the copy. Ask for counts and kinds, not values, and list odd rows by ID only. Never put real rows in the repo, the plan, a test or the chat.
Look for other copies: caches, exports, search indexes, and older versions of the app on people's phones.

## A script that can run twice, with a dry run first {#safe-steps}
Keep the script in the repo. Don't type changes by hand.
- By default it's a dry run: it prints what it would change and changes nothing.
- A second run changes nothing. If it stops halfway, running it again finishes the job.
- It works in small batches, so a big table doesn't block the app. Changing the table itself can block it too: set a short lock timeout, and build indexes without blocking writes.
- It prints four counts: changed, already done, left alone, failed. Together they equal the total.

Say in the plan what starts the script. If the deploy runs new migration files by itself, merging starts it. Tell the person before they merge.

## The order: add, copy, switch, remove {#order}
While you release, old and new code run at the same time. So every step must work with the code before it and the code after it.
1. Add the new shape beside the old one. Make it optional or give it a default, or the old code can't save.
2. Release code that writes both and still reads the old one. Wait until no old code is running.
3. Run the script to fill in the old rows. It fills only what is still empty, so it can't overwrite a newer value.
4. Compare the values, not only the counts: a query for rows where old and new disagree finds 0. Then release code that reads the new one.
5. Make the old one optional. Then release code that stops writing it.
6. In a later release, when nothing reads or writes it, remove it.

Each release has its own plan and pull request.

If the app can stop for a few minutes, or nobody uses it yet, one step may be enough. Say so in the plan, and still do the dry run and the backup.

## Files on someone's own computer or phone {#files}
Nobody can start a script there, so the app converts the file when it opens it.
- Write a version number in the file. Read every older version that people may still have.
- Keep a copy of the old file. Write the new one under another name, then rename it.
- A file from a newer version: say so, and don't change it.
- Test with one real file of each older version.

## The way back, and what can't be undone {#undo}
Write the way back for each step before you run the first one.
Make a backup and restore it once, somewhere safe.
Mark the point of no return. It's usually the release that stops writing the old one, because from then on going back shows old values. It comes earlier if the new shape holds something the old one can't. That step needs its own yes from the person.

## "Done when" lines for a migration {#proof}
Copy these into the plan and fill in the numbers:
1. The dry run on a copy of the real data says: N to change, M left alone, and the total is right.
2. On the copy, a second run changes 0, and old and new disagree in 0 rows.
3. A test covers one row of each odd kind.
4. The old code still works after steps 1 to 3, and the new code works with a row that was left alone.
5. The way back was tried on the copy, and the old counts came back.

**After the release, not part of the review:** the person does a dry run on the real data, then the real run. The counts match, apart from rows added in between.

**Stop and ask** when the counts don't add up, when you find an odd kind that isn't in the plan, or before the point of no return.
**Hand back:** the counts, the list of rows left alone, the point of no return, and who has to start each step.
