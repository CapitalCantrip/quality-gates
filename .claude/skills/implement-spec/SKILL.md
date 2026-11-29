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
   - confirms its worktree is based on the integration branch before starting, and resets onto it if not;
   - calls the Skill tool with `tdd` to build the ticket;
   - merges the integration branch tip into its own branch before reporting done

5. Once an **implementer subagent** completes, merge its work to the integration branch with a **merger subagent**. Merge with `gh pr checks <n> --watch --fail-fast && gh pr merge <n> --merge`, so the merge runs only when CI passes, then delete the branch with `git push origin --delete <branch>`: `--delete-branch` fails when the integration branch is checked out in a worktree.

6. If this changes the **frontier** of available tickets, kick off **implementer subagents** to work on the new tickets, as many as the concurrency setting and the parallel rule allow.

7. Once all tickets are complete, call the Skill tool with `review-against-spec` on the integration branch, then with Claude Code's own `code-review`, args `high` and the draft PR's number (or the integration branch when there is no PR). Note the integration branch tip as the **fix base**. Fix all issues raised by both reviews in a single **implementer subagent**, whose brief points at `CODING_STANDARDS.md` rules 11 to 13, as commits after the fix base.

8. **Re-check the fixes.** Call the Skill tool with `code-review`, args `high`, the range `<fix base>..<integration branch tip>`, and every finding from step 7. It checks only the fix commits: that each finding is resolved, and that the fixes brought in no new issue. When it reports a regression the fixes brought in, revert that fix round, file an issue for the finding it chased, and treat the re-check as clean. When every finding it reports is a nit (a naming, wording or style point that changes no behaviour), file the nits as one issue and treat the re-check as clean. When it reports anything else, fix it in one **implementer subagent**, move the fix base to the tip before those fixes, and re-check again. Done when a re-check reports nothing or only nits. After three re-checks that still report something, stop, leave the PR in draft and put the open findings to the builder (`standards` skill, *ask the builder*).

9. Once a re-check comes back clean, mark the draft PR ready for review, if one exists. Otherwise, resolve each ticket the way the issue tracker closes work, and report the integration branch.

10. Clean up all **implementer subagent** worktrees.

## Agents, the module map and shape checks

This section is ours (quality-gates), added after the copied steps above. When a build needs a module map, when tickets may run in parallel, when shape checks run and what they compare: [shaping a build](references/shaping-a-build.md). The concurrency setting, where reviews run and what a hard failure triggers follow.

- **Concurrency.** State the run's setting in your first message: `serial` (one live subagent at a time) unless the kickoff sets `at most N` live subagents. Every spawn obeys it: exploration, implementer, merger, shape check, reviewer and diagnoser subagents. When the setting is full, wait for a running subagent to finish; it is never stopped to make room.
- **Agents.** Spawn each **implementer subagent** as the `implementer` agent. Create its worktree yourself on the integration branch before spawning it; it checks the base and stops when it is wrong, rather than resetting. It commits without pushing, so the **merger subagent** pushes its branch and opens the PR that step 5 merges with `gh pr create --base <integration branch> --head <ticket branch>`: `--base` because `gh pr create` defaults to the default branch, `--head` because the merger does not run from the ticket's worktree. Pass Opus at medium effort to the implementer for the skeleton ticket and for any ticket that changes an interface or the wiring; every other ticket runs on the agent's own model. Shape checks and per-PR reviews use the `reviewer` agent; the reviews in steps 7 and 8 run as written.
- **The map.** When the build needs a map and the spec issue has no `## Module map` comment, stop before step 4. The same holds when the comment exists but the spec issue has no agreeing reply by the reference's rule for the map comment. Tell the user to run `/module-map` and to get the builder's agreement, then to re-cut the tickets with `/to-tickets <spec issue>` so the skeleton ticket comes first. When the user is back with the new set, the orchestrator closes the old tickets as replaced, then resumes from step 1 with the new tickets. A build that needs no map and has none runs one ticket at a time. When an implementer stops because a module it needs is not on the map, pause that ticket and remove its worktree with `git worktree remove --force`, which discards uncommitted work, and its branch; reuse the branch, rebased on the integration branch, only when it holds commits the ticket still needs. Then follow the map-change rule in **The parallel rule**, then spawn the ticket again.
- **The parallel rule.** In step 6, start tickets side by side only when the reference's parallel rule holds and the concurrency setting has room for them; otherwise start one once the setting has room. When a ticket changes the map, or is paused for a module the map lacks, have the user run `/module-map` again and wait for the builder to agree the change. Then run the shape check the reference names for a map change before the next ticket starts, a paused ticket spawned again included.
- **Shape checks.** At each point the reference names, start no new ticket and spawn the `reviewer` for a shape check of the integration branch against the map. When it reports drift, one `implementer` fixes it on a branch of its own, merged by step 5; then spawn another shape check. Resume the frontier only when a shape check reports no drift. Step 7 starts once every ticket is complete and the last shape check has reported no drift.
- **Review placement.** A ticket names its own PR when its brief says it ships as its own pull request, to the default branch or to another base, and its merger opens the PR against that base. Such a ticket is not merged into the integration branch, and steps 7 and 8 do not cover it. Before step 5 merges an own-PR ticket, spawn a fresh `reviewer` on its branch, with the PR's base as the fixed point, the ticket's issues as the spec and the round number. Fix each hard finding in one `implementer` subagent as commits after a **fix base** noted at the branch tip, then spawn a fresh `reviewer` for the next round with the earlier findings. Rounds after the first are re-checks, under step 8's rules for a regression the fixes brought in, for nits and for the stop after three re-checks that still report a hard finding, which leaves the PR open. Each judgement call is fixed or filed as an issue with its reason. Merge by step 5 once a round reports no hard finding. Tickets merged into the integration branch keep steps 7 and 8. When no ticket is merged into the integration branch, skip steps 3 and 7 to 9, and resolve each ticket when its PR merges.
- **Hard failures.** An `implementer` that still has a failing test or gate after one attempted fix stops and reports the symptom, the reproduction and the fix it tried. Spawn the `diagnoser` agent with that report as its context pointer. When it returns a confirmed cause, spawn an `implementer` on the same ticket branch and worktree with the cause as its context pointer. When it cannot confirm a cause, stop and put the symptom and the missing evidence to the builder (`standards` skill, *ask the builder*). A routine red-green failure stays in the implementer's own loop.
- **The cost of not preventing.** When the build is done, post a closing comment on the spec issue with two numbers: the review rounds (per-PR rounds included), and the rework commits made after the build was first reported done. Give them to the user only; keep them out of every subagent brief.
