SELECT id, patient, substr(at, 1, 10) AS day, at, st AS status, class
FROM (
  SELECT *,
    CASE WHEN length(t) <= 10 THEN t || ' 00:00:00.000'
         ELSE strftime('%Y-%m-%d %H:%M:%f', t, '-7 hours') END AS at
  FROM fhir_enc
)
