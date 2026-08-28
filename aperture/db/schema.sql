-- ============================================================
-- APERTURE DATABASE — NorthStar Retail Enterprise Data Model
-- ============================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS cmdb;
CREATE SCHEMA IF NOT EXISTS data_platform;
CREATE SCHEMA IF NOT EXISTS org;
CREATE SCHEMA IF NOT EXISTS ops;
CREATE SCHEMA IF NOT EXISTS audit;

-- ============================================================
-- SCHEMA: org (Teams / Ownership / RACI)
-- ============================================================
CREATE TABLE org.teams (
    team_id UUID PRIMARY KEY,
    team_name VARCHAR(150) NOT NULL,
    department VARCHAR(100)
);

CREATE TABLE org.employees (
    employee_id UUID PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    email VARCHAR(150) UNIQUE,
    team_id UUID REFERENCES org.teams(team_id),
    role VARCHAR(100)
);

-- ============================================================
-- SCHEMA: cmdb (Configuration Management)
-- ============================================================
CREATE TABLE cmdb.configuration_items (
    ci_id UUID PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    ci_type VARCHAR(50) NOT NULL,
    business_service VARCHAR(200),
    criticality_tier INT CHECK (criticality_tier IN (1,2,3)),
    owner_team_id UUID REFERENCES org.teams(team_id),
    last_verified_at TIMESTAMP,
    source_system VARCHAR(50) DEFAULT 'servicenow'
);

CREATE TABLE cmdb.ci_relationships (
    relationship_id UUID PRIMARY KEY,
    parent_ci_id UUID REFERENCES cmdb.configuration_items(ci_id),
    child_ci_id UUID REFERENCES cmdb.configuration_items(ci_id),
    relationship_type VARCHAR(100),
    confidence_score FLOAT DEFAULT 1.0
);

CREATE INDEX idx_rel_parent ON cmdb.ci_relationships(parent_ci_id);
CREATE INDEX idx_rel_child ON cmdb.ci_relationships(child_ci_id);

-- ============================================================
-- SCHEMA: data_platform (Lineage)
-- ============================================================
CREATE TABLE data_platform.tables_catalog (
    table_id UUID PRIMARY KEY,
    schema_name VARCHAR(100),
    table_name VARCHAR(100),
    row_count BIGINT,
    last_updated TIMESTAMP,
    linked_ci_id UUID REFERENCES cmdb.configuration_items(ci_id)
);

CREATE TABLE data_platform.columns_catalog (
    column_id UUID PRIMARY KEY,
    table_id UUID REFERENCES data_platform.tables_catalog(table_id),
    column_name VARCHAR(100),
    data_type VARCHAR(50)
);

CREATE TABLE data_platform.lineage_edges (
    edge_id UUID PRIMARY KEY,
    source_column_id UUID REFERENCES data_platform.columns_catalog(column_id),
    target_column_id UUID REFERENCES data_platform.columns_catalog(column_id),
    transformation_type VARCHAR(100),
    pipeline_name VARCHAR(200)
);

CREATE TABLE data_platform.dashboards (
    dashboard_id UUID PRIMARY KEY,
    name VARCHAR(200),
    tool VARCHAR(50),
    active_users_30d INT,
    linked_table_id UUID REFERENCES data_platform.tables_catalog(table_id),
    linked_ci_id UUID REFERENCES cmdb.configuration_items(ci_id)
);

-- ============================================================
-- SCHEMA: org.raci_matrix
-- ============================================================
CREATE TABLE org.raci_matrix (
    raci_id UUID PRIMARY KEY,
    ci_id UUID REFERENCES cmdb.configuration_items(ci_id),
    team_id UUID REFERENCES org.teams(team_id),
    raci_role VARCHAR(20)
);

CREATE INDEX idx_raci_ci ON org.raci_matrix(ci_id);

-- ============================================================
-- SCHEMA: ops (Change Requests / Incidents — historical risk signal)
-- ============================================================
CREATE TABLE ops.change_requests (
    cr_id UUID PRIMARY KEY,
    title VARCHAR(300),
    description TEXT,
    affected_ci_id UUID REFERENCES cmdb.configuration_items(ci_id),
    created_at TIMESTAMP,
    status VARCHAR(50)
);

CREATE TABLE ops.incidents (
    incident_id UUID PRIMARY KEY,
    related_cr_id UUID REFERENCES ops.change_requests(cr_id),
    ci_id UUID REFERENCES cmdb.configuration_items(ci_id),
    severity VARCHAR(20),
    resolved_hours FLOAT,
    root_cause TEXT
);

CREATE INDEX idx_incidents_ci ON ops.incidents(ci_id);

-- ============================================================
-- SCHEMA: audit (Aperture's governance log)
-- ============================================================
CREATE TABLE audit.action_log (
    log_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    timestamp TIMESTAMP DEFAULT now(),
    user_email VARCHAR(150),
    tool_called VARCHAR(100),
    parameters JSONB,
    result_summary TEXT,
    scope_used VARCHAR(100)
);
