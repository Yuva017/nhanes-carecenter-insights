CREATE TEMP TABLE participant_wide (participant_id integer, age_years integer,
                                    cycle_id integer, period_label text);
INSERT INTO participant_wide VALUES
    (101, 23, 10, '2015–2016'), (102, 45, 10, '2015–2016'),
    (103, NULL, 11, '2017–2018'), (104, 62, 11, '2017–2018');

WITH RECURSIVE
fd(lhs, rhs) AS (VALUES ('participant_id', 'cycle_id'),
                        ('participant_id', 'age_years'),
                        ('cycle_id', 'period_label')),
closure(attribute) AS (
    VALUES ('participant_id'::text)
    UNION
    SELECT fd.rhs FROM closure JOIN fd ON fd.lhs = closure.attribute
)
SELECT attribute AS participant_key_closure FROM closure ORDER BY 1;

SELECT cycle_id
FROM participant_wide
GROUP BY cycle_id
HAVING COUNT(DISTINCT period_label) > 1;

WITH reconstructed AS (
    SELECT p.participant_id, p.age_years, c.cycle_id, c.period_label
    FROM (SELECT DISTINCT participant_id, age_years, cycle_id FROM participant_wide) AS p
    JOIN (SELECT DISTINCT cycle_id, period_label FROM participant_wide) AS c USING (cycle_id)
)
SELECT 'missing' AS discrepancy, d.*
FROM (SELECT * FROM participant_wide EXCEPT SELECT * FROM reconstructed) AS d
UNION ALL
SELECT 'extra', d.*
FROM (SELECT * FROM reconstructed EXCEPT SELECT * FROM participant_wide) AS d;

WITH ids AS (SELECT DISTINCT participant_id, cycle_id FROM participant_wide),
     ages AS (SELECT DISTINCT cycle_id, age_years FROM participant_wide),
     recombined AS (SELECT participant_id, cycle_id, age_years FROM ids JOIN ages USING (cycle_id))
SELECT * FROM recombined
EXCEPT SELECT participant_id, cycle_id, age_years FROM participant_wide;

CREATE TEMP TABLE advisor_unit (advisor text PRIMARY KEY, unit text NOT NULL);
CREATE TEMP TABLE advising (
    person integer NOT NULL,
    unit text NOT NULL,
    advisor text NOT NULL,
    PRIMARY KEY (person, unit),
    UNIQUE (person, advisor)
);
INSERT INTO advisor_unit VALUES ('a', 'nutrition'), ('b', 'survey');
INSERT INTO advising VALUES (101, 'nutrition', 'a'), (101, 'survey', 'b');
SELECT a.* FROM advising AS a JOIN advisor_unit AS u USING (advisor) WHERE a.unit <> u.unit;
SELECT a.person, a.advisor, u.unit
FROM (SELECT DISTINCT person, advisor FROM advising) AS a JOIN advisor_unit AS u USING (advisor);

WITH analytes AS (SELECT DISTINCT participant_id, analyte_code FROM chemical_result),
     medications AS (SELECT DISTINCT participant_id, drug_code FROM medication_entry)
SELECT participant_id, analyte_code, drug_code
FROM analytes JOIN medications USING (participant_id)
ORDER BY participant_id, analyte_code, drug_code;
