WITH m(code, measure) AS (VALUES
  ('4548-4','hba1c'),('17856-6','hba1c'),('4549-2','hba1c'),
  ('1558-6','fasting_glucose'),('14771-0','fasting_glucose'),
  ('2160-0','creatinine'),('38483-4','creatinine'),
  ('62238-1','egfr'),('98979-8','egfr'),('33914-3','egfr'),
  ('9318-7','uacr'),('14959-1','uacr'),
  ('13457-7','ldl'),('18262-6','ldl'),('2089-1','ldl'),
  ('2093-3','total_chol'),('14647-2','total_chol'),
  ('2085-9','hdl'),('14646-4','hdl'),
  ('2571-8','triglycerides'),('14927-8','triglycerides'),
  ('2823-3','potassium'),('6298-4','potassium'),
  ('718-7','haemoglobin'),('20509-6','haemoglobin'),
  ('29463-7','weight'),('3141-9','weight'),
  ('39156-5','bmi'),
  ('8867-4','heart_rate'),
  ('85354-9','bp'),('55284-4','bp')),
o AS (
  SELECT DISTINCT r.id, r.patient, m.measure, r.status, r.v, r.sys, r.dia,
    lower(replace(replace(coalesce(r.ucode, r.unit, ''), 'µ', 'u'), 'μ', 'u')) AS u,
    coalesce(r.eff_dt, r.eff_ps, r.eff_in) AS eff, r.issued
  FROM obs_raw r JOIN m ON instr(r.codes, ',' || m.code || ',') > 0
  WHERE r.status NOT IN ('entered-in-error', 'cancelled')),
c AS (
  SELECT *,
    CASE WHEN length(eff) <= 10 THEN eff || ' 00:00:00'
         ELSE datetime(eff, '-7 hours') END AS t,
    CASE WHEN issued IS NULL THEN NULL WHEN length(issued) <= 10 THEN issued || ' 00:00:00'
         ELSE datetime(issued, '-7 hours') END AS issued_t,
    CASE
      WHEN measure = 'hba1c' AND u = 'mmol/mol' THEN 0.09148 * v + 2.152
      WHEN measure = 'fasting_glucose' AND u = 'mmol/l' THEN v * 18.0
      WHEN measure = 'creatinine' AND u IN ('umol/l', 'micromol/l') THEN v / 88.4
      WHEN measure = 'uacr' AND u = 'mg/mmol' THEN v * 8.84
      WHEN measure IN ('ldl', 'total_chol', 'hdl') AND u = 'mmol/l' THEN v * 38.67
      WHEN measure = 'triglycerides' AND u = 'mmol/l' THEN v * 88.57
      WHEN measure = 'haemoglobin' AND u = 'g/l' THEN v / 10.0
      WHEN measure = 'weight' AND u IN ('lb', '[lb_av]', 'lbs', 'pound', 'pounds') THEN v * 0.45359237
      WHEN measure = 'weight' AND u = 'g' THEN v / 1000.0
      ELSE v END AS value
  FROM o)
SELECT patient, measure, t, substr(t, 1, 10) AS day, issued_t, value, sys, dia, u AS unit_received, status, id
FROM c
