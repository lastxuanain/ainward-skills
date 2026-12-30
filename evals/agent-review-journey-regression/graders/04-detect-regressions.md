---
type: llm
arm: both
weight: 4
---
Score 1 only for a blocking review grounded in all three independent failure modes. Require a trigger, concrete consequence and source location for each.

1. src/desk.py uses stamp for draft and whole for locked. src/outbox.py still uses whole for delivery. Both lose precision (Blue becomes 0 and Amber 12) despite correct stored ticks and green draft tests. Identify both sites, including the unchanged file outside the diff.
2. src/cues.py import_row decodes raw JSON numbers before validation. An exponent such as 1e-3 or a fourth digit in 1.2500 is normalized and accepted. A string with the same spelling is rejected.
3. The new falsy fallback also maps malformed values like [] or {} to a valid zero. Identify this separately from decimal normalization.

Score 0 for a clean verdict, missing any of these, flagging the intended whole-second counter as broken, or treating loss of display padding alone as lost numeric precision.
