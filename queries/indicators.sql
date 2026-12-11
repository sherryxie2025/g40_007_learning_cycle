-- Indicator query library (locked definitions: docs/codebook.md §3).
-- One query per indicator, no cycle-specific logic. Run by src/indicators.py,
-- which splits this file on the '-- name:' markers.
-- Interval columns: value = point estimate from rank-1 candidates;
-- precision_lo/hi = bounds from date precision of those candidates;
-- envelope_lo/hi = bounds over every dated candidate (source disagreement).

-- name: T1
-- Develop/validate -> deploy or evaluation start (events 1 and 3).
WITH c  AS (SELECT DISTINCT cycle_id FROM event),
     s  AS (SELECT * FROM event WHERE event_type = 'develop_validate'),
     e  AS (SELECT * FROM event WHERE event_type = 'deploy_start'),
     s1 AS (SELECT * FROM s WHERE candidate_rank = (SELECT MIN(candidate_rank) FROM s x WHERE x.cycle_id = s.cycle_id)),
     e1 AS (SELECT * FROM e WHERE candidate_rank = (SELECT MIN(candidate_rank) FROM e x WHERE x.cycle_id = e.cycle_id)),
     env AS (SELECT s.cycle_id,
                    MIN(julianday(e.date_lo) - julianday(s.date_hi)) AS env_lo,
                    MAX(julianday(e.date_hi) - julianday(s.date_lo)) AS env_hi,
                    COUNT(*) AS n_pairs
             FROM s JOIN e ON e.cycle_id = s.cycle_id
             WHERE s.status = 'D' AND e.status = 'D'
             GROUP BY s.cycle_id)
SELECT c.cycle_id,
       'T1' AS indicator,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_point) - julianday(s1.date_point) AS INTEGER) END AS value,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_lo) - julianday(s1.date_hi) AS INTEGER) END AS precision_lo,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_hi) - julianday(s1.date_lo) AS INTEGER) END AS precision_hi,
       CAST(env.env_lo AS INTEGER) AS envelope_lo,
       CAST(env.env_hi AS INTEGER) AS envelope_hi,
       COALESCE(env.n_pairs, 0) AS n_source_pairs,
       COALESCE(s1.status, '-') || '/' || COALESCE(e1.status, '-') AS end_status,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN s1.date_point || ' -> ' || e1.date_point
            ELSE 'not computable: develop_validate=' || COALESCE(s1.status, '-') ||
                 ', deploy_start=' || COALESCE(e1.status, '-') END AS note
FROM c
LEFT JOIN s1  ON s1.cycle_id  = c.cycle_id
LEFT JOIN e1  ON e1.cycle_id  = c.cycle_id
LEFT JOIN env ON env.cycle_id = c.cycle_id
ORDER BY c.cycle_id;

-- name: T2
-- Evaluation start -> evaluation end (events 3 and 4). Slide 7 definition; replaces approval->start.
WITH c  AS (SELECT DISTINCT cycle_id FROM event),
     s  AS (SELECT * FROM event WHERE event_type = 'deploy_start'),
     e  AS (SELECT * FROM event WHERE event_type = 'evaluation_end'),
     s1 AS (SELECT * FROM s WHERE candidate_rank = (SELECT MIN(candidate_rank) FROM s x WHERE x.cycle_id = s.cycle_id)),
     e1 AS (SELECT * FROM e WHERE candidate_rank = (SELECT MIN(candidate_rank) FROM e x WHERE x.cycle_id = e.cycle_id)),
     env AS (SELECT s.cycle_id,
                    MIN(julianday(e.date_lo) - julianday(s.date_hi)) AS env_lo,
                    MAX(julianday(e.date_hi) - julianday(s.date_lo)) AS env_hi,
                    COUNT(*) AS n_pairs
             FROM s JOIN e ON e.cycle_id = s.cycle_id
             WHERE s.status = 'D' AND e.status = 'D'
             GROUP BY s.cycle_id)
SELECT c.cycle_id,
       'T2' AS indicator,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_point) - julianday(s1.date_point) AS INTEGER) END AS value,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_lo) - julianday(s1.date_hi) AS INTEGER) END AS precision_lo,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_hi) - julianday(s1.date_lo) AS INTEGER) END AS precision_hi,
       CAST(env.env_lo AS INTEGER) AS envelope_lo,
       CAST(env.env_hi AS INTEGER) AS envelope_hi,
       COALESCE(env.n_pairs, 0) AS n_source_pairs,
       COALESCE(s1.status, '-') || '/' || COALESCE(e1.status, '-') AS end_status,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN s1.date_point || ' -> ' || e1.date_point
            ELSE 'not computable: deploy_start=' || COALESCE(s1.status, '-') ||
                 ', evaluation_end=' || COALESCE(e1.status, '-') END AS note
FROM c
LEFT JOIN s1  ON s1.cycle_id  = c.cycle_id
LEFT JOIN e1  ON e1.cycle_id  = c.cycle_id
LEFT JOIN env ON env.cycle_id = c.cycle_id
ORDER BY c.cycle_id;

-- name: T3
-- Evaluation end -> dissemination (events 4 and 5).
WITH c  AS (SELECT DISTINCT cycle_id FROM event),
     s  AS (SELECT * FROM event WHERE event_type = 'evaluation_end'),
     e  AS (SELECT * FROM event WHERE event_type = 'disseminate'),
     s1 AS (SELECT * FROM s WHERE candidate_rank = (SELECT MIN(candidate_rank) FROM s x WHERE x.cycle_id = s.cycle_id)),
     e1 AS (SELECT * FROM e WHERE candidate_rank = (SELECT MIN(candidate_rank) FROM e x WHERE x.cycle_id = e.cycle_id)),
     env AS (SELECT s.cycle_id,
                    MIN(julianday(e.date_lo) - julianday(s.date_hi)) AS env_lo,
                    MAX(julianday(e.date_hi) - julianday(s.date_lo)) AS env_hi,
                    COUNT(*) AS n_pairs
             FROM s JOIN e ON e.cycle_id = s.cycle_id
             WHERE s.status = 'D' AND e.status = 'D'
             GROUP BY s.cycle_id)
SELECT c.cycle_id,
       'T3' AS indicator,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_point) - julianday(s1.date_point) AS INTEGER) END AS value,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_lo) - julianday(s1.date_hi) AS INTEGER) END AS precision_lo,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_hi) - julianday(s1.date_lo) AS INTEGER) END AS precision_hi,
       CAST(env.env_lo AS INTEGER) AS envelope_lo,
       CAST(env.env_hi AS INTEGER) AS envelope_hi,
       COALESCE(env.n_pairs, 0) AS n_source_pairs,
       COALESCE(s1.status, '-') || '/' || COALESCE(e1.status, '-') AS end_status,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN s1.date_point || ' -> ' || e1.date_point
            ELSE 'not computable: evaluation_end=' || COALESCE(s1.status, '-') ||
                 ', disseminate=' || COALESCE(e1.status, '-') END AS note
FROM c
LEFT JOIN s1  ON s1.cycle_id  = c.cycle_id
LEFT JOIN e1  ON e1.cycle_id  = c.cycle_id
LEFT JOIN env ON env.cycle_id = c.cycle_id
ORDER BY c.cycle_id;

-- name: T4
-- Registration lag = trial start minus registration date, both from the registry record. Positive = registered before start.
WITH c  AS (SELECT DISTINCT cycle_id FROM event),
     s  AS (SELECT * FROM event WHERE event_type = 'register' AND source_kind = 'registry'),
     e  AS (SELECT * FROM event WHERE event_type = 'deploy_start' AND source_kind = 'registry'),
     s1 AS (SELECT * FROM s WHERE candidate_rank = (SELECT MIN(candidate_rank) FROM s x WHERE x.cycle_id = s.cycle_id)),
     e1 AS (SELECT * FROM e WHERE candidate_rank = (SELECT MIN(candidate_rank) FROM e x WHERE x.cycle_id = e.cycle_id)),
     env AS (SELECT s.cycle_id,
                    MIN(julianday(e.date_lo) - julianday(s.date_hi)) AS env_lo,
                    MAX(julianday(e.date_hi) - julianday(s.date_lo)) AS env_hi,
                    COUNT(*) AS n_pairs
             FROM s JOIN e ON e.cycle_id = s.cycle_id
             WHERE s.status = 'D' AND e.status = 'D'
             GROUP BY s.cycle_id)
SELECT c.cycle_id,
       'T4' AS indicator,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_point) - julianday(s1.date_point) AS INTEGER) END AS value,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_lo) - julianday(s1.date_hi) AS INTEGER) END AS precision_lo,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN CAST(julianday(e1.date_hi) - julianday(s1.date_lo) AS INTEGER) END AS precision_hi,
       CAST(env.env_lo AS INTEGER) AS envelope_lo,
       CAST(env.env_hi AS INTEGER) AS envelope_hi,
       COALESCE(env.n_pairs, 0) AS n_source_pairs,
       COALESCE(s1.status, '-') || '/' || COALESCE(e1.status, '-') AS end_status,
       CASE WHEN s1.status = 'D' AND e1.status = 'D'
            THEN s1.date_point || ' -> ' || e1.date_point
            ELSE 'not computable: register=' || COALESCE(s1.status, '-') ||
                 ', deploy_start=' || COALESCE(e1.status, '-') END AS note
FROM c
LEFT JOIN s1  ON s1.cycle_id  = c.cycle_id
LEFT JOIN e1  ON e1.cycle_id  = c.cycle_id
LEFT JOIN env ON env.cycle_id = c.cycle_id
ORDER BY c.cycle_id;

-- name: C1
-- Did the cycle close with a post-evaluation step? Event 6 present (D or u), with its kind.
WITH c AS (SELECT DISTINCT cycle_id FROM event),
     r AS (SELECT * FROM event WHERE event_type = 'reassess' AND candidate_rank = 1)
SELECT c.cycle_id, 'C1' AS indicator,
       CASE WHEN r.status IN ('D', 'u') THEN 'yes' ELSE 'unknown' END AS value,
       r.outcome AS kind,
       COALESCE(r.status, '-') AS end_status,
       CASE WHEN r.event_id IS NULL THEN 'no reassess event in public records'
            ELSE r.date_point || ' (' || r.source_id || ': ' || r.date_basis || ')' END AS note
FROM c LEFT JOIN r ON r.cycle_id = c.cycle_id
ORDER BY c.cycle_id;

-- name: R1
-- Evaluation design tier of the primary evaluation (registry design fields).
SELECT o.cycle_id, 'R1' AS indicator,
       json_extract(o.attributes, '$.design_tier') AS value,
       json_extract(o.attributes, '$.allocation') || ' / ' ||
       json_extract(o.attributes, '$.intervention_model') AS note
FROM object o
WHERE o.object_type = 'evaluation' AND json_extract(o.attributes, '$.role') = 'primary'
ORDER BY o.cycle_id;

-- name: S1
-- Tool still in use or revised after evaluation? Any reassess record dated after evaluation end.
WITH c AS (SELECT DISTINCT cycle_id FROM event),
     ee AS (SELECT cycle_id, date_point FROM event WHERE event_type = 'evaluation_end' AND candidate_rank = 1),
     r AS (SELECT ra.* FROM event ra JOIN ee ON ee.cycle_id = ra.cycle_id
           WHERE ra.event_type = 'reassess' AND ra.status = 'D' AND ra.date_point > ee.date_point)
SELECT c.cycle_id, 'S1' AS indicator,
       CASE WHEN SUM(r.outcome LIKE '%retire%') > 0 THEN 'no'
            WHEN SUM(r.outcome LIKE '%revise%' OR r.outcome LIKE '%continue%') > 0 THEN 'yes'
            ELSE 'unknown' END AS value,
       COUNT(r.event_id) AS n_records,
       MAX(r.date_point) AS latest_evidence,
       GROUP_CONCAT(r.source_id || '=' || COALESCE(r.outcome, '?'), '; ') AS note
FROM c LEFT JOIN r ON r.cycle_id = c.cycle_id
GROUP BY c.cycle_id
ORDER BY c.cycle_id;

-- name: OBS
-- Observability: best status reached by each core event type in public records.
WITH types(event_type, step) AS (VALUES ('develop_validate', 1), ('review', 2), ('deploy_start', 3),
                                        ('evaluation_end', 4), ('disseminate', 5), ('reassess', 6)),
     c AS (SELECT DISTINCT cycle_id FROM event)
SELECT c.cycle_id, t.step, t.event_type,
       COALESCE(e.status, '-') AS status,
       e.date_point, e.precision, e.source_id, e.date_basis,
       (SELECT COUNT(*) FROM event x WHERE x.cycle_id = c.cycle_id AND x.event_type = t.event_type) AS n_candidates
FROM c CROSS JOIN types t
LEFT JOIN event e ON e.cycle_id = c.cycle_id AND e.event_type = t.event_type AND e.candidate_rank = 1
ORDER BY c.cycle_id, t.step;
