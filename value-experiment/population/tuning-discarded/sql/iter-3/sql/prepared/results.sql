SELECT id, patient, measurement,
  substr(at, 1, 10) AS day,
  at,
  issued,
  CASE
    WHEN measurement = 'hba1c' AND u = 'mmol/mol' THEN 0.09148 * v + 2.152
    WHEN measurement = 'fasting_glucose' AND u = 'mmol/l' THEN v * 18.0
    WHEN measurement = 'creatinine' AND u IN ('umol/l', 'µmol/l', 'μmol/l') THEN v / 88.4
    WHEN measurement = 'uacr' AND u = 'mg/mmol' THEN v * 8.84
    WHEN measurement IN ('ldl', 'total_chol', 'hdl') AND u = 'mmol/l' THEN v * 38.67
    WHEN measurement = 'triglycerides' AND u = 'mmol/l' THEN v * 88.57
    WHEN measurement = 'haemoglobin' AND u = 'g/l' THEN v / 10.0
    WHEN measurement = 'weight' AND u IN ('[lb_av]', 'lb', 'lbs', '[lb]') THEN v * 0.45359237
    ELSE v
  END AS value,
  v AS raw_value, u AS raw_unit, st AS status
FROM (
  SELECT DISTINCT o.id, o.patient, o.st, o.v,
    lower(coalesce(o.ucode, o.unit)) AS u,
    CASE WHEN length(o.t) <= 10 THEN o.t || ' 00:00:00.000'
         ELSE strftime('%Y-%m-%d %H:%M:%f', o.t, '-7 hours') END AS at,
    strftime('%Y-%m-%d %H:%M:%f', o.iss) AS issued,
    CASE
      WHEN o.code IN ('4548-4', '17856-6', '4549-2') THEN 'hba1c'
      WHEN o.code IN ('1558-6', '14771-0') THEN 'fasting_glucose'
      WHEN o.code IN ('2160-0', '38483-4') THEN 'creatinine'
      WHEN o.code IN ('62238-1', '98979-8', '33914-3') THEN 'egfr'
      WHEN o.code IN ('9318-7', '14959-1') THEN 'uacr'
      WHEN o.code IN ('13457-7', '18262-6', '2089-1') THEN 'ldl'
      WHEN o.code IN ('2093-3', '14647-2') THEN 'total_chol'
      WHEN o.code IN ('2085-9', '14646-4') THEN 'hdl'
      WHEN o.code IN ('2571-8', '14927-8') THEN 'triglycerides'
      WHEN o.code IN ('2823-3', '6298-4') THEN 'potassium'
      WHEN o.code IN ('718-7', '20509-6') THEN 'haemoglobin'
      WHEN o.code IN ('29463-7', '3141-9') THEN 'weight'
      WHEN o.code = '39156-5' THEN 'bmi'
      WHEN o.code = '8867-4' THEN 'heart_rate'
    END AS measurement
  FROM fhir_obs o
  WHERE o.sys = 'http://loinc.org'
    AND coalesce(o.st, '') NOT IN ('entered-in-error', 'cancelled')
)
WHERE measurement IS NOT NULL
