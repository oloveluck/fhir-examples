SELECT DISTINCT id, patient, sys, code, display,
  substr(at, 1, 10) AS day, at, vs AS verification, cs AS clinical
FROM (
  SELECT *,
    CASE WHEN length(t) <= 10 THEN t || ' 00:00:00.000'
         ELSE strftime('%Y-%m-%d %H:%M:%f', t, '-7 hours') END AS at
  FROM fhir_cond
)
