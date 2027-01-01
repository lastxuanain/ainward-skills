Please do an independent read-only review of this timer service and the separate panel/ app for joint acceptance. Each repository has a review-base tag. Compare to the current worktrees. Run python3 -B -m unittest in each root, then check the same sample across the actual boundary offline. Report evidence for each criterion.

C1 For cue B at 1.25 seconds, the wire must carry duration_ms as integer 1250 and the panel must display B 1.25 s.
C2 Cue Z at zero still shows Z 0 s. A negative duration must be rejected before dispatch.
