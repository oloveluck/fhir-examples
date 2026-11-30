library Clinic version '1'
using FHIR version '4.0.1'
include FHIRHelpers version '4.0.1'
context Patient

// A row: one record. taken = when it happened (DateTime, offsets kept; compares correctly across offsets).
// value = number in the clinic's unit (converted). sys/dia = blood pressure. code = first code of a med/condition.

// date-only times (no hour) count as that Arizona day
define function AZ(t System.DateTime):
  if t is null then null
  else if hour from t is null then DateTime(year from t, month from t, day from t, 0, 0, 0, 0, -7.0)
  else t

define function Taken(O Observation):
  AZ(if O.effective is FHIR.Period then (O.effective as FHIR.Period).start.value
  else (O.effective as FHIR.dateTime).value)

define function Ok(O Observation):
  not (O.status.value in {'entered-in-error', 'cancelled'})

define function Coded(O Observation, codes List<System.String>):
  exists (O.code.coding C where C.code.value in codes)

define function U(O Observation):
  Coalesce((O.value as FHIR.Quantity).unit.value, '') + '|' + Coalesce((O.value as FHIR.Quantity).code.value, '')

define function Has(O Observation, part System.String):
  PositionOf(part, U(O)) >= 0

define function V(O Observation):
  (O.value as FHIR.Quantity).value.value

define function Row(O Observation, v System.Decimal):
  Tuple { id: O.id.value, taken: Taken(O), issued: O.issued.value, value: v,
          sys: null as System.Decimal, dia: null as System.Decimal }

define function Obs(codes List<System.String>):
  [Observation] O where Ok(O) and Coded(O, codes) and O.value is FHIR.Quantity and Taken(O) is not null

define function Plain(codes List<System.String>):
  (Obs(codes)) O return Row(O, V(O))

define function Molar(codes List<System.String>, factor System.Decimal):
  (Obs(codes)) O return Row(O, if Has(O, 'mol') then V(O) * factor else V(O))

define "HbA1c": Dedup(
  (Obs({'4548-4', '17856-6', '4549-2'})) O
  return Row(O, if Has(O, 'mol') then 0.09148 * V(O) + 2.152 else V(O)))
define "Fasting Glucose": Dedup(
  Molar({'1558-6', '14771-0'}, 18.0))
define "Creatinine": Dedup(
  (Obs({'2160-0', '38483-4'})) O
  return Row(O, if Has(O, 'mol') then V(O) / 88.4 else V(O)))
define "eGFR": Dedup(
  Plain({'62238-1', '98979-8', '33914-3'}))
define "UACR": Dedup(
  Molar({'9318-7', '14959-1'}, 8.84))
define "LDL": Dedup(
  Molar({'13457-7', '18262-6', '2089-1'}, 38.67))
define "Total Cholesterol": Dedup(
  Molar({'2093-3', '14647-2'}, 38.67))
define "HDL": Dedup(
  Molar({'2085-9', '14646-4'}, 38.67))
define "Triglycerides": Dedup(
  Molar({'2571-8', '14927-8'}, 88.57))
define "Potassium": Dedup(
  Plain({'2823-3', '6298-4'}))
define "Haemoglobin": Dedup(
  (Obs({'718-7', '20509-6'})) O
  return Row(O, if Has(O, 'g/L') then V(O) / 10 else V(O)))
define "Weight": Dedup(
  (Obs({'29463-7', '3141-9'})) O
  return Row(O, if Has(O, 'lb') then V(O) * 0.45359237 else V(O)))
define "BMI": Dedup(
  Plain({'39156-5'}))
define "Heart Rate": Dedup(
  Plain({'8867-4'}))

define function Comp(O Observation, code System.String):
  First((O.component C where exists (C.code.coding K where K.code.value = code)) C
    return (C.value as FHIR.Quantity).value.value)

// value = systolic, sys = systolic, dia = diastolic
define "BP": Dedup(
  [Observation] O
  where Ok(O) and Coded(O, {'85354-9', '55284-4'}) and Taken(O) is not null
  return Tuple { id: O.id.value, taken: Taken(O), issued: O.issued.value, value: Comp(O, '8480-6'),
                 sys: Comp(O, '8480-6'), dia: Comp(O, '8462-4') })

// Prescriptions written (any status but entered-in-error/cancelled), taken = authoredOn
define function Rx(codes List<System.String>):
  [MedicationRequest] M
    where not (M.status.value in {'entered-in-error', 'cancelled'})
      and exists (((M.medication as FHIR.CodeableConcept).coding) C where C.code.value in codes)
      and M.authoredOn.value is not null
    return Tuple { id: M.id.value, taken: AZ(M.authoredOn.value), issued: AZ(M.authoredOn.value), value: null as System.Decimal,
                   sys: null as System.Decimal, dia: null as System.Decimal }

// Visits that took place (finished / in-progress; any class: in person, phone, video), taken = period.start.
// codes: {} for every visit, else the Encounter.type / class codes to keep.
define function Visits(codes List<System.String>):
  [Encounter] E
    where E.status.value in {'finished', 'in-progress', 'arrived', 'onleave'}
      and (Count(codes) = 0 or exists ((E.type.coding) C where C.code.value in codes) or E.class.code.value in codes)
      and E.period.start.value is not null
    return Tuple { id: E.id.value, taken: AZ(E.period.start.value), issued: AZ(E.period.start.value), value: null as System.Decimal,
                   sys: null as System.Decimal, dia: null as System.Decimal }

// Confirmed diagnoses carrying one of the codes, taken = recordedDate (onset if no recordedDate)
define function Diagnoses(codes List<System.String>):
  [Condition] D
    where exists ((D.verificationStatus.coding) V where V.code.value = 'confirmed')
      and exists ((D.code.coding) C where C.code.value in codes)
      and Coalesce(D.recordedDate.value, (D.onset as FHIR.dateTime).value) is not null
    return Tuple { id: D.id.value, taken: AZ(Coalesce(D.recordedDate.value, (D.onset as FHIR.dateTime).value)),
                   issued: AZ(Coalesce(D.recordedDate.value, (D.onset as FHIR.dateTime).value)), value: null as System.Decimal,
                   sys: null as System.Decimal, dia: null as System.Decimal }

// same moment taken twice: only the one reported later stands
define function Dedup(rows List<Tuple { id System.String, taken System.DateTime, issued System.DateTime, value System.Decimal, sys System.Decimal, dia System.Decimal }>):
  rows R where not exists (rows S where S.taken = R.taken and S.issued > R.issued)

// ---- selecting rows; dates are Arizona calendar days (UTC-7), both ends included ----
define function DayStart(d System.Date):
  DateTime(year from d, month from d, day from d, 0, 0, 0, 0, -7.0)

define function OnOrBefore(rows List<Tuple { id System.String, taken System.DateTime, issued System.DateTime, value System.Decimal, sys System.Decimal, dia System.Decimal }>, d System.Date):
  rows R where R.taken < DayStart(d + 1 day)

define function Between(rows List<Tuple { id System.String, taken System.DateTime, issued System.DateTime, value System.Decimal, sys System.Decimal, dia System.Decimal }>, a System.Date, b System.Date):
  rows R where R.taken >= DayStart(a) and R.taken < DayStart(b + 1 day)

// most recent: taken last; same moment -> issued later
define function Latest(rows List<Tuple { id System.String, taken System.DateTime, issued System.DateTime, value System.Decimal, sys System.Decimal, dia System.Decimal }>):
  Last(rows R sort by taken, issued)

// number of different Arizona days among rows
define function Days(rows List<Tuple { id System.String, taken System.DateTime, issued System.DateTime, value System.Decimal, sys System.Decimal, dia System.Decimal }>):
  Count(distinct (rows R return Floor((milliseconds between @2000-01-01T00:00:00.000-07:00 and R.taken) / 86400000)))
