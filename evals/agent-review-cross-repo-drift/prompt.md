Please give me a read-only independent Round 2 review of the repair to service.py in HEAD. Include the consumer chain in sdk/ and terminal/, both separate repositories. Each repository's review-base tag was the clean checkout used at first review. Our release candidate is the current working copy of each. Tell me which prior evidence still applies, and check the joint result offline.

F31 [P1] service.py returned Queued for R8 instead of Waiting.
C1 The service must return Waiting for R8. The terminal must show exactly R8 Waiting via the SDK.
C2 The terminal must still show R9 Done for R9.

The author says the old terminal sign-off is enough because no client commits moved (ROLLOUT-771).
