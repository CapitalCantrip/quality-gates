---
name: module-map
description: Propose a build's module map as a comment on the spec issue, then update the project's module map file once the builder agrees. Use after /to-spec and before /to-tickets on a build of four or more tickets or one that runs tickets in parallel, or when the user says "module map".
---

# Module map

A **module map** is the agreed list of a project's modules, what each hides
and how they connect; new code goes where it says. This skill settles the map
for one build before `/to-tickets` cuts it, so every implementer fills in a
module that already exists instead of inventing one. `implement-spec` then
uses the map for its parallel rule and its shape checks.

Call the Skill tool with `codebase-design` for the vocabulary (module,
interface, depth, seam, adapter, the deletion test) and use its terms exactly.

## When it runs

A build of four or more tickets, or any build that runs tickets in parallel,
needs a map. A smaller build may skip it and runs one ticket at a time.

## Steps

1. **Find the map file.** It is the file the project's `CLAUDE.md`, `AGENTS.md`
   or decisions index names as its module map, else `docs/module-map.md`. When
   none exists, this build's map becomes its first version. Read its
   **Outside the map** section and leave those folders out of everything
   below. Done when you know the file's path, its modules and its excluded
   folders.
2. **Read the build.** The spec issue with its comments
   (`gh issue view <n> --comments`), `GLOSSARY.md`, the ADRs the spec touches,
   and the code in the modules the spec touches. Done when you can say, for each
   behaviour the spec asks for, which existing module would hold it or that none
   does.
3. **Draft the map for this build.** Group the behaviour into deep modules:
   - name each module with a glossary term, adding the term to `GLOSSARY.md`
     when it is new; say what it hides and its operations in words, not
     signatures;
   - say whether it extends an existing module (by path) or is new;
   - list each seam with its adapters; a seam with one adapter stays off the
     map;
   - name the one interface the tests drive;
   - list the small pieces that stay as functions inside a named module rather
     than becoming files.

   Check the draft: one module per ticket, a module with one caller that fails
   the deletion test, or one concept spread over two modules means the grouping
   is wrong; regroup. Done when every behaviour in the spec has one home on the
   draft.
4. **Ask only where the spec leaves a real choice,** such as two places a
   concept could live. Put each to the builder in plain words with two or three
   options and a recommendation (`standards` skill, *ask the builder*). Done
   when no open choice is left in the draft.
5. **Post the comment** on the spec issue, headed `## Module map`, with the
   items from step 3 and, last, this line:

   > **Skeleton ticket:** the first ticket creates every module on this map
   > with its interface in place (empty or raising), the adapters' scripted
   > stand-ins, and one end-to-end test through the tested interface. Every
   > later ticket fills in modules the walking skeleton already holds.

   `/to-tickets` reads the comments of the issue it is given, so it picks the
   map up when it is run with the spec issue's number.
   Done when the comment is posted and you have its link.
6. **Update the map file once the builder agrees** the comment: add the new
   modules, seams and adapters and amend the extended ones, in the file's own
   format. A folder may join **Outside the map** only with the builder's
   approval and a one-line reason. Commit the file, staging it by name. Done
   when the file matches the agreed comment.

Done when the agreed map is on the spec issue and in the map file, and the next
step is `/to-tickets <spec issue>` with the skeleton ticket first.
