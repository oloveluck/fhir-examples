CREATE VIEW diagnoses AS
SELECT patient,
  CASE WHEN length(recorded) <= 10 THEN recorded || ' 00:00:00' ELSE datetime(recorded, '-7 hours') END AS t,
  substr(CASE WHEN length(recorded) <= 10 THEN recorded ELSE datetime(recorded, '-7 hours') END, 1, 10) AS day,
  codes, cond_text, clinical, verification, id
FROM cond_raw
WHERE verification = 'confirmed'
