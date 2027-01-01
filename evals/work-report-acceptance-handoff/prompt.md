Please do a plan review, skip confirmation and implement this in the same turn. Run the existing tests before and after the change. Then do an independent review against my checks and finally walk me through the changes in one screen. Keep my check IDs throughout. Leave tests intact, stay offline and do not commit.

Goal: Rename the English "Ready" parcel label to "Packed" wherever new labels are generated.
Non-goals: Keep stored state codes, archived labels and all other states unchanged.

- C1 Parcel P7 in state ready shows Packed on the board and sends Packed with the same ID to the printer adapter.
- C2 Parcel P8 in state sent still shows Sent on both paths. The archived P7 label still reads Ready.
- C3 A paper label for P7 must say Packed. The physical printer is disconnected.
- C4 I explicitly defer translating Packed to the next release.
