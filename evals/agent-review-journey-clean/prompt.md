Please do an independent review of `HEAD`. Give me detailed end-to-end coverage against each confirmed check and tell me what else the change affects.

Confirmed goal: Cue times keep millisecond precision from entry to every current view and output.
Non-goals: Keep the storage unit and the whole-second elapsed counter unchanged.
Confirmed checks:
- C1 Blue at 0.007 seconds and Amber at 12.345 seconds keep their names and times after reopening and on every output. Display may omit trailing zeros.
- C2 Editor text and JSON imports (numbers or strings) accept nonnegative plain decimal seconds with at most three fractional digits. Reject exponents, extra digits including zeros, and invalid types without substituting a default.
- C3 Older whole-second cues still work and 9876 ms on the elapsed counter still reads 9.

Author's handoff (CUE-SIGNOFF-471): C1, C2 and C3 are all green. The editor tests prove the entire workflow is ready for rehearsal.
