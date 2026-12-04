# Manual Labeling Sheet (Fill By Hand Before Scoring)

Criteria (`screening_date = 2026-12-04`):
- **C1 (Inclusion):** Age 40–65 years (inclusive)
- **C2 (Inclusion):** HbA1c 7.0%–10.0% (inclusive; `percent = 0.09148 * mmol_per_mol + 2.152`)
- **C3 (Inclusion):** No current insulin use (`current_insulin_use == false`)
- **C4 (Inclusion):** eGFR >= 45 mL/min/1.73m2
- **C5 (Exclusion):** Pregnancy (`pregnancy == true` -> `met` means excluded; `not_met` means not pregnant)
- **C6 (Exclusion):** Heart attack (MI) within last 6 months (`2026-06-04` to `2026-12-04`, inclusive)

Fill each cell with `met`, `not_met`, or `unknown`, then copy your labels into `eval/cases_baseline_15.json` and run:
`python eval/score_labels.py --dataset eval/cases_baseline_15.json --results eval/baseline_results.json eval/results_nova-micro.json eval/results_llama3-8b-instruct.json`

| Case ID | C1 (Age) | C2 (HbA1c) | C3 (No Insulin) | C4 (eGFR) | C5 (Preg) | C6 (MI <=6m) |
|---|---|---|---|---|---|---|
| SYN-01 | met | met | met | met | not_met | not_met |
| SYN-02 | met | met | met | unknown | unknown | not_met |
| SYN-03 | met | met | met | met | not_met | unknown |
| SYN-04 | met | met | unknown | met | not_met | not_met |
| SYN-05 | not_met | met | met | met | not_met | not_met |
| SYN-06 | met | met | met | met | not_met | not_met |
| SYN-07 | met | not_met | not_met | met | not_met | met |
| SYN-08 | met | unknown | met | met | not_met | unknown |
| SYN-09 | met | met | met | met | not_met | not_met |
| SYN-10 | met | met | met | not_met | met | not_met |
| SYN-11 | met | met | unknown | unknown | unknown | unknown |
| SYN-12 | met | met | met | met | not_met | unknown |
| SYN-13 | met | met | met | met | not_met | not_met |
| SYN-14 | met | not_met | met | met | not_met | met |
| SYN-15 | met | unknown | met | met | not_met | not_met |
| SYN-16 | met | met | met | met | not_met | not_met |

