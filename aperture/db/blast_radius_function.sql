CREATE OR REPLACE FUNCTION cmdb.get_blast_radius(start_ci UUID, depth_limit INT DEFAULT 5)
RETURNS TABLE(ci_id UUID, depth INT, path UUID[]) AS $$
    WITH RECURSIVE blast AS (
        SELECT r.child_ci_id AS ci_id, 1 AS depth, ARRAY[r.parent_ci_id, r.child_ci_id] AS path
        FROM cmdb.ci_relationships r
        WHERE r.parent_ci_id = start_ci

        UNION ALL

        SELECT r.child_ci_id, b.depth + 1, b.path || r.child_ci_id
        FROM cmdb.ci_relationships r
        JOIN blast b ON r.parent_ci_id = b.ci_id
        WHERE b.depth < depth_limit
          AND NOT r.child_ci_id = ANY(b.path)
    )
    SELECT * FROM blast;
$$ LANGUAGE sql STABLE;
