---
description: Team sync ritual – freeze, push my branch, then read what the others did
---

Run the team sync ritual from AGENTS.md section 4. Work through these steps in order and keep the user
informed in short lines.

1. **Check where I am.** Show the current branch and `git status`. If I am on `main`, stop and ask which
   branch to use.
2. **Freeze.** Run the tests of my module if they exist. If something is broken, tell me and ask whether to
   fix it, stub it, or push anyway.
3. **Status file.** Update `docs/status/<my-first-name>.md` (ask my name if unknown) with: done since last
   sync, in progress, blocked, what I need from others, contract changes I want. Keep it under 15 lines.
4. **Commit and push.** Show the list of changed files and a proposed commit message. **Wait for my OK**,
   then commit and push my branch. Check that I only touched my own folders (AGENTS.md section 2); warn me
   if not. Never touch `main` directly.
5. **Read the others.** `git fetch --all`. Read `.git/last-sync` if it exists (hash of `origin/main` at the
   previous sync); otherwise look at the last 3 hours. Summarise new commits on `origin/main` and on the
   other remote branches, read every `docs/status/*.md`, and check whether `contracts/` changed.
6. **Update my branch.** Propose `git merge origin/main` into my branch; do it after my OK and resolve
   conflicts only in my own folders (ask me about anything else).
7. **Report.** In at most 10 lines: what each teammate did, what affects my module, contract changes,
   anything someone is waiting on from me. Then write the current `origin/main` hash to `.git/last-sync`.
