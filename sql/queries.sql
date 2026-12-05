-- Reference queries (filters + joins + window functions). Run with psql.

-- 1) Top 3 companies per source by active listings (window function + join)
SELECT source, company, active_jobs FROM (
  SELECT j.source, c.name AS company, count(*) AS active_jobs,
         row_number() OVER (PARTITION BY j.source ORDER BY count(*) DESC) AS rn
  FROM jobs j JOIN companies c ON c.id = j.company_id
  WHERE j.is_active GROUP BY j.source, c.name
) t WHERE rn <= 3 ORDER BY source, active_jobs DESC;

-- 2) A user's skill affinity from implicit feedback (unnest + join + weights)
SELECT lower(s) AS skill,
       sum(CASE f.event_type WHEN 'save' THEN 2 WHEN 'click' THEN 1 WHEN 'dismiss' THEN -2 ELSE 0 END) AS affinity
FROM feedback_events f
JOIN jobs j ON j.id = f.job_id, unnest(j.skills) AS s
WHERE f.user_id = 'demo-user'
GROUP BY lower(s) ORDER BY affinity DESC;

-- 3) Latest feedback event per (user, job) (DISTINCT ON)
SELECT DISTINCT ON (user_id, job_id) user_id, job_id, event_type, created_at
FROM feedback_events ORDER BY user_id, job_id, created_at DESC;

-- 4) Freshness percentile of active jobs within each company (window function)
SELECT c.name, j.title, j.posted_at,
       percent_rank() OVER (PARTITION BY c.id ORDER BY j.posted_at) AS freshness_pct
FROM jobs j JOIN companies c ON c.id = j.company_id
WHERE j.is_active AND j.posted_at IS NOT NULL;

-- 5) Hybrid search entirely in SQL: full-text + vector merged with reciprocal rank fusion
--    psql -v qvec='[0.1,0.2,...]' -v tsq="python | backend"
WITH fts AS (
  SELECT id, row_number() OVER (ORDER BY rank DESC) AS r FROM (
    SELECT j.id, ts_rank_cd(j.tsv, q) AS rank
    FROM jobs j, to_tsquery('english', :'tsq') q
    WHERE j.is_active AND j.tsv @@ q ORDER BY rank DESC LIMIT 50) s
), vec AS (
  SELECT id, row_number() OVER (ORDER BY d) AS r FROM (
    SELECT id, embedding <=> :'qvec'::vector AS d FROM jobs
    WHERE is_active AND embedding IS NOT NULL ORDER BY d LIMIT 50) s
)
SELECT COALESCE(f.id, v.id) AS id,
       COALESCE(1.0 / (60 + f.r), 0) + COALESCE(1.0 / (60 + v.r), 0) AS rrf_score
FROM fts f FULL OUTER JOIN vec v ON f.id = v.id
ORDER BY rrf_score DESC LIMIT 10;
