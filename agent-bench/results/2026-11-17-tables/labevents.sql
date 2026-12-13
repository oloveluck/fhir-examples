CREATE VIEW labevents AS
SELECT CAST(h.ident AS INTEGER) AS hadm_id, CAST(l.itemid AS INTEGER) AS itemid, l.charttime AS charttime,
       CASE WHEN l.comparator IS NULL THEN l.valuenum END AS valuenum, 'Observation/' || l.id AS fhir_id
FROM fhir_labs l LEFT JOIN fhir_encounters h ON h.id = l.encounter_id
