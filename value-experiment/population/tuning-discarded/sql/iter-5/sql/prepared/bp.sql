SELECT id, patient, substr(at, 1, 10) AS day, at, issued, systolic, diastolic, st AS status
FROM (
  SELECT id, patient, st, systolic, diastolic,
    CASE WHEN length(t) <= 10 THEN t || ' 00:00:00.000'
         ELSE strftime('%Y-%m-%d %H:%M:%f', t, '-7 hours') END AS at,
    strftime('%Y-%m-%d %H:%M:%f', iss) AS issued
  FROM fhir_bp
  WHERE coalesce(st, '') NOT IN ('entered-in-error', 'cancelled')
)
