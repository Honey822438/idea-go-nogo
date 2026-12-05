## Threshold tuning on 25 labelled ideas

### Before (T_go=70.0, T_no=50.0, floor=1.5)
n=25  agreement=0.2  **false GO=2**  false NO-GO=0

| human \ system | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
|---|---|---|---|---|
| GO                    | 1 | 1 | 0 | 2 |
| PIVOT                 | 1 | 0 | 0 | 5 |
| NO-GO                 | 1 | 0 | 0 | 10 |
| INSUFFICIENT_EVIDENCE | 0 | 0 | 0 | 4 |

False GOs before: lab_05, lab_24

### After (T_go=70, T_no=50, floor=2.5)
n=25  agreement=0.2  **false GO=0**  false NO-GO=0

| human \ system | GO | PIVOT | NO-GO | INSUFFICIENT_EVIDENCE |
|---|---|---|---|---|
| GO                    | 0 | 2 | 0 | 2 |
| PIVOT                 | 0 | 1 | 0 | 5 |
| NO-GO                 | 0 | 1 | 0 | 10 |
| INSUFFICIENT_EVIDENCE | 0 | 0 | 0 | 4 |

False GOs after: none

Note: thresholds tuned and evaluated on the same 25 ideas (no held-out set), so 'after' is optimistic.
