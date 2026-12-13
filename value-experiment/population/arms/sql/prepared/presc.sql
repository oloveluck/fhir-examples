CREATE VIEW presc AS
SELECT r.patient,
  CASE WHEN length(r.authored) <= 10 THEN r.authored || ' 00:00:00' ELSE datetime(r.authored, '-7 hours') END AS t,
  substr(CASE WHEN length(r.authored) <= 10 THEN r.authored ELSE datetime(r.authored, '-7 hours') END, 1, 10) AS day,
  coalesce(r.codes, '') || coalesce(m.codes, '') AS codes,
  coalesce(r.med_text, m.med_text) AS med_text, r.status, r.intent, r.id
FROM rx_raw r LEFT JOIN med_raw m ON m.id = r.med_id
WHERE r.status NOT IN ('entered-in-error', 'cancelled')
