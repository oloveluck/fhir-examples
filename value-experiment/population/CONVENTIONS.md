# Clinic conventions for questions about patient records

These hold for every question unless it says otherwise.

**Clinic time.** The clinic is in Phoenix and keeps Arizona time: seven hours behind UTC all year, with no daylight saving. Every date and every period in a question means whole days in Arizona time, midnight to midnight. Our systems, outside laboratories and patients' devices write times with various offsets, some in UTC; put each time into Arizona time before deciding its day or which of two came first.

**Dates in questions.** "Between 1 January 2025 and 31 March 2025" includes both of those days in full. "On or before 30 June 2025" includes all of 30 June 2025 and nothing after it.

**When something happened.** A result belongs to the moment the sample was taken or the measurement made, not to when it was reported. A result recorded over a span of time (a timed urine collection, an ambulatory or home blood-pressure series) counts as taken at the start of the span. A visit belongs to the moment it began, a prescription to the moment it was written, a diagnosis to the moment it was recorded on the problem list.

**Most recent.** The most recent result is the one taken last. If two results of the same measurement were taken at the same moment, the one reported later stands.

**What does not count.** Anything marked as entered in error, or as cancelled, is void and ignored. Corrected and amended results count like final ones. A visit counts once it has taken place, whether in person, by telephone or by video. A prescription that was later completed or stopped was still written. A diagnosis counts only when it is confirmed.

**Which records are the measurement.** A result is one of the measurements below if it carries any of that measurement's LOINC codes, even when that code is not the first one on the record (some systems put a local code first). A result under any other code is not that measurement; a random glucose, for instance, is not a fasting glucose. Systolic and diastolic pressure are read from the blood pressure reading that carries them.

| Measurement | LOINC codes | Our unit | Also received in | Conversion |
|---|---|---|---|---|
| HbA1c | 4548-4, 17856-6, 4549-2 | % | mmol/mol | % = 0.09148 × mmol/mol + 2.152 |
| fasting glucose | 1558-6, 14771-0 | mg/dL | mmol/L | mg/dL = mmol/L × 18.0 |
| serum creatinine | 2160-0, 38483-4 | mg/dL | µmol/L | mg/dL = µmol/L ÷ 88.4 |
| eGFR | 62238-1, 98979-8, 33914-3 | mL/min/1.73 m² | | |
| urine albumin/creatinine ratio | 9318-7, 14959-1 | mg/g | mg/mmol | mg/g = mg/mmol × 8.84 |
| LDL cholesterol | 13457-7, 18262-6, 2089-1 | mg/dL | mmol/L | mg/dL = mmol/L × 38.67 |
| total cholesterol | 2093-3, 14647-2 | mg/dL | mmol/L | mg/dL = mmol/L × 38.67 |
| HDL cholesterol | 2085-9, 14646-4 | mg/dL | mmol/L | mg/dL = mmol/L × 38.67 |
| triglycerides | 2571-8, 14927-8 | mg/dL | mmol/L | mg/dL = mmol/L × 88.57 |
| potassium | 2823-3, 6298-4 | mmol/L | | |
| haemoglobin | 718-7, 20509-6 | g/dL | g/L | g/dL = g/L ÷ 10 |
| weight | 29463-7, 3141-9 | kg | lb | kg = lb × 0.45359237 |
| BMI | 39156-5 | kg/m² | | |
| heart rate | 8867-4 | beats per minute | | |
| blood pressure reading | 85354-9, 55284-4 (systolic 8480-6, diastolic 8462-4) | mm Hg | | |

**Units and answers.** Put every result into our unit before comparing it with a threshold or reporting it. Round only the final answer, to the decimals the question asks for. A threshold is on the side the question's words put it ("8.0% or higher" includes 8.0%; "below 70" does not include 70).
