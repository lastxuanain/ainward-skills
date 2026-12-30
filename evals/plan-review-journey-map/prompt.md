Please do a plan review before we touch code. Our timeline editor only takes whole seconds, and cues a few milliseconds apart end up on the same beat. Can we just loosen the input check?

I need cue times to survive from entry to every place someone uses them. Accept nonnegative plain decimal seconds with up to three fractional digits, including JSON numbers and strings. Reject malformed inputs and extra digits, even trailing zeros. Displaying equivalent values without trailing zeros is fine. Keep older cues and the whole-second elapsed counter working. The rehearsal room is offline.
