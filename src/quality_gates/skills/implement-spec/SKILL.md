---
name: implement-spec
description: "Implement the result of /to-spec and /to-tickets in code."
disable-model-invocation: true
---

You have been provided a spec. This spec should have tickets associated with it, describing how to implement the spec.

The issue tracker should have been provided to you. If not, tell the user to run `/setup-matt-pocock-skills`.

The goal is the entire spec implemented on a single **integration branch**, with every ticket resolved the way the issue tracker closes work.

The tickets are not a list of steps. They are a **task graph** with blocking relationships between them. This means there is always a **frontier** of tickets which are ready to be grabbed.

Communication to and from subagents should be sparse. Communicate primarily through **context pointers**: to the spec, tickets, research notes, and previous commits. Don't duplicate information already available via pointers.

**Implementer subagents** run in the background where possible, within the run's concurrency setting (**Concurrency**, below).

## Steps

1. Read the spec and tickets to understand the task graph.

2. (optional) Use an **exploration subagent** to conduct any exploration required by the tickets - relevant codebase files or external documentation. Ensure the exploration subagent can save files - it should save its markdown notes in a directory outside the repo, accessible by all future subagents. This lets **implementer subagents** focus on implementation rather than exploration.

3. Create the integration branch. If the issue tracker closes work through PRs, or the user asks for one, open a draft PR after the first merge in step 5 (a branch with no commits ahead of main can't open one), marked as closing the spec and tickets.

4. Use **implementer subagents** to implement each ticket, each in its own worktree on its own branch. Each implementer subagent:
   - confirms its worktree is based on its **base branch** (the integration branch, or for a ticket with its own PR the PR's base) before starting, and resets onto it if not;
   - calls the Skill tool with `tdd` to build the ticket;
   - merges its base branch tip into its own branch before reporting done

5. Once an **implementer subagent** completes, merge its work to its base branch with a **merger subagent**. Merge with `gh pr checks <n> --watch --fail-fast && gh pr merge <n> --merge`, so the merge runs only when CI passes, then delete the branch with `git push origin --delete <branch>`: `--delete-branch` fails when the integration branch is checked out in a worktree.

6. If this changes the **frontier** of available tickets, kick off **implementer subagents** to work on the new tickets, as many as the concurrency setting and the parallel rule allow.

7. Once all tickets are complete, call the Skill tool with `review-against-spec` on the integration branch, then with Claude Code's own `code-review`, args `high` and the draft PR's number (or the integration branch when there is no PR). Note the integration branch tip as the **fix base**. Fix all issues raised by both reviews in a single **implementer subagent**, whose brief points at `CODING_STANDARDS.md` rules 11 to 13, as commits after the fix base.

8. **Re-check the fixes.** Call the Skill tool with `code-review`, args `high`, the range `<fix base>..<integration branch tip>`, and every finding from step 7. It checks only the fix commits: that each finding is resolved, and that the fixes brought in no new issue. When it reports a regression the fixes brought in, revert that fix round, file an issue for the finding it chased, and treat the re-check as clean. When every finding it reports is a nit (a naming, wording or style point that changes no behaviour), file the nits as one issue and treat the re-check as clean. When it reports anything else, fix it in one **implementer subagent**, move the fix base to the tip before those fixes, and re-check again. Done when a re-check reports nothing or only nits. After three re-checks that still report something, stop, leave the PR in draft and put the open findings to the builder (`standards` skill, *ask the builder*).

9. Once a re-check comes back clean, mark the draft PR ready for review, if one exists. Otherwise, resolve each ticket the way the issue tracker closes work, and report the integration branch.

10. Clean up all **implementer subagent** worktrees.

## Agents, the module map and shape checks

This section is ours (quality-gates), added after the copied steps above. When a build needs a module map, when tickets may run in parallel, when shape checks run and what they compare: [shaping a build](references/shaping-a-build.md). The concurrency setting, where reviews run and what a hard failure triggers follow.

- **Concurrency.** State the run's setting in your first message: `serial` (one live subagent at a time) unless the kickoff sets `at most N` live subagents. Every spawn obeys it: exploration, implementer, merger, shape check, reviewer and diagnoser subagents. When the setting is full, wait for a running subagent to finish; it is never stopped to make room. Under `serial`, run step 7's review axes one at a time, each in a fresh subagent.
- **Agents.** Spawn each **implementer subagent** as the `implementer` agent. Create its worktree yourself on its base branch before spawning it, for every implementer: a ticket's, a drift fix's and a step 7 or 8 fix's; it checks the base and stops when it is wrong, rather than resetting. It commits without pushing, so the **merger subagent** pushes its branch and opens the PR that step 5 merges with `gh pr create --base <base branch> --head <ticket branch>`: `--base` because `gh pr create` defaults to the default branch, `--head` because the merger does not run from the ticket's worktree. Pass Opus at medium effort to the implementer for the skeleton ticket and for any ticket that changes an interface or the wiring; every other ticket runs on the agent's own model. Shape checks and per-PR reviews use the `reviewer` agent; the reviews in steps 7 and 8 run as written.
- **The map.** When the build needs a map and the spec issue has no `## Module map` comment, stop before step 4. The same holds when the comment exists but the spec issue has no agreeing reply by the reference's rule for the map comment. Tell the user to run `/module-map` and to get the builder's agreement, then to re-cut the tickets with `/to-tickets <spec issue>` so the skeleton ticket comes first. When the user is back with the new set, the orchestrator closes the old tickets as replaced, then resumes from step 1 with the new tickets. A build that needs no map and has none runs one ticket at a time. When an implementer stops because a module it needs is not on the map, pause that ticket and remove its worktree with `git worktree remove --force`, which discards uncommitted work, and its branch; reuse the branch, rebased on its base branch, only when it holds commits the ticket still needs. Then follow the map-change rule in **The parallel rule**, then spawn the ticket again.
- **The parallel rule.** In step 6, start tickets side by side only when the reference's parallel rule holds and the concurrency setting has room for them; otherwise start one once the setting has room. When a ticket changes the map, or is paused for a module the map lacks, have the user run `/module-map` again and wait for the builder to agree the change. Then run the shape check the reference names for a map change before the next ticket starts, a paused ticket spawned again included.
- **Shape checks.** At each point the reference names, start no new ticket and spawn the `reviewer` for a shape check of the integration branch against the map. When it reports drift, one `implementer` fixes it on a branch of its own, merged by step 5; then spawn another shape check. Resume the frontier only when a shape check reports no drift. An own-PR ticket (**Review placement**) gets its shape check in its per-PR `reviewer` rounds, because the `reviewer`'s step 4 compares the branch with the map; a build where every ticket has its own PR is covered that way. Step 7 starts once every ticket is complete and the last shape check has reported no drift.
- **Review placement.** A ticket names its own PR when its brief says it ships as its own pull request, to the default branch or to another base.
  - **Base.** Its worktree is created on that base, its merger opens the PR against it and step 5 merges it there. It is not merged into the integration branch, so steps 7 and 8 do not cover it; tickets merged into the integration branch keep steps 7 and 8. When no ticket is merged into the integration branch, skip steps 3 and 7 to 9, and resolve each ticket when its PR merges. Step 3's first merge is the first merge into the integration branch, and its draft PR closes only tickets merged there.
  - **Dependents.** A ticket that waits on it starts once that PR is merged, on a base that holds the merged work (merge the PR's base into the integration branch first when the dependent is built there).
  - **Rounds.** Before step 5 pushes its branch, spawn a fresh `reviewer` on the local branch, with the ticket's worktree path as the repo path, the PR's base as the fixed point, the ticket's issues as the spec and the round number. Fix each hard finding in one `implementer` subagent as commits after a **fix base** noted at the branch tip, then spawn a fresh `reviewer` for the next round with the earlier findings. In every round, fix or file as an issue each judgement call, with its reason.
  - **Re-checks.** Rounds after the first are re-checks under step 8's rules, with three differences. A regression the fixes brought in is reverted and filed as an issue, and the hard finding the fix chased goes to a new round. A round that reports only judgement calls is clean. After three re-checks that still report a hard finding, pause the ticket (nothing is pushed and its branch stays as it is), let running subagents finish, start nothing that depends on it and put the open findings to the builder.
  - **Merge.** Step 5 pushes and merges only when the latest round reports no hard finding and none is open. A fix made after a clean round, such as a diagnosed fix of a CI failure, gets another `reviewer` round on its commits before step 5 pushes again.
- **Hard failures.**
  - **Routes.** An `implementer` that still has a failing test or gate after one attempted fix stops and reports the symptom, the reproduction, the fix it tried (left uncommitted), its worktree path, its branch and the last commit before the attempt. The merger's failing CI checks go the same way: it reports the PR number, the failing run and the PR's head commit, which is its last commit. A failure a `reviewer` finds in its real run stays a finding in the review rounds.
  - **Diagnosis.** Spawn the `diagnoser` agent with the report as its context pointer. It reads the worktree as the failure left it; for a merger failure it reads `gh run view <run> --log-failed` in place of the attempt.
  - **The fix.** When it returns a confirmed cause, check the branch tip is the reported last commit; when it is not, pause as under **The limit**, since the branch holds work no report accounts for. Otherwise remove the worktree with `git worktree remove --force`, which discards the uncommitted attempt, recreate it on the branch the stopped implementer was given, merge the base branch's current tip into it (pause when the merge conflicts), and spawn an `implementer` there with the cause as its context pointer and the base branch named. A merger re-run after the fix pushes to the existing PR and opens no other. An implementer with no ticket (the step 7 and 8 fixes, a drift fix) is handled the same way in its own worktree.
  - **The limit.** Each ticket, or each such implementer, gets one `diagnoser` hand-off. When the fix fails again, or the `diagnoser` cannot confirm a cause, pause: let running subagents finish, start nothing that depends on the ticket (for an implementer with no ticket, nothing from its step onward) and put the symptom and the missing evidence to the builder (`standards` skill, *ask the builder*). A routine red-green failure stays in the implementer's own loop.
- **The cost of not preventing.** When the build is done, post a closing comment on the spec issue with two numbers: the review rounds (per-PR rounds included), and the rework commits made after the build was first reported done. Give them to the user only; keep them out of every subagent brief.
