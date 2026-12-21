BEGIN;
CREATE TABLE auth.sales_members (
 user_id uuid PRIMARY KEY REFERENCES auth.users(user_id) ON DELETE CASCADE,
 job text NOT NULL CHECK(job IN ('sales','manager','finance','planner')),
 team text NOT NULL CHECK(length(trim(team)) BETWEEN 1 AND 80)
);
GRANT SELECT,INSERT,UPDATE,DELETE ON auth.sales_members TO mcp_writer;
CREATE VIEW auth.sales_assignments AS
SELECT m.user_id,m.job,m.team,CASE WHEN m.job IN ('sales','manager') THEN
 ARRAY(SELECT u.username FROM auth.sales_members a JOIN auth.users u USING(user_id)
       WHERE a.team=m.team AND a.job IN ('sales','manager') AND u.is_active AND u.role='operator')
 END AS owners
FROM auth.sales_members m JOIN auth.users u USING(user_id) WHERE u.role='operator';
GRANT SELECT ON auth.sales_assignments TO mcp_writer;
COMMIT;
