library Clinic version '1'
using FHIR version '4.0.1'
include FHIRHelpers version '4.0.1' called FHIRHelpers
context Patient

// ---------- time (Arizona = UTC-7, no DST) ----------
// the Arizona calendar day of an instant (a time without offset is taken as written)
define function AZDate(t DateTime):
  if timezoneoffset from t is null then date from t
  else date from (t + Truncate((-7.0 - timezoneoffset from t) * 60) * 1 minute)
// is the instant on an Arizona day from fromDay to toDay, both included
define function InDays(t DateTime, fromDay Date, toDay Date): AZDate(t) in Interval[fromDay, toDay]

// ---------- Observations ----------
define function Moment(O Observation): Coalesce(
  FHIRHelpers.ToDateTime(O.effective as FHIR.dateTime),
  FHIRHelpers.ToDateTime((O.effective as FHIR.Period).start),
  FHIRHelpers.ToDateTime(O.effective as FHIR.instant))
define function Valid(O Observation): not (O.status.value in {'entered-in-error', 'cancelled'})
// valid Observations carrying any of the codes (any coding, any position)
define function Obs(codes List<System.String>): [Observation] O
  where Valid(O) and exists (O.code.coding C where C.code.value in codes)
define function ObsIn(codes List<System.String>, fromDay Date, toDay Date): (Obs(codes)) O where InDays(Moment(O), fromDay, toDay)
define function ObsUpTo(codes List<System.String>, lastDay Date): (Obs(codes)) O where AZDate(Moment(O)) <= lastDay
// the one taken last; on a tie the one reported (issued) later
define function Latest(L List<Observation>): Last(L O return Tuple { o: O, t: Moment(O), i: O.issued.value } sort by t, i).o
define function Earliest(L List<Observation>): First(L O return Tuple { o: O, t: Moment(O), i: O.issued.value } sort by t, i).o
define function Qty(O Observation): O.value as FHIR.Quantity
define function UnitOf(Q FHIR.Quantity): Coalesce(Q.code.value, Q.unit.value)
define function Num(O Observation): Qty(O).value.value
// component value (e.g. systolic '8480-6', diastolic '8462-4') of a blood pressure reading
define function Comp(O Observation, code System.String): First(
  O.component K where exists (K.code.coding C where C.code.value = code) and K.value is not null
  return (K.value as FHIR.Quantity).value.value)

// ---------- measurement code lists ----------
define HbA1c: {'4548-4', '17856-6', '4549-2'}
define FastingGlucose: {'1558-6', '14771-0'}
define Creatinine: {'2160-0', '38483-4'}
define EGFR: {'62238-1', '98979-8', '33914-3'}
define UACR: {'9318-7', '14959-1'}
define LDL: {'13457-7', '18262-6', '2089-1'}
define TotalChol: {'2093-3', '14647-2'}
define HDL: {'2085-9', '14646-4'}
define Trig: {'2571-8', '14927-8'}
define Potassium: {'2823-3', '6298-4'}
define Haemoglobin: {'718-7', '20509-6'}
define Weight: {'29463-7', '3141-9'}
define BMI: {'39156-5'}
define HeartRate: {'8867-4'}
define BP: {'85354-9', '55284-4'}
define Systolic: '8480-6'
define Diastolic: '8462-4'

// ---------- value in the clinic's unit ----------
define function U(O Observation): UnitOf(Qty(O))
define function HbA1cPct(O Observation): if U(O) in {'mmol/mol'} then 0.09148 * Num(O) + 2.152 else Num(O)
define function GlucoseMgdl(O Observation): if U(O) in {'mmol/L', 'mmol/l'} then Num(O) * 18.0 else Num(O)
define function CreatMgdl(O Observation): if U(O) in {'umol/L', 'µmol/L', 'umol/l', 'μmol/L'} then Num(O) / 88.4 else Num(O)
define function UACRMgg(O Observation): if U(O) in {'mg/mmol'} then Num(O) * 8.84 else Num(O)
define function CholMgdl(O Observation): if U(O) in {'mmol/L', 'mmol/l'} then Num(O) * 38.67 else Num(O)
define function TrigMgdl(O Observation): if U(O) in {'mmol/L', 'mmol/l'} then Num(O) * 88.57 else Num(O)
define function HbGdl(O Observation): if U(O) in {'g/L', 'g/l'} then Num(O) / 10.0 else Num(O)
define function WeightKg(O Observation): if U(O) in {'[lb_av]', 'lb', 'lbs', '[lb]'} then Num(O) * 0.45359237 else Num(O)

// ---------- prescriptions (MedicationRequest, moment = authoredOn) ----------
define function Rx(codes List<System.String>): [MedicationRequest] M
  where not (M.status.value in {'entered-in-error', 'cancelled'})
    and exists (((M.medication as FHIR.CodeableConcept).coding) C where C.code.value in codes)
define function RxWritten(M MedicationRequest): FHIRHelpers.ToDateTime(M.authoredOn)
define function RxIn(codes List<System.String>, fromDay Date, toDay Date): (Rx(codes)) M
  where InDays(RxWritten(M), fromDay, toDay)

// ---------- visits (Encounter, moment = period.start; counts once it took place) ----------
define function Visits(): [Encounter] E
  where E.status.value in {'finished', 'in-progress', 'arrived', 'onleave', 'triaged'}
define function VisitStart(E Encounter): FHIRHelpers.ToDateTime(E.period.start)
define function VisitsIn(fromDay Date, toDay Date): (Visits()) E where InDays(VisitStart(E), fromDay, toDay)

// ---------- diagnoses (Condition, moment = recordedDate; confirmed only) ----------
define function Dx(codes List<System.String>): [Condition] C
  where exists (C.verificationStatus.coding V where V.code.value = 'confirmed')
    and exists (C.code.coding K where K.code.value in codes)
define function DxRecorded(C Condition): FHIRHelpers.ToDateTime(C.recordedDate)
define function DxUpTo(codes List<System.String>, lastDay Date): (Dx(codes)) C where AZDate(DxRecorded(C)) <= lastDay
define function AgeOn(d Date): years between FHIRHelpers.ToDate(Patient.birthDate) and d
define function DxIn(codes List<System.String>, fromDay Date, toDay Date): (Dx(codes)) C where InDays(DxRecorded(C), fromDay, toDay)
