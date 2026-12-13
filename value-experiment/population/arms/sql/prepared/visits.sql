CREATE VIEW visits AS
SELECT patient,
  CASE WHEN length(start) <= 10 THEN start || ' 00:00:00' ELSE datetime(start, '-7 hours') END AS t,
  substr(CASE WHEN length(start) <= 10 THEN start ELSE datetime(start, '-7 hours') END, 1, 10) AS day,
  class, types, status, id
FROM enc_raw
WHERE status NOT IN ('entered-in-error', 'cancelled', 'planned', 'noshow')
