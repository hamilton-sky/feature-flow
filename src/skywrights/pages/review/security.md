---
type: Prompt
title: Security review
description: When the change touches sign-in, permissions, payments, secrets or input from outside
not_for: a change that takes nothing from outside and reaches no private data. Use review
index inputs: AI output, trusting; path traversal; SSRF; file > uploaded by a user; injection; input from outside; package > safe or not; shell command built from text; SQL injection; XSS
index access: access control; link, private; acting as someone else; CSRF; owner of a record, checking the; admin-only action; debug mode left on; ID of another user; login; password > reset link; permissions; privacy; session; sign-in; someone else's data
index secrets: credentials; encryption; leaked key; log, secret in a; password; password > storing; privacy; secrets; secrets > already committed; settings file, secret in a; token or API key
index limits: abuse of an endpoint; amount sent by the browser; concurrency; cost > that a user can run up; payment counted twice; payments; race condition; rate limit; two things at the same time; webhook
index data-loss: audit trail; bulk delete; deleting > data; half-saved data; losing data
index report: nothing wrong found, saying so
---

**Name every input you checked. "Looks safe" isn't an answer.**

First say who can reach this: anyone, signed-in users, or only the owner on their own computer. Skip a question that can't apply, and say why.
For the others, follow the value through the code to the line that stops it. If there's no such line, it's a problem. Never test against the live system.

## List every input the change adds or touches {#inputs}
Input is anything another person can change: form fields, addresses and IDs in a link, headers, uploaded files, file names, messages from other services, text an AI model returns, and a new package.
For each one, find where it's checked, on the server and not only on the screen.
Then see where it ends up:
- **A database query or shell command:** as a separate value, never joined into the text.
- **A page:** escaped by the framework.
- **A file path:** work out the full path, then check that it's still inside the right folder.
- **An address the server opens:** only hosts on a short list, no redirects, nothing internal.
- **`pickle`, `eval` or `yaml.load`:** never with input from outside.
- **An AI feature:** assume the text gives it orders. What could it do or send?

For a new package: is the name spelled right, is the version fixed, and does the repo really need it?

## Skipping a check, or acting as someone else {#access}
For every new page, route or action:
- What happens without signing in?
- What happens if I change the ID to someone else's? The code must check who owns it, not only that someone is signed in.
- Can a normal user do what only an admin should?
- If the check itself fails or times out, is the answer no?
- Can another website make a signed-in user's browser do this? Changes need the framework's CSRF protection, and never happen on a GET.

A private link is a password. Is its code long and random, does it stop working after use, and does it stay out of logs and of the address the server sees?

Does a new setting open something to everyone: a public folder, a debug mode, a default password?

Sign-in changes: does signing out really end the session, do reset links expire and work only once, and is the number of tries limited?

## Reading or printing a secret {#secrets}
Look for keys, passwords and tokens in the code, the tests, the settings files and the Git history of this change.
Then look at what gets out: logs, error messages, links, and answers that return more fields than the screen needs.
Passwords are stored only with a slow password hash: Argon2id or scrypt, or bcrypt if it's already there. SHA-256 and MD5 are too fast, also from a known library. For a long random code SHA-256 is fine. Don't accept home-made encryption.
If a secret was already committed, deleting the line isn't enough. The old key has to be switched off first, then replaced. Then check whether anyone used it. Tell the person at once, and don't copy the secret into your report.

## Spending money, passing a limit, winning a race {#limits}
- Can someone call this a thousand times? What does each call cost: a message, an email, an AI request?
- Is there a limit on size, number and time?
- Does the price or the amount come from the server, or does the code trust the one the browser sent?
- If two requests arrive together, can both use the last coupon or the same balance? Look for a check and a change that aren't one step.
- If a payment message arrives twice, is it counted once? Is the sender's signature checked?

## Losing or forging data {#data-loss}
- Can one request delete or overwrite more than its own rows?
- If it fails halfway, is anything half-saved?
- Can someone change a record and leave no trace of who did it?
- Does the code trust a file, an update or a message without checking where it came from?

Stored data changes shape? The plan needs `plan/migration`.

## What to write down {#report}
For each way in: the input, the steps to do it, what the attacker gets, the file and line, and what to change.
- **Blocker:** someone can read, change or spend what isn't theirs, or a secret is exposed.
- **Major:** a protection is missing, but you couldn't show a way through.

Then list every input you checked, also when you found nothing, and what you couldn't check. The person needs to see what wasn't covered.
