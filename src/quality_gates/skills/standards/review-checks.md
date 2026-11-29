# Review checks

When reviewing a change, make every check on this page and put each check's
output line in the report. The review is done when each check has its line.

## A test got weaker

A change can keep the suite green by making a test check less.

**Compare:** each test the diff changes or deletes with its previous version
at the fixed point (`git diff <fixed point>...HEAD -- <test files>`, old and
new side by side). Flag a test that now checks less:
- an exact value replaced by a type check;
- an assertion removed;
- a case dropped, from a table, a loop or the file.

Check also each accepted planted bug (equivalent mutant) in the change, where
a commit message or report says breaking the code left a test green and gives
a reason no input could tell the two apart: look for an input on which the
planted code and the real code differ. When one exists, the reason does not
hold and a test needs writing.

**Output line:** "no test got weaker", or which test got weaker and why, one
line each.

## Split to pass a gate

A split can clear a `cc-check` or `crap` failure without changing the code's
shape. [Fix order](principles/fix-order.md) names its signs.

**Compare:** each new function with one caller, added in the change that
cleared a CC or CRAP failure, with the function it was split from. Apply the
*deletion test* from the fix order: would inlining it make the caller harder
to read? When not, flag it. This is a judgement call, never hard.

**Output line:** "no split to pass a gate", or each function flagged and why.
