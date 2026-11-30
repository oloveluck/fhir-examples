# Iteration 1 notes

Baseline (iter-0, empty prepared/): 15/15 right, avg 5.07 calls, 14.0k input tokens. Waste was in
reading the missing README (1 call each), writing to /tmp and finish failing (c11), data exploration.
Also iter-0 broke same-moment ties with meta.lastUpdated, which is identical for every resource on
this server: the right field is `issued`. No dev task has a same-moment duplicate, but the convention exists.

Changes:
- `prepared/clinic.py`: applies every convention (all LOINC codes on any coding, void statuses,
  effectivePeriod.start, Arizona days, unit conversions from the table incl. lb/g/L/mg/mmol, tie → later
  `issued`, half-up rounding, save() fills every patient). Fetches whole resource types once
  (`Observation?_count=1000`, paged; 404 for types not loaded → []). Also prescriptions(), diagnoses()
  (confirmed, recordedDate), visits() (took place, period.start) for task kinds not in dev but in conventions.
  Prints a WARNING if a unit it can't convert shows up.
- `prompt.md`: API summary + one example; tells the agent: one python call, then finish answers.json.
- `scratch/sol.py` (outside arm/, not seen by agents) solves all 15 dev tasks via ./try with the module: all right.

Untested guesses: Encounter statuses counted as taken place (finished, in-progress, arrived, triaged,
onleave); MedicationRequest 'draft' excluded; Observation 'preliminary' kept; standalone 8480-6
observations ignored (convention says read systolic from the BP reading).
Next: check the iter-1 run pages for calls beyond python+finish and shorten the prompt if agents follow it.
