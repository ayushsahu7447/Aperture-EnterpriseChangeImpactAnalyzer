-- ============================================================
-- TEAMS
-- ============================================================
INSERT INTO org.teams (team_id, team_name, department) VALUES
('10000000-0000-0000-0000-000000000001', 'FinOps Analytics', 'Finance'),
('10000000-0000-0000-0000-000000000002', 'ML Platform', 'Data Science'),
('10000000-0000-0000-0000-000000000003', 'Customer Platform', 'Engineering'),
('10000000-0000-0000-0000-000000000004', 'Data Governance', 'IT Governance'),
('10000000-0000-0000-0000-000000000005', 'Fraud & Risk', 'Risk'),
('10000000-0000-0000-0000-000000000006', 'DevOps/SRE', 'Engineering');

-- ============================================================
-- EMPLOYEES
-- ============================================================
INSERT INTO org.employees (employee_id, name, email, team_id, role) VALUES
('20000000-0000-0000-0000-000000000001', 'Priya Sharma', 'priya.sharma@northstar.com', '10000000-0000-0000-0000-000000000001', 'Analytics Lead'),
('20000000-0000-0000-0000-000000000002', 'Daniel Cho', 'daniel.cho@northstar.com', '10000000-0000-0000-0000-000000000002', 'ML Platform Eng'),
('20000000-0000-0000-0000-000000000003', 'Amara Okafor', 'amara.okafor@northstar.com', '10000000-0000-0000-0000-000000000003', 'Platform Owner'),
('20000000-0000-0000-0000-000000000004', 'Ravi Patel', 'ravi.patel@northstar.com', '10000000-0000-0000-0000-000000000005', 'Fraud Risk Analyst');

-- ============================================================
-- CONFIGURATION ITEMS (the core dependency graph)
-- ============================================================
INSERT INTO cmdb.configuration_items (ci_id, name, ci_type, business_service, criticality_tier, owner_team_id, last_verified_at) VALUES
('30000000-0000-0000-0000-000000000001', 'customers_table',          'database',  'Customer Data Platform', 1, '10000000-0000-0000-0000-000000000003', now() - interval '2 days'),
('30000000-0000-0000-0000-000000000002', 'Finance Revenue Dashboard','dashboard', 'Finance Reporting',      1, '10000000-0000-0000-0000-000000000001', now() - interval '5 days'),
('30000000-0000-0000-0000-000000000003', 'Fraud Detection Model',   'ml_model',  'Risk & Fraud',           1, '10000000-0000-0000-0000-000000000005', now() - interval '1 days'),
('30000000-0000-0000-0000-000000000004', 'Customer 360 API',        'api',       'Customer Platform',      2, '10000000-0000-0000-0000-000000000003', now() - interval '10 days'),
('30000000-0000-0000-0000-000000000005', 'Legacy Reporting Job',    'application','Legacy Ops',            3, '10000000-0000-0000-0000-000000000004', now() - interval '145 days'),
('30000000-0000-0000-0000-000000000006', 'Order Service',           'application','Order Management',      2, '10000000-0000-0000-0000-000000000003', now() - interval '7 days'),
('30000000-0000-0000-0000-000000000007', 'Payment Gateway',         'application','Payments',               1, '10000000-0000-0000-0000-000000000006', now() - interval '3 days');

-- ============================================================
-- RELATIONSHIPS (includes a deliberate cycle: Order Service <-> Payment Gateway)
-- ============================================================
INSERT INTO cmdb.ci_relationships (relationship_id, parent_ci_id, child_ci_id, relationship_type) VALUES
('31000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000002', 'feeds'),
('31000000-0000-0000-0000-000000000002', '30000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000003', 'feeds'),
('31000000-0000-0000-0000-000000000003', '30000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000004', 'depends_on'),
('31000000-0000-0000-0000-000000000004', '30000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000005', 'feeds'),
('31000000-0000-0000-0000-000000000005', '30000000-0000-0000-0000-000000000004', '30000000-0000-0000-0000-000000000006', 'depends_on'),
('31000000-0000-0000-0000-000000000006', '30000000-0000-0000-0000-000000000006', '30000000-0000-0000-0000-000000000007', 'depends_on'),
('31000000-0000-0000-0000-000000000007', '30000000-0000-0000-0000-000000000007', '30000000-0000-0000-0000-000000000006', 'depends_on');

-- ============================================================
-- DATA PLATFORM (lineage)
-- ============================================================
INSERT INTO data_platform.tables_catalog (table_id, schema_name, table_name, row_count, last_updated, linked_ci_id) VALUES
('40000000-0000-0000-0000-000000000001', 'public', 'customers', 2500000, now() - interval '2 days', '30000000-0000-0000-0000-000000000001');

INSERT INTO data_platform.columns_catalog (column_id, table_id, column_name, data_type) VALUES
('41000000-0000-0000-0000-000000000001', '40000000-0000-0000-0000-000000000001', 'customer_id', 'INTEGER'),
('41000000-0000-0000-0000-000000000002', '40000000-0000-0000-0000-000000000001', 'email', 'VARCHAR');

INSERT INTO data_platform.dashboards (dashboard_id, name, tool, active_users_30d, linked_table_id, linked_ci_id) VALUES
('43000000-0000-0000-0000-000000000001', 'Q3 Revenue by Region', 'Tableau', 312, '40000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000002');

-- ============================================================
-- RACI MATRIX
-- ============================================================
INSERT INTO org.raci_matrix (raci_id, ci_id, team_id, raci_role) VALUES
('50000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000002', '10000000-0000-0000-0000-000000000001', 'Accountable'),
('50000000-0000-0000-0000-000000000002', '30000000-0000-0000-0000-000000000003', '10000000-0000-0000-0000-000000000002', 'Responsible'),
('50000000-0000-0000-0000-000000000003', '30000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000003', 'Accountable'),
('50000000-0000-0000-0000-000000000004', '30000000-0000-0000-0000-000000000003', '10000000-0000-0000-0000-000000000005', 'Accountable');

-- ============================================================
-- HISTORICAL CHANGE REQUESTS + INCIDENTS (feeds risk scoring)
-- ============================================================
INSERT INTO ops.change_requests (cr_id, title, description, affected_ci_id, created_at, status) VALUES
('60000000-0000-0000-0000-000000000001', 'Migrate email column encoding', 'UTF-8 migration on customers table', '30000000-0000-0000-0000-000000000001', now() - interval '200 days', 'closed'),
('60000000-0000-0000-0000-000000000002', 'Add index to customer_id', 'Performance improvement', '30000000-0000-0000-0000-000000000001', now() - interval '90 days', 'closed');

INSERT INTO ops.incidents (incident_id, related_cr_id, ci_id, severity, resolved_hours, root_cause) VALUES
('61000000-0000-0000-0000-000000000001', '60000000-0000-0000-0000-000000000001', '30000000-0000-0000-0000-000000000002', 'P2', 6.5, 'Dashboard query broke due to encoding mismatch'),
('61000000-0000-0000-0000-000000000002', '60000000-0000-0000-0000-000000000002', '30000000-0000-0000-0000-000000000003', 'P2', 4.0, 'Fraud model feature pipeline failed silently for 4 hours');
