library Diary version '1'

// The same guide, read: `using HomeBP` is the CQL data model derived from ./guide (cql's
// model/guide-package), so a reading is retrieved by its profile and its parts are read by the
// guide's own names: the systolic slice, the arm extension, the patient's clinic number.
using HomeBP version '0.1.0'
include FHIRHelpers version '4.4.000'

context Patient

define "Clinic Number":
  Patient.clinicNumber.value

define "Readings":
  [HomeReading] R return R.effective

define "High Readings":
  [HomeReading] R
    where (R.systolic.value as Quantity) > 130 'mm[Hg]'
    return R.effective

define "Arms Used":
  [HomeReading] R where R.arm is not null return R.arm
