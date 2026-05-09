/*
  Patient Readmission Analytics — illustrative SQL playbook

  Table: patient_admissions

  Disclaimer: Completely synthetic inpatient stays for education/portfolio demos.
*/

-- -----------------------------------------------------------------------------
-- 1) Total distinct patients (+ total stays for denominators downstream)
-- -----------------------------------------------------------------------------
SELECT COUNT(DISTINCT patient_id) AS total_patients,
       COUNT(*)                    AS total_stays
FROM patient_admissions;


-- -----------------------------------------------------------------------------
-- 2) Readmission percentage across the modeled cohort ('Yes' = readmitted ≤30 days)
-- -----------------------------------------------------------------------------
SELECT ROUND(
               100.0 * SUM(CASE WHEN readmitted_within_30_days = 'Yes' THEN 1 ELSE 0 END)
                   / CAST(COUNT(*) AS REAL),
               2
           ) AS readmission_percentage
FROM patient_admissions;


-- -----------------------------------------------------------------------------
-- 3) Department-wise readmission tallies (+ simple rate for quick comparisons)
-- -----------------------------------------------------------------------------
SELECT department,
       SUM(CASE WHEN readmitted_within_30_days = 'Yes' THEN 1 ELSE 0 END) AS readmitted_stays,
       COUNT(*)                                                           AS stays,
       ROUND(
               100.0 * SUM(CASE WHEN readmitted_within_30_days = 'Yes' THEN 1 ELSE 0 END)
                   / CAST(COUNT(*) AS REAL),
               2
           )                                                               AS pct_readmitted
FROM patient_admissions
GROUP BY department
ORDER BY readmitted_stays DESC;


-- -----------------------------------------------------------------------------
-- 4) Average length of stay for throughput / utilization storytelling
--      (Median is easy to add in pandas/Streamlit filters if you need richer stats.)
-- -----------------------------------------------------------------------------
SELECT ROUND(AVG(length_of_stay), 2) AS avg_length_of_stay
FROM patient_admissions;


-- -----------------------------------------------------------------------------
-- 5) Top diagnoses driving modeled readmissions (ranked by raw Yes-count)
-- -----------------------------------------------------------------------------
SELECT diagnosis,
       SUM(CASE WHEN readmitted_within_30_days = 'Yes' THEN 1 ELSE 0 END) AS readmitted_episodes,
       COUNT(*)                                                           AS episodes,
       ROUND(
               100.0 * SUM(CASE WHEN readmitted_within_30_days = 'Yes' THEN 1 ELSE 0 END)
                   / CAST(COUNT(*) AS REAL),
               2
           )                                                               AS pct_readmitted
FROM patient_admissions
GROUP BY diagnosis
ORDER BY readmitted_episodes DESC, pct_readmitted DESC;
