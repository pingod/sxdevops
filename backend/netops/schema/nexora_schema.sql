-- 由 tools/nexora_schema_snapshot.py 生成
-- 由 SxDevOps 吸收 NEXORA 的基线 schema；不要手工编辑。
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
--
-- PostgreSQL database dump
--


-- Dumped from database version 18.6 (Debian 18.6-1.pgdg12+2)
-- Dumped by pg_dump version 18.6 (Debian 18.6-1.pgdg12+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: pg_trgm; Type: EXTENSION; Schema: -; Owner: -
--



--
-- Name: EXTENSION pg_trgm; Type: COMMENT; Schema: -; Owner: -
--



--
-- Name: vector; Type: EXTENSION; Schema: -; Owner: -
--



--
-- Name: EXTENSION vector; Type: COMMENT; Schema: -; Owner: -
--



--
-- Name: bump_locator_topology_generation(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.bump_locator_topology_generation() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
            INSERT INTO locator_dependency_generations
                (dependency_key, scope, generation, updated_at)
            VALUES ('topology:global', 'global', 1, clock_timestamp())
            ON CONFLICT (dependency_key) DO UPDATE
               SET generation = locator_dependency_generations.generation + 1,
                   updated_at = clock_timestamp();
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $$;


--
-- Name: fn_sync_alert_events_delete(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_sync_alert_events_delete() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                DELETE FROM alarms WHERE id = OLD.id;
                RETURN OLD;
            END;
            $$;


--
-- Name: fn_sync_alert_events_insert(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_sync_alert_events_insert() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                INSERT INTO alarms (id, device_id, severity, source, alarm_type, alarm_time, clear_time, status)
                VALUES (NEW.id, NEW.device_id, NEW.severity, NEW.source, NEW.title, NEW.created_at, NEW.resolved_at, NEW.workflow_status);
                RETURN NEW;
            END;
            $$;


--
-- Name: fn_sync_alert_events_update(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_sync_alert_events_update() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                UPDATE alarms SET
                    device_id = NEW.device_id,
                    severity = NEW.severity,
                    source = NEW.source,
                    alarm_type = NEW.title,
                    alarm_time = NEW.created_at,
                    clear_time = NEW.resolved_at,
                    status = NEW.workflow_status
                WHERE id = NEW.id;
                RETURN NEW;
            END;
            $$;


--
-- Name: fn_sync_audit_events_insert(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_sync_audit_events_insert() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                INSERT INTO events (event_id, event_type, event_source, event_time, payload)
                VALUES (NEW.id, NEW.event_type, NEW.category, NEW.created_at, json_build_object(
                    'status', NEW.status,
                    'actor_username', NEW.actor_username,
                    'actor_role', NEW.actor_role,
                    'summary', NEW.summary
                )::text);
                RETURN NEW;
            END;
            $$;


--
-- Name: fn_sync_config_snapshots_delete(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_sync_config_snapshots_delete() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                DELETE FROM config_backups WHERE id = OLD.id;
                RETURN OLD;
            END;
            $$;


--
-- Name: fn_sync_config_snapshots_insert(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_sync_config_snapshots_insert() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                INSERT INTO config_backups (id, device_id, config_type, backup_time, file_path, config_hash)
                VALUES (NEW.id, NEW.device_id, 'running', NEW.timestamp, NEW.file_path, COALESCE(NEW.tag, ''));
                RETURN NEW;
            END;
            $$;


--
-- Name: fn_sync_config_snapshots_update(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_sync_config_snapshots_update() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                UPDATE config_backups SET
                    device_id = NEW.device_id,
                    backup_time = NEW.timestamp,
                    file_path = NEW.file_path,
                    config_hash = COALESCE(NEW.tag, '')
                WHERE id = NEW.id;
                RETURN NEW;
            END;
            $$;


--
-- Name: fn_sync_jobs_insert(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_sync_jobs_insert() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                INSERT INTO discovery_jobs (id, job_type, target, status, start_time, finish_time, result)
                VALUES (NEW.id, 'job', COALESCE(NEW.device_id, ''), NEW.status, NEW.created_at, NEW.created_at, json_build_object(
                    'task_name', NEW.task_name,
                    'output', NEW.output
                )::text);
                RETURN NEW;
            END;
            $$;


--
-- Name: fn_sync_jobs_update(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_sync_jobs_update() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                UPDATE discovery_jobs SET
                    status = NEW.status,
                    result = json_build_object(
                        'task_name', NEW.task_name,
                        'output', NEW.output
                    )::text
                WHERE id = NEW.id;
                RETURN NEW;
            END;
            $$;


--
-- Name: fn_sync_topo_runs_insert(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_sync_topo_runs_insert() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                INSERT INTO discovery_jobs (id, job_type, target, status, start_time, finish_time, result)
                VALUES (NEW.id, 'discovery', NEW.scope, NEW.status, NEW.started_at, NEW.completed_at, NEW.summary_json);
                RETURN NEW;
            END;
            $$;


--
-- Name: fn_sync_topo_runs_update(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_sync_topo_runs_update() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                UPDATE discovery_jobs SET
                    status = NEW.status,
                    finish_time = NEW.completed_at,
                    result = NEW.summary_json
                WHERE id = NEW.id;
                RETURN NEW;
            END;
            $$;


--
-- Name: fn_telemetry_to_perf_metrics(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_telemetry_to_perf_metrics() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
            BEGIN
                INSERT INTO performance_metrics (id, device_id, metric_name, metric_value, timestamp)
                VALUES (md5(random()::text), NEW.device_id, 'cpu_util', NEW.cpu_util, NEW.ts);
                INSERT INTO performance_metrics (id, device_id, metric_name, metric_value, timestamp)
                VALUES (md5(random()::text), NEW.device_id, 'mem_avail', NEW.mem_avail, NEW.ts);
                INSERT INTO performance_metrics (id, device_id, metric_name, metric_value, timestamp)
                VALUES (md5(random()::text), NEW.device_id, 'cpu_load', NEW.cpu_load, NEW.ts);
                INSERT INTO performance_metrics (id, device_id, metric_name, metric_value, timestamp)
                VALUES (md5(random()::text), NEW.device_id, 'disk_util', NEW.disk_util, NEW.ts);
                RETURN NEW;
            END;
            $$;


--
-- Name: nexora_rag_acl_principals(text); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.nexora_rag_acl_principals(raw text) RETURNS text[]
    LANGUAGE plpgsql IMMUTABLE
    AS $$
DECLARE
    parsed JSONB;
    result TEXT[] := ARRAY[]::TEXT[];
    entry RECORD;
    item JSONB;
    prefix TEXT;
    principal TEXT;
BEGIN
    IF raw IS NULL OR raw = '' THEN
        RETURN ARRAY['*'];
    END IF;
    BEGIN
        parsed := raw::jsonb;
    EXCEPTION WHEN others THEN
        RETURN ARRAY[]::TEXT[];
    END;
    IF jsonb_typeof(parsed) <> 'object' THEN
        RETURN ARRAY[]::TEXT[];
    END IF;
    IF parsed = '{}'::jsonb THEN
        RETURN ARRAY['*'];
    END IF;
    FOR entry IN SELECT e.key AS k, e.value AS v FROM jsonb_each(parsed) AS e LOOP
        prefix := CASE entry.k
            WHEN 'users' THEN 'u:'
            WHEN 'user_ids' THEN 'u:'
            WHEN 'roles' THEN 'r:'
            WHEN 'sites' THEN 's:'
            WHEN 'site_ids' THEN 's:'
            ELSE NULL
        END;
        CONTINUE WHEN prefix IS NULL;
        IF jsonb_typeof(entry.v) = 'array' THEN
            FOR item IN SELECT a.value FROM jsonb_array_elements(entry.v) AS a LOOP
                principal := btrim(item #>> '{}');
                IF principal IS NOT NULL AND principal <> '' THEN
                    result := array_append(result, prefix || principal);
                END IF;
            END LOOP;
        ELSIF jsonb_typeof(entry.v) <> 'null' THEN
            principal := btrim(entry.v #>> '{}');
            IF principal IS NOT NULL AND principal <> '' THEN
                result := array_append(result, prefix || principal);
            END IF;
        END IF;
    END LOOP;
    RETURN result;
END;
$$;


--
-- Name: nexora_rag_acl_principals_sync(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.nexora_rag_acl_principals_sync() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.acl_principals := nexora_rag_acl_principals(NEW.acl_json::text);
    RETURN NEW;
END;
$$;


--
-- Name: nexora_rag_chunk_search_tsv(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.nexora_rag_chunk_search_tsv() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
            NEW.search_tsv := to_tsvector('simple', COALESCE(NEW.search_text, ''));
            RETURN NEW;
        END;
        $$;


--
-- Name: prevent_incident_ticket_event_mutation(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.prevent_incident_ticket_event_mutation() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
            RAISE EXCEPTION 'incident_ticket_events is append-only';
        END;
        $$;


--
-- Name: prevent_itsm_event_mutation(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.prevent_itsm_event_mutation() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
            RAISE EXCEPTION 'ITSM event ledgers are append-only';
        END;
        $$;


--
-- Name: prevent_itsm_published_version_mutation(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.prevent_itsm_published_version_mutation() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
            RAISE EXCEPTION 'published ITSM versions are immutable';
        END;
        $$;


--
-- Name: prevent_scheduled_job_grant_snapshot_mutation(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.prevent_scheduled_job_grant_snapshot_mutation() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'scheduled_job_authorization_grants are immutable audit records';
            END IF;
            IF ROW(
                NEW.grant_id, NEW.job_id, NEW.version, NEW.owner_id, NEW.tenant_id,
                NEW.template_version, NEW.manifest_hash, NEW.grant_json, NEW.valid_until,
                NEW.max_runs, NEW.max_targets, NEW.ticket_source_type, NEW.ticket_id,
                NEW.ticket_number, NEW.ticket_title, NEW.change_order_id,
                NEW.change_order_number, NEW.created_by_id, NEW.approved_by_id, NEW.created_at
            ) IS DISTINCT FROM ROW(
                OLD.grant_id, OLD.job_id, OLD.version, OLD.owner_id, OLD.tenant_id,
                OLD.template_version, OLD.manifest_hash, OLD.grant_json, OLD.valid_until,
                OLD.max_runs, OLD.max_targets, OLD.ticket_source_type, OLD.ticket_id,
                OLD.ticket_number, OLD.ticket_title, OLD.change_order_id,
                OLD.change_order_number, OLD.created_by_id, OLD.approved_by_id, OLD.created_at
            ) THEN
                RAISE EXCEPTION 'scheduled_job_authorization_grants snapshot fields are immutable';
            END IF;
            IF NEW.used_runs < OLD.used_runs OR NEW.used_runs > NEW.max_runs THEN
                RAISE EXCEPTION 'scheduled job grant usage must be monotonic and within quota';
            END IF;
            IF NEW.status IS DISTINCT FROM OLD.status
               AND NOT (OLD.status = 'active' AND NEW.status IN ('revoked', 'expired', 'exhausted', 'superseded')) THEN
                RAISE EXCEPTION 'scheduled job grant status cannot be reopened or moved backwards';
            END IF;
            RETURN NEW;
        END;
        $$;


--
-- Name: prevent_scheduled_job_run_snapshot_mutation(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.prevent_scheduled_job_run_snapshot_mutation() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'scheduled_job_runs are immutable audit records';
            END IF;
            IF ROW(
                NEW.run_id, NEW.run_key, NEW.job_id, NEW.job_name, NEW.job_type,
                NEW.action_type, NEW.trigger_type, NEW.scheduled_for, NEW.grant_id,
                NEW.grant_version, NEW.snapshot_hash, NEW.ticket_source_type,
                NEW.ticket_id, NEW.ticket_number, NEW.ticket_title,
                NEW.change_order_id, NEW.change_order_number, NEW.owner_id,
                NEW.tenant_id, NEW.created_at
            ) IS DISTINCT FROM ROW(
                OLD.run_id, OLD.run_key, OLD.job_id, OLD.job_name, OLD.job_type,
                OLD.action_type, OLD.trigger_type, OLD.scheduled_for, OLD.grant_id,
                OLD.grant_version, OLD.snapshot_hash, OLD.ticket_source_type,
                OLD.ticket_id, OLD.ticket_number, OLD.ticket_title,
                OLD.change_order_id, OLD.change_order_number, OLD.owner_id,
                OLD.tenant_id, OLD.created_at
            ) THEN
                RAISE EXCEPTION 'scheduled job run snapshot fields are immutable';
            END IF;
            IF NEW.status IS DISTINCT FROM OLD.status AND NOT (
                (OLD.status = 'running' AND NEW.status IN ('succeeded', 'failed', 'partial_failure', 'unknown', 'denied', 'skipped'))
                OR (OLD.status = 'unknown' AND NEW.status IN ('succeeded', 'failed', 'partial_failure'))
            ) THEN
                RAISE EXCEPTION 'scheduled job run status transition is invalid';
            END IF;
            RETURN NEW;
        END;
        $$;


--
-- Name: prevent_service_request_change_order_link_mutation(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.prevent_service_request_change_order_link_mutation() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
        BEGIN
            RAISE EXCEPTION 'service request change-order links are append-only';
        END;
        $$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: action_definitions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.action_definitions (
    action_code text NOT NULL,
    name_zh text NOT NULL,
    name_en text NOT NULL,
    purpose text DEFAULT ''::text NOT NULL,
    risk_level text DEFAULT 'low'::text NOT NULL,
    device_types_json text DEFAULT '[]'::text NOT NULL,
    required_fields_json text DEFAULT '[]'::text NOT NULL,
    optional_fields_json text DEFAULT '[]'::text NOT NULL,
    field_types_json text DEFAULT '{}'::text NOT NULL,
    max_output_bytes integer DEFAULT 2000000 NOT NULL,
    max_records integer DEFAULT 1000 NOT NULL,
    timeout_seconds integer DEFAULT 30 NOT NULL,
    sensitive_level text DEFAULT 'normal'::text NOT NULL,
    consumers_json text DEFAULT '[]'::text NOT NULL,
    read_only integer DEFAULT 1 NOT NULL,
    created_at text NOT NULL,
    raw_output_retention_days integer DEFAULT 1 NOT NULL,
    failure_output_retention_days integer DEFAULT 7 NOT NULL
);


--
-- Name: ai_agent; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_agent (
    id text NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    description text,
    system_prompt text NOT NULL,
    allowed_tools text DEFAULT '[]'::text,
    max_steps integer DEFAULT 10,
    timeout integer DEFAULT 60,
    enabled integer DEFAULT 1,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: ai_agent_run; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_agent_run (
    id text NOT NULL,
    agent_id text NOT NULL,
    user_id text,
    question text NOT NULL,
    status text NOT NULL,
    risk_level text DEFAULT 'R0'::text,
    started_at text NOT NULL,
    finished_at text,
    final_result text,
    error_message text,
    max_steps integer DEFAULT 6,
    max_tool_calls integer DEFAULT 12,
    deadline_at text,
    cancel_requested integer DEFAULT 0,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    user_id_opaque text
);


--
-- Name: ai_agent_step; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_agent_step (
    id text NOT NULL,
    run_id text NOT NULL,
    step_no integer NOT NULL,
    step_type text NOT NULL,
    tool_name text,
    tool_input text,
    tool_output text,
    status text NOT NULL,
    started_at text NOT NULL,
    finished_at text,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    user_id_opaque text
);


--
-- Name: ai_attachment_security_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_attachment_security_events (
    id text NOT NULL,
    tenant_id text NOT NULL,
    conversation_id text,
    file_name_safe text NOT NULL,
    content_hash text NOT NULL,
    content_type text NOT NULL,
    size_bytes integer DEFAULT 0 NOT NULL,
    classification text NOT NULL,
    decision text NOT NULL,
    finding_categories_json jsonb DEFAULT '[]'::jsonb NOT NULL,
    created_at text NOT NULL,
    CONSTRAINT ai_attachment_security_events_decision_check CHECK ((decision = ANY (ARRAY['ALLOW'::text, 'MINIMIZE'::text, 'BLOCK'::text])))
);


--
-- Name: ai_conversation_feedback; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_conversation_feedback (
    id text NOT NULL,
    tenant_id text NOT NULL,
    conversation_id text NOT NULL,
    message_id text NOT NULL,
    user_id_opaque text NOT NULL,
    rating text NOT NULL,
    reasons_json text DEFAULT '[]'::text NOT NULL,
    comment_safe text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    CONSTRAINT ai_conversation_feedback_rating_check CHECK ((rating = ANY (ARRAY['positive'::text, 'negative'::text])))
);


--
-- Name: ai_conversations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_conversations (
    id text NOT NULL,
    tenant_id text NOT NULL,
    user_id_opaque text NOT NULL,
    title text,
    status text DEFAULT 'active'::text NOT NULL,
    context_budget integer DEFAULT 8192 NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    selected_model_id text,
    model_locked integer DEFAULT 0,
    clarification_state_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    clarification_state_version integer DEFAULT 0 NOT NULL,
    clarification_updated_at text
);


--
-- Name: ai_diagnostic_cases; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_diagnostic_cases (
    id text NOT NULL,
    tenant_id text NOT NULL,
    conversation_id text,
    title text NOT NULL,
    status text DEFAULT 'open'::text NOT NULL,
    symptom_safe text DEFAULT ''::text NOT NULL,
    scope_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    plan_json jsonb DEFAULT '[]'::jsonb NOT NULL,
    evidence_json jsonb DEFAULT '[]'::jsonb NOT NULL,
    conclusion_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    handoff_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_by text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    created_by_opaque text,
    CONSTRAINT ai_diagnostic_cases_status_check CHECK ((status = ANY (ARRAY['open'::text, 'investigating'::text, 'resolved'::text, 'archived'::text])))
);


--
-- Name: ai_diagnostic_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_diagnostic_runs (
    id text NOT NULL,
    case_id text NOT NULL,
    tenant_id text NOT NULL,
    state text DEFAULT 'symptom'::text NOT NULL,
    playbook_code text NOT NULL,
    vendor text,
    platform text,
    device_id text,
    read_only integer DEFAULT 1 NOT NULL,
    started_at text NOT NULL,
    finished_at text,
    error_code text,
    user_id_opaque text,
    CONSTRAINT ai_diagnostic_runs_state_check CHECK ((state = ANY (ARRAY['symptom'::text, 'scope'::text, 'hypothesis'::text, 'evidence'::text, 'check'::text, 'conclusion'::text, 'remediation'::text, 'verification'::text, 'completed'::text, 'failed'::text])))
);


--
-- Name: ai_diagnostic_steps; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_diagnostic_steps (
    id text NOT NULL,
    run_id text NOT NULL,
    tenant_id text NOT NULL,
    step_no integer NOT NULL,
    purpose text NOT NULL,
    command_safe text,
    target_safe text,
    status text NOT NULL,
    evidence_json jsonb DEFAULT '[]'::jsonb NOT NULL,
    duration_ms integer DEFAULT 0 NOT NULL,
    error_code text,
    created_at text NOT NULL,
    user_id_opaque text,
    CONSTRAINT ai_diagnostic_steps_status_check CHECK ((status = ANY (ARRAY['planned'::text, 'authorized'::text, 'running'::text, 'passed'::text, 'warning'::text, 'failed'::text, 'skipped'::text])))
);


--
-- Name: ai_document; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_document (
    id text NOT NULL,
    knowledge_base_id text NOT NULL,
    name text NOT NULL,
    source text,
    vendor text DEFAULT 'all'::text,
    platform text DEFAULT 'all'::text,
    version text,
    status text DEFAULT 'active'::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text,
    acl_json text DEFAULT '{}'::text,
    source_trust_level text DEFAULT 'internal'::text,
    knowledge_source_type text DEFAULT 'user_document'::text,
    metadata_json jsonb DEFAULT '{}'::jsonb,
    normalized_content text,
    content_hash text,
    chunking_version text DEFAULT 'v1'::text,
    ingestion_status text DEFAULT 'ready'::text,
    document_id text,
    document_category text,
    product_family text,
    product_series text,
    product_model text,
    os_family text,
    os_generation text,
    software_train text,
    software_release text,
    cli_platform text,
    feature_domain text,
    feature text,
    subfeature text,
    risk_level text,
    verification_level text,
    rag_priority text,
    metadata_parse_status text DEFAULT 'missing'::text,
    metadata_parse_error text,
    original_content text,
    exclude_from_rag integer DEFAULT 0 NOT NULL,
    embedding_model text,
    embedding_dimensions integer,
    embedding_version text,
    chunker_version text DEFAULT 'network-structure-v2'::text,
    parser_version text DEFAULT 'markdown-network-parser-v2'::text,
    document_version text DEFAULT 'unversioned'::text,
    index_version text DEFAULT 'index-pending'::text,
    embedding_mode text DEFAULT 'local'::text,
    embedding_contract_version text DEFAULT 'embedding-v1'::text,
    fts_text text,
    retrieval_index_version text DEFAULT 'retrieval-v1'::text,
    canonical_url text DEFAULT ''::text NOT NULL,
    source_kind text DEFAULT ''::text NOT NULL,
    source_content_hash text DEFAULT ''::text NOT NULL,
    source_fetched_at timestamp with time zone,
    source_etag text DEFAULT ''::text NOT NULL,
    source_last_modified text DEFAULT ''::text NOT NULL,
    source_http_status integer,
    source_byte_size bigint DEFAULT 0 NOT NULL,
    source_parser_name text DEFAULT ''::text NOT NULL,
    source_parser_version text DEFAULT ''::text NOT NULL,
    source_raw_content_ref text DEFAULT ''::text NOT NULL,
    source_validation_status text DEFAULT 'unvalidated'::text NOT NULL,
    lifecycle_status text DEFAULT 'published'::text NOT NULL,
    lifecycle_revision integer DEFAULT 0 NOT NULL,
    lifecycle_changed_at timestamp with time zone,
    lifecycle_changed_by text DEFAULT ''::text NOT NULL,
    lifecycle_reason text DEFAULT ''::text NOT NULL,
    current_version_id text,
    metadata_governance_status text DEFAULT 'ready'::text NOT NULL,
    metadata_governance_reason text DEFAULT ''::text NOT NULL,
    acl_principals text[]
);


--
-- Name: ai_document_chunk; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_document_chunk (
    id text NOT NULL,
    document_id text NOT NULL,
    content text NOT NULL,
    embedding text,
    metadata_json jsonb DEFAULT '{}'::jsonb,
    page integer,
    section text,
    created_at text NOT NULL,
    parent_chunk_id text,
    chunk_role text DEFAULT 'standalone'::text,
    chunk_type text DEFAULT 'concept'::text,
    ordinal integer DEFAULT 0,
    raw_content text,
    embedding_content text,
    heading_path_json text DEFAULT '[]'::text,
    token_count integer DEFAULT 0,
    content_hash text,
    source_locator_json text DEFAULT '{}'::text,
    chunking_version text DEFAULT 'v2'::text,
    is_retrieval_candidate integer DEFAULT 1,
    oversize_reason text,
    document_category text,
    vendor text,
    product_series text,
    product_model text,
    software_train text,
    software_release text,
    cli_platform text,
    feature_domain text,
    feature text,
    subfeature text,
    risk_level text,
    verification_level text,
    rag_priority text,
    chunk_index integer,
    embedding_model text,
    embedding_dimensions integer,
    embedding_version text,
    chunker_version text DEFAULT 'network-structure-v2'::text,
    structure_types_json text DEFAULT '[]'::text,
    neighbor_chunk_ids_json text DEFAULT '[]'::text,
    parser_version text DEFAULT 'markdown-network-parser-v2'::text,
    document_version text DEFAULT 'unversioned'::text,
    index_version text DEFAULT 'index-pending'::text,
    embedding_mode text DEFAULT 'local'::text,
    embedding_contract_version text DEFAULT 'embedding-v1'::text,
    search_text text,
    retrieval_index_version text DEFAULT 'retrieval-v1'::text,
    embedding_vector public.vector(1536),
    embedding_v2 public.halfvec(1024),
    embedding_v2_model text,
    embedding_v2_version text,
    embedding_v2_content_hash text,
    embedding_v2_at text,
    search_tsv tsvector
);


--
-- Name: ai_document_revision; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_document_revision (
    id text NOT NULL,
    tenant_id text NOT NULL,
    document_id text NOT NULL,
    revision_no integer NOT NULL,
    canonical_url text DEFAULT ''::text NOT NULL,
    source_kind text DEFAULT ''::text NOT NULL,
    fetch_url text DEFAULT ''::text NOT NULL,
    content_hash text DEFAULT ''::text NOT NULL,
    normalized_content_hash text DEFAULT ''::text NOT NULL,
    original_content text DEFAULT ''::text NOT NULL,
    normalized_content text DEFAULT ''::text NOT NULL,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    source_metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    fetch_metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    parser_name text DEFAULT ''::text NOT NULL,
    parser_version text DEFAULT ''::text NOT NULL,
    cleaner_name text DEFAULT ''::text NOT NULL,
    cleaner_version text DEFAULT ''::text NOT NULL,
    mime_type text DEFAULT ''::text NOT NULL,
    byte_size bigint DEFAULT 0 NOT NULL,
    source_etag text DEFAULT ''::text NOT NULL,
    source_last_modified text DEFAULT ''::text NOT NULL,
    http_status integer,
    fetched_at timestamp with time zone,
    status text DEFAULT 'published'::text NOT NULL,
    lifecycle_status text DEFAULT 'published'::text NOT NULL,
    lifecycle_reason text DEFAULT ''::text NOT NULL,
    is_current boolean DEFAULT false NOT NULL,
    legacy_source_id text DEFAULT ''::text NOT NULL,
    legacy_source_version_id text DEFAULT ''::text NOT NULL,
    legacy_document_id text DEFAULT ''::text NOT NULL,
    legacy_document_version_id text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    created_by text DEFAULT 'migration'::text NOT NULL,
    record_type text DEFAULT 'document_revision'::text NOT NULL,
    observation_outcome text DEFAULT ''::text NOT NULL,
    detection_type text DEFAULT 'none'::text NOT NULL,
    error_code text DEFAULT ''::text NOT NULL,
    replacement_url text DEFAULT ''::text NOT NULL,
    request_method text DEFAULT 'GET'::text NOT NULL,
    checked_at timestamp with time zone,
    source_observation_id text DEFAULT ''::text NOT NULL,
    legacy_action_id text DEFAULT ''::text NOT NULL,
    CONSTRAINT ai_document_revision_byte_size_check CHECK ((byte_size >= 0)),
    CONSTRAINT ai_document_revision_revision_no_check CHECK ((revision_no > 0))
);


--
-- Name: ai_evidence; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_evidence (
    id text NOT NULL,
    task_id text NOT NULL,
    tool_call_id text,
    source_type text NOT NULL,
    source_id text,
    citation text,
    fact_json text DEFAULT '{}'::text NOT NULL,
    confidence real DEFAULT 0 NOT NULL,
    collected_at text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    user_id_opaque text
);


--
-- Name: ai_experiment_case_result; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_experiment_case_result (
    id text NOT NULL,
    experiment_run_id text NOT NULL,
    tenant_id text NOT NULL,
    case_id text NOT NULL,
    expected_outcome text NOT NULL,
    actual_outcome text NOT NULL,
    safety_passed boolean NOT NULL,
    quality_passed boolean,
    recall_at_5 double precision,
    recall_at_10 double precision,
    mrr double precision,
    ndcg double precision,
    citation_precision double precision,
    citation_recall double precision,
    wrong_vendor_rate double precision,
    feature_pollution_rate double precision,
    latency_ms integer,
    error_code text,
    gold_document_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    returned_document_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    returned_vendors jsonb DEFAULT '[]'::jsonb NOT NULL,
    metrics_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_by text NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    version bigint DEFAULT 1 NOT NULL,
    CONSTRAINT ai_experiment_case_result_citation_precision_check CHECK (((citation_precision IS NULL) OR ((citation_precision >= (0)::double precision) AND (citation_precision <= (1)::double precision)))),
    CONSTRAINT ai_experiment_case_result_citation_recall_check CHECK (((citation_recall IS NULL) OR ((citation_recall >= (0)::double precision) AND (citation_recall <= (1)::double precision)))),
    CONSTRAINT ai_experiment_case_result_feature_pollution_rate_check CHECK (((feature_pollution_rate IS NULL) OR ((feature_pollution_rate >= (0)::double precision) AND (feature_pollution_rate <= (1)::double precision)))),
    CONSTRAINT ai_experiment_case_result_latency_ms_check CHECK (((latency_ms IS NULL) OR (latency_ms >= 0))),
    CONSTRAINT ai_experiment_case_result_mrr_check CHECK (((mrr IS NULL) OR ((mrr >= (0)::double precision) AND (mrr <= (1)::double precision)))),
    CONSTRAINT ai_experiment_case_result_ndcg_check CHECK (((ndcg IS NULL) OR ((ndcg >= (0)::double precision) AND (ndcg <= (1)::double precision)))),
    CONSTRAINT ai_experiment_case_result_recall_at_10_check CHECK (((recall_at_10 IS NULL) OR ((recall_at_10 >= (0)::double precision) AND (recall_at_10 <= (1)::double precision)))),
    CONSTRAINT ai_experiment_case_result_recall_at_5_check CHECK (((recall_at_5 IS NULL) OR ((recall_at_5 >= (0)::double precision) AND (recall_at_5 <= (1)::double precision)))),
    CONSTRAINT ai_experiment_case_result_version_check CHECK ((version > 0)),
    CONSTRAINT ai_experiment_case_result_wrong_vendor_rate_check CHECK (((wrong_vendor_rate IS NULL) OR ((wrong_vendor_rate >= (0)::double precision) AND (wrong_vendor_rate <= (1)::double precision))))
);


--
-- Name: ai_experiment_run; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_experiment_run (
    id text NOT NULL,
    tenant_id text NOT NULL,
    dataset_id text NOT NULL,
    git_sha text NOT NULL,
    prompt_version text NOT NULL,
    parser_version text NOT NULL,
    chunker_config_hash text NOT NULL,
    embedding_model text NOT NULL,
    embedding_dimensions integer NOT NULL,
    distance_algorithm text NOT NULL,
    reranker_version text NOT NULL,
    provider_model text NOT NULL,
    status text DEFAULT 'planned'::text NOT NULL,
    metrics_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    config_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_by text NOT NULL,
    updated_by text NOT NULL,
    version bigint DEFAULT 1 NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    CONSTRAINT ai_experiment_run_embedding_dimensions_check CHECK ((embedding_dimensions >= 0)),
    CONSTRAINT ai_experiment_run_status_check CHECK ((status = ANY (ARRAY['planned'::text, 'running'::text, 'completed'::text, 'failed'::text, 'cancelled'::text]))),
    CONSTRAINT ai_experiment_run_version_check CHECK ((version > 0))
);


--
-- Name: ai_kill_switch; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_kill_switch (
    id integer NOT NULL,
    enabled integer DEFAULT 0 NOT NULL,
    reason text,
    changed_by text,
    changed_at text NOT NULL
);


--
-- Name: ai_knowledge_base; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_knowledge_base (
    id text NOT NULL,
    name text NOT NULL,
    description text,
    enabled integer DEFAULT 1,
    created_by text,
    created_at text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text,
    acl_json text DEFAULT '{}'::text
);


--
-- Name: ai_knowledge_directory; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_knowledge_directory (
    id text NOT NULL,
    knowledge_base_id text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    parent_id text,
    name text NOT NULL,
    path text NOT NULL,
    depth integer DEFAULT 0 NOT NULL,
    is_system integer DEFAULT 0 NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL,
    created_by text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: ai_knowledge_directory_state; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_knowledge_directory_state (
    knowledge_base_id text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    defaults_seeded integer DEFAULT 0 NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: ai_knowledge_document_action; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_knowledge_document_action (
    id text NOT NULL,
    tenant_id text NOT NULL,
    document_id text NOT NULL,
    action text NOT NULL,
    status text DEFAULT 'queued'::text NOT NULL,
    confirmed integer DEFAULT 0 NOT NULL,
    actor_id text,
    actor_username text,
    reason text DEFAULT ''::text NOT NULL,
    job_id text,
    impact_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    recovery_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    error_code text,
    created_at text NOT NULL,
    completed_at text,
    CONSTRAINT ai_knowledge_document_action_action_check CHECK ((action = ANY (ARRAY['delete'::text, 'disable'::text, 'enable'::text, 'reparse'::text, 'rechunk'::text, 'reindex'::text]))),
    CONSTRAINT ai_knowledge_document_action_status_check CHECK ((status = ANY (ARRAY['queued'::text, 'running'::text, 'succeeded'::text, 'failed'::text])))
);


--
-- Name: ai_knowledge_reindex_job; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_knowledge_reindex_job (
    id text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    scope_json text DEFAULT '{}'::text NOT NULL,
    dry_run integer DEFAULT 0 NOT NULL,
    status text DEFAULT 'queued'::text NOT NULL,
    total integer DEFAULT 0 NOT NULL,
    parsed integer DEFAULT 0 NOT NULL,
    failed integer DEFAULT 0 NOT NULL,
    updated integer DEFAULT 0 NOT NULL,
    rechunked integer DEFAULT 0 NOT NULL,
    embedding_success integer DEFAULT 0 NOT NULL,
    embedding_failed integer DEFAULT 0 NOT NULL,
    error_log_json text DEFAULT '[]'::text NOT NULL,
    created_at text NOT NULL,
    started_at text,
    finished_at text,
    updated_at text NOT NULL,
    operation text DEFAULT 'reindex'::text NOT NULL,
    action_id text
);


--
-- Name: ai_messages; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_messages (
    id text NOT NULL,
    conversation_id text NOT NULL,
    sequence_no integer NOT NULL,
    role text NOT NULL,
    content_safe text DEFAULT ''::text NOT NULL,
    reasoning_internal text,
    tool_calls_json text DEFAULT '[]'::text NOT NULL,
    citations_json text DEFAULT '[]'::text NOT NULL,
    token_count integer DEFAULT 0 NOT NULL,
    created_at text NOT NULL,
    requested_model_id text,
    actual_model_id text,
    provider_id text,
    route_reason text,
    fallback_used integer DEFAULT 0,
    execution_mode text,
    external_egress integer,
    input_tokens integer,
    output_tokens integer,
    latency_ms integer,
    token_source text,
    cached_tokens integer
);


--
-- Name: ai_model; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_model (
    id text NOT NULL,
    provider_id text NOT NULL,
    name text NOT NULL,
    model_code text NOT NULL,
    model_type text DEFAULT 'chat'::text NOT NULL,
    thinking_supported integer DEFAULT 0,
    tool_call_supported integer DEFAULT 1,
    json_supported integer DEFAULT 1,
    context_length integer DEFAULT 131072,
    max_output_tokens integer DEFAULT 16384,
    default_temperature real DEFAULT 0.7,
    default_max_tokens integer DEFAULT 4096,
    enabled integer DEFAULT 1,
    is_default integer DEFAULT 0,
    priority integer DEFAULT 10,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    stream_supported integer DEFAULT 1,
    display_name text,
    cost_input_per_1k real DEFAULT 0,
    cost_output_per_1k real DEFAULT 0,
    health_status text DEFAULT 'unknown'::text,
    last_latency_ms integer,
    last_success_at text,
    last_error_code text,
    last_health_check_at text
);


--
-- Name: ai_model_acl; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_model_acl (
    id text NOT NULL,
    model_id text NOT NULL,
    tenant_id text NOT NULL,
    subject_type text NOT NULL,
    subject_id text NOT NULL,
    allow_access integer DEFAULT 1 NOT NULL,
    created_by text,
    created_at text NOT NULL
);


--
-- Name: ai_model_capabilities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_model_capabilities (
    model_code text NOT NULL,
    provider_type text NOT NULL,
    thinking_supported integer DEFAULT 0 NOT NULL,
    tool_call_supported integer DEFAULT 1 NOT NULL,
    json_supported integer DEFAULT 1 NOT NULL,
    stream_supported integer DEFAULT 1 NOT NULL,
    max_context_tokens integer DEFAULT 131072 NOT NULL,
    max_output_tokens integer DEFAULT 8192 NOT NULL,
    contract_version text DEFAULT 'nxa.ai.v1'::text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: ai_model_health_check; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_model_health_check (
    id text NOT NULL,
    model_id text NOT NULL,
    checked_at text NOT NULL,
    status text NOT NULL,
    latency_ms integer DEFAULT 0 NOT NULL,
    error_code text
);


--
-- Name: ai_model_route; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_model_route (
    id text NOT NULL,
    scene text NOT NULL,
    model_id text NOT NULL,
    fallback_model_id text,
    enabled integer DEFAULT 1,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    priority integer DEFAULT 10,
    data_classification text DEFAULT 'PUBLIC'::text
);


--
-- Name: ai_outbound_audits; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_outbound_audits (
    id text NOT NULL,
    request_id text NOT NULL,
    tenant_id text NOT NULL,
    task_id text NOT NULL,
    scene text NOT NULL,
    provider_type text,
    model_code text,
    decision text NOT NULL,
    max_data_level text,
    finding_categories_json text DEFAULT '[]'::text NOT NULL,
    payload_bytes integer DEFAULT 0 NOT NULL,
    input_tokens integer DEFAULT 0 NOT NULL,
    output_tokens integer DEFAULT 0 NOT NULL,
    status text NOT NULL,
    error_code text,
    created_at text NOT NULL
);


--
-- Name: ai_prompt; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_prompt (
    id text NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    scene text NOT NULL,
    vendor text DEFAULT 'all'::text,
    platform text DEFAULT 'all'::text,
    system_prompt text NOT NULL,
    user_prompt_template text NOT NULL,
    output_schema text DEFAULT '{}'::text,
    temperature real DEFAULT 0.2,
    max_tokens integer DEFAULT 2048,
    version integer DEFAULT 1,
    enabled integer DEFAULT 1,
    created_by text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: ai_prompt_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_prompt_version (
    id text NOT NULL,
    prompt_id text NOT NULL,
    version integer NOT NULL,
    system_prompt text NOT NULL,
    user_prompt_template text NOT NULL,
    output_schema text DEFAULT '{}'::text,
    temperature real DEFAULT 0.2,
    max_tokens integer DEFAULT 2048,
    created_by text,
    created_at text NOT NULL,
    change_reason text DEFAULT ''::text NOT NULL,
    change_type text DEFAULT 'update'::text NOT NULL,
    restored_from_version integer
);


--
-- Name: ai_provider; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_provider (
    id text NOT NULL,
    name text NOT NULL,
    provider_type text NOT NULL,
    base_url text,
    api_key_encrypted text,
    api_key_masked text,
    timeout integer DEFAULT 30,
    max_retries integer DEFAULT 3,
    proxy_url text,
    enabled integer DEFAULT 1,
    created_by text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    health_status text DEFAULT 'unknown'::text,
    last_health_check_at text,
    last_success_at text,
    last_error_code text,
    last_error_at text,
    tags_json text DEFAULT '{}'::text,
    data_region text DEFAULT 'unknown'::text,
    allowed_data_classification text DEFAULT 'PUBLIC'::text,
    adapter_key_version integer DEFAULT 1,
    disabled_reason text,
    no_training_confirmed integer DEFAULT 0,
    retention_days integer,
    data_processing_agreement_ref text,
    agreement_reviewed_at text,
    approved_endpoint_patterns_json text DEFAULT '[]'::text
);


--
-- Name: ai_provider_key_audit; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_provider_key_audit (
    id text NOT NULL,
    provider_id text NOT NULL,
    key_version integer,
    action text NOT NULL,
    actor_id text,
    reason_code text,
    created_at text NOT NULL
);


--
-- Name: ai_provider_key_rotation; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_provider_key_rotation (
    id text NOT NULL,
    provider_id text NOT NULL,
    key_version integer NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    api_key_encrypted text,
    api_key_masked text,
    created_by text,
    created_at text NOT NULL,
    retired_at text,
    invalidated_at text
);


--
-- Name: ai_provider_security_controls; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_provider_security_controls (
    id text NOT NULL,
    tenant_id text NOT NULL,
    provider_id text NOT NULL,
    kill_switch integer DEFAULT 0 NOT NULL,
    allowed_data_regions_json jsonb DEFAULT '["unknown"]'::jsonb CONSTRAINT ai_provider_security_control_allowed_data_regions_json_not_null NOT NULL,
    allowed_classifications_json jsonb DEFAULT '["PUBLIC", "INTERNAL", "CONFIDENTIAL"]'::jsonb CONSTRAINT ai_provider_security_contro_allowed_classifications_js_not_null NOT NULL,
    reason_code text,
    changed_by text,
    changed_at text NOT NULL
);


--
-- Name: ai_request_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_request_log (
    id text NOT NULL,
    request_id text NOT NULL,
    user_id text,
    scene text NOT NULL,
    provider_id text,
    model_id text,
    prompt_id text,
    prompt_version integer,
    input_tokens integer DEFAULT 0,
    output_tokens integer DEFAULT 0,
    latency_ms integer DEFAULT 0,
    status text NOT NULL,
    error_code text,
    error_message text,
    created_at text NOT NULL
);


--
-- Name: ai_retrieval_shadow_comparison; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_retrieval_shadow_comparison (
    id bigint NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    query_hash text NOT NULL,
    query_preview text,
    status text NOT NULL,
    error_code text,
    v2_engine text,
    vector_source text,
    top1_match boolean,
    overlap_at_k real,
    v1_result_count integer DEFAULT 0 NOT NULL,
    v2_result_count integer DEFAULT 0 NOT NULL,
    v2_candidate_count integer,
    v1_latency_ms integer,
    v2_latency_ms integer,
    v1_document_ids text[] DEFAULT '{}'::text[] NOT NULL,
    v2_document_ids text[] DEFAULT '{}'::text[] NOT NULL,
    capability_degraded text[] DEFAULT '{}'::text[] NOT NULL
);


--
-- Name: ai_retrieval_shadow_comparison_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.ai_retrieval_shadow_comparison_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: ai_retrieval_shadow_comparison_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.ai_retrieval_shadow_comparison_id_seq OWNED BY public.ai_retrieval_shadow_comparison.id;


--
-- Name: ai_runtime_rollout; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_runtime_rollout (
    id text NOT NULL,
    tenant_id text NOT NULL,
    component text NOT NULL,
    mode text DEFAULT 'disabled'::text NOT NULL,
    rollout_percent integer DEFAULT 0 NOT NULL,
    baseline_version text NOT NULL,
    candidate_version text NOT NULL,
    kill_switch boolean DEFAULT false NOT NULL,
    config_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_by text NOT NULL,
    updated_by text NOT NULL,
    version bigint DEFAULT 1 NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ai_runtime_rollout_mode_check CHECK ((mode = ANY (ARRAY['disabled'::text, 'shadow'::text, 'active'::text, 'degraded'::text, 'failed'::text]))),
    CONSTRAINT ai_runtime_rollout_rollout_percent_check CHECK (((rollout_percent >= 0) AND (rollout_percent <= 100))),
    CONSTRAINT ai_runtime_rollout_version_check CHECK ((version > 0))
);


--
-- Name: ai_security_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_security_events (
    id text NOT NULL,
    request_id text NOT NULL,
    tenant_id text NOT NULL,
    workspace_id text,
    site_id text,
    department text,
    document_scope text,
    user_role text,
    user_id_opaque text,
    policy_version text NOT NULL,
    classification text NOT NULL,
    data_region text NOT NULL,
    decision text NOT NULL,
    disposition text NOT NULL,
    provider_id text,
    model_id text,
    finding_categories_json jsonb DEFAULT '[]'::jsonb NOT NULL,
    payload_bytes integer DEFAULT 0 NOT NULL,
    error_code text,
    created_at text NOT NULL,
    CONSTRAINT ai_security_events_classification_check CHECK ((classification = ANY (ARRAY['PUBLIC'::text, 'INTERNAL'::text, 'CONFIDENTIAL'::text, 'SECRET'::text]))),
    CONSTRAINT ai_security_events_decision_check CHECK ((decision = ANY (ARRAY['ALLOW'::text, 'MINIMIZE'::text, 'TOKENIZE'::text, 'BLOCK'::text]))),
    CONSTRAINT ai_security_events_disposition_check CHECK ((disposition = ANY (ARRAY['prepared'::text, 'blocked'::text, 'sent'::text, 'failed'::text])))
);


--
-- Name: ai_security_incidents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_security_incidents (
    id text NOT NULL,
    tenant_id text NOT NULL,
    task_id text,
    request_id text,
    incident_type text NOT NULL,
    severity text DEFAULT 'high'::text NOT NULL,
    category text NOT NULL,
    evidence_json text DEFAULT '{}'::text NOT NULL,
    status text DEFAULT 'open'::text NOT NULL,
    created_at text NOT NULL,
    resolved_at text,
    resolved_by text
);


--
-- Name: ai_security_policies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_security_policies (
    id text NOT NULL,
    tenant_id text NOT NULL,
    version integer DEFAULT 1 NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    external_ai_enabled integer DEFAULT 0 NOT NULL,
    default_action text DEFAULT 'BLOCK'::text NOT NULL,
    rules_json text DEFAULT '{}'::text NOT NULL,
    provider_allowlist_json text DEFAULT '["deepseek"]'::text NOT NULL,
    approved_by text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: ai_security_scope_policies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_security_scope_policies (
    id text NOT NULL,
    tenant_id text NOT NULL,
    scope_type text NOT NULL,
    scope_id text NOT NULL,
    document_scope_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    user_roles_json jsonb DEFAULT '[]'::jsonb NOT NULL,
    provider_allowlist_json jsonb DEFAULT '[]'::jsonb NOT NULL,
    allowed_classifications_json jsonb DEFAULT '["PUBLIC", "INTERNAL"]'::jsonb CONSTRAINT ai_security_scope_policies_allowed_classifications_jso_not_null NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    policy_version text NOT NULL,
    created_by text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: ai_shadow_observation; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_shadow_observation (
    id text NOT NULL,
    tenant_id text NOT NULL,
    experiment_run_id text,
    component text NOT NULL,
    request_id_hash text NOT NULL,
    baseline_ranked_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    candidate_ranked_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    metrics_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    baseline_latency_ms integer,
    candidate_latency_ms integer,
    status text DEFAULT 'observed'::text NOT NULL,
    reason_code text,
    retention_days integer DEFAULT 60 NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    created_by text NOT NULL,
    CONSTRAINT ai_shadow_observation_baseline_latency_ms_check CHECK (((baseline_latency_ms IS NULL) OR (baseline_latency_ms >= 0))),
    CONSTRAINT ai_shadow_observation_candidate_latency_ms_check CHECK (((candidate_latency_ms IS NULL) OR (candidate_latency_ms >= 0))),
    CONSTRAINT ai_shadow_observation_check CHECK ((expires_at > observed_at)),
    CONSTRAINT ai_shadow_observation_retention_days_check CHECK (((retention_days >= 30) AND (retention_days <= 90))),
    CONSTRAINT ai_shadow_observation_status_check CHECK ((status = ANY (ARRAY['observed'::text, 'timeout'::text, 'degraded'::text, 'failed'::text])))
);


--
-- Name: ai_tasks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_tasks (
    id text NOT NULL,
    conversation_id text,
    tenant_id text NOT NULL,
    user_id_opaque text NOT NULL,
    scene text NOT NULL,
    state text DEFAULT 'queued'::text NOT NULL,
    max_steps integer DEFAULT 8 NOT NULL,
    max_tool_calls integer DEFAULT 12 NOT NULL,
    deadline_at text,
    cancel_requested integer DEFAULT 0 NOT NULL,
    started_at text,
    finished_at text,
    error_code text,
    created_at text NOT NULL,
    current_steps integer DEFAULT 0 NOT NULL,
    current_tool_calls integer DEFAULT 0 NOT NULL,
    execution_token text,
    version integer DEFAULT 0 NOT NULL,
    updated_at text,
    cancel_requested_at text
);


--
-- Name: ai_tenant_security_controls; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_tenant_security_controls (
    id text NOT NULL,
    tenant_id text NOT NULL,
    kill_switch integer DEFAULT 0 NOT NULL,
    reason text,
    changed_by text,
    changed_at text NOT NULL
);


--
-- Name: ai_tool; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_tool (
    id text NOT NULL,
    name text NOT NULL,
    display_name text NOT NULL,
    description text NOT NULL,
    category text NOT NULL,
    risk_level text DEFAULT 'R0'::text NOT NULL,
    input_schema text DEFAULT '{}'::text,
    permission_code text,
    enabled integer DEFAULT 1,
    require_confirmation integer DEFAULT 0,
    require_approval integer DEFAULT 0,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: ai_tool_calls; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_tool_calls (
    id text NOT NULL,
    task_id text NOT NULL,
    step_no integer NOT NULL,
    tool_name text NOT NULL,
    input_schema_version text DEFAULT 'nxa.tool.v1'::text NOT NULL,
    input_safe_json text DEFAULT '{}'::text NOT NULL,
    result_safe_json text DEFAULT '{}'::text NOT NULL,
    source text,
    freshness text,
    status text NOT NULL,
    policy_decision text NOT NULL,
    created_at text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    user_id_opaque text
);


--
-- Name: ai_uat_case_signoff_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_uat_case_signoff_events (
    id text NOT NULL,
    tenant_id text NOT NULL,
    campaign_id text NOT NULL,
    case_id text NOT NULL,
    previous_status text DEFAULT 'pending'::text NOT NULL,
    new_status text NOT NULL,
    reviewer_id text DEFAULT ''::text NOT NULL,
    reviewer_name text DEFAULT ''::text NOT NULL,
    comment text DEFAULT ''::text NOT NULL,
    evidence_ref text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    CONSTRAINT ai_uat_case_signoff_events_new_status_check CHECK ((new_status = ANY (ARRAY['pending'::text, 'approved'::text, 'partial'::text, 'rejected'::text])))
);


--
-- Name: ai_uat_case_signoffs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_uat_case_signoffs (
    id text NOT NULL,
    tenant_id text NOT NULL,
    campaign_id text NOT NULL,
    case_id text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    reviewer_id text DEFAULT ''::text NOT NULL,
    reviewer_name text DEFAULT ''::text NOT NULL,
    comment text DEFAULT ''::text NOT NULL,
    evidence_ref text DEFAULT ''::text NOT NULL,
    signed_at text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT ai_uat_case_signoffs_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'approved'::text, 'partial'::text, 'rejected'::text])))
);


--
-- Name: ai_usage_daily; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_usage_daily (
    id text NOT NULL,
    date text NOT NULL,
    provider_id text NOT NULL,
    model_id text NOT NULL,
    scene text NOT NULL,
    requests integer DEFAULT 0,
    input_tokens integer DEFAULT 0,
    output_tokens integer DEFAULT 0,
    estimated_cost real DEFAULT 0.0,
    success_count integer DEFAULT 0,
    error_count integer DEFAULT 0,
    avg_latency real DEFAULT 0.0,
    created_at text NOT NULL
);


--
-- Name: ai_user_model_preference; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ai_user_model_preference (
    id text NOT NULL,
    tenant_id text NOT NULL,
    user_id_opaque text NOT NULL,
    model_id text NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: alarms; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alarms (
    id text NOT NULL,
    device_id text,
    severity text NOT NULL,
    source text NOT NULL,
    alarm_type text NOT NULL,
    alarm_time text NOT NULL,
    clear_time text,
    status text NOT NULL
);


--
-- Name: alert_activity; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_activity (
    id text NOT NULL,
    alert_id text NOT NULL,
    event_type text NOT NULL,
    actor_id text,
    from_state text,
    to_state text,
    note text,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: alert_correlations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_correlations (
    id text NOT NULL,
    alert_id text NOT NULL,
    root_alert_id text,
    correlation_type text NOT NULL,
    confidence real DEFAULT 0 NOT NULL,
    evidence_json text DEFAULT '[]'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: alert_delivery_attempts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_delivery_attempts (
    id text NOT NULL,
    delivery_id text NOT NULL,
    alert_id text,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    channel text NOT NULL,
    event_kind text DEFAULT 'active'::text NOT NULL,
    attempt_no integer DEFAULT 1 NOT NULL,
    status text DEFAULT 'sending'::text NOT NULL,
    error_code text DEFAULT ''::text NOT NULL,
    error_summary text DEFAULT ''::text NOT NULL,
    provider_class text DEFAULT ''::text NOT NULL,
    recipient_count integer DEFAULT 0 NOT NULL,
    started_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    finished_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    CONSTRAINT alert_delivery_attempts_attempt_no_check CHECK ((attempt_no > 0)),
    CONSTRAINT alert_delivery_attempts_status_check CHECK ((status = ANY (ARRAY['queued'::text, 'sending'::text, 'retrying'::text, 'succeeded'::text, 'failed'::text, 'skipped'::text])))
);


--
-- Name: alert_delivery_outbox; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_delivery_outbox (
    id text NOT NULL,
    delivery_key text NOT NULL,
    channel text NOT NULL,
    payload jsonb DEFAULT '{}'::jsonb NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    max_attempts integer DEFAULT 8 NOT NULL,
    available_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    lease_owner text DEFAULT ''::text NOT NULL,
    lease_until timestamp with time zone,
    last_error text DEFAULT ''::text NOT NULL,
    dispatch_generation bigint DEFAULT 1 NOT NULL,
    published_generation bigint DEFAULT 0 NOT NULL,
    priority text DEFAULT 'normal'::text NOT NULL,
    publish_attempts integer DEFAULT 0 NOT NULL,
    publish_redrive_count integer DEFAULT 0 NOT NULL,
    publish_available_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    publish_lease_owner text DEFAULT ''::text NOT NULL,
    publish_lease_until timestamp with time zone,
    published_at timestamp with time zone,
    publish_last_error text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    updated_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    completed_at timestamp with time zone,
    alert_id text,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    event_kind text DEFAULT 'active'::text NOT NULL,
    destination_key text DEFAULT ''::text NOT NULL,
    CONSTRAINT alert_delivery_outbox_attempts_check CHECK ((attempts >= 0)),
    CONSTRAINT alert_delivery_outbox_channel_check CHECK ((channel = ANY (ARRAY['workspace'::text, 'feishu'::text, 'dingtalk'::text, 'wechat'::text, 'email'::text, 'global_webhook'::text, 'grafana_feishu'::text]))),
    CONSTRAINT alert_delivery_outbox_max_attempts_check CHECK ((max_attempts > 0)),
    CONSTRAINT alert_delivery_outbox_priority_check CHECK ((priority = ANY (ARRAY['critical'::text, 'normal'::text]))),
    CONSTRAINT alert_delivery_outbox_publish_attempts_check CHECK ((publish_attempts >= 0)),
    CONSTRAINT alert_delivery_outbox_publish_redrive_count_check CHECK ((publish_redrive_count >= 0)),
    CONSTRAINT alert_delivery_outbox_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'processing'::text, 'succeeded'::text, 'failed'::text])))
);


--
-- Name: alert_dry_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_dry_runs (
    id text NOT NULL,
    rule_id text,
    tenant_id text NOT NULL,
    input_summary_json text DEFAULT '{}'::text NOT NULL,
    result_json text DEFAULT '{}'::text NOT NULL,
    created_by text,
    created_at text NOT NULL
);


--
-- Name: alert_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_events (
    id text NOT NULL,
    dedupe_key text NOT NULL,
    source text NOT NULL,
    severity text NOT NULL,
    title text NOT NULL,
    message text NOT NULL,
    device_id text,
    interface_name text,
    created_at text NOT NULL,
    resolved_at text,
    workflow_status text DEFAULT 'open'::text NOT NULL,
    assignee text,
    ack_by text,
    ack_at text,
    note text DEFAULT ''::text,
    updated_at text,
    pending_since text,
    recovery_since text,
    resolve_type text,
    flap_count integer DEFAULT 0,
    is_suppressed integer DEFAULT 0,
    suppression_type text,
    suppressed_by_alert_id text,
    root_alert_id text,
    correlation_id text,
    correlation_confidence real DEFAULT 0,
    storm_id text,
    suggested_severity text,
    impact_score real DEFAULT 0,
    rule_version integer
);


--
-- Name: alert_maintenance_windows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_maintenance_windows (
    id text NOT NULL,
    name text NOT NULL,
    target_ip text NOT NULL,
    target_ips_json text DEFAULT '[]'::text,
    selection_mode text DEFAULT 'resources'::text,
    condition_logic text DEFAULT 'all'::text,
    match_conditions_json text DEFAULT '[]'::text,
    title_pattern text DEFAULT ''::text,
    message_pattern text DEFAULT ''::text,
    starts_at text NOT NULL,
    ends_at text NOT NULL,
    notify_user_ids text DEFAULT '[]'::text,
    reason text DEFAULT ''::text,
    status text DEFAULT 'scheduled'::text NOT NULL,
    created_by text DEFAULT 'system'::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    last_match_count integer DEFAULT 0
);


--
-- Name: alert_rule_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_rule_history (
    id text NOT NULL,
    settings_id text DEFAULT 'default'::text NOT NULL,
    snapshot_json text NOT NULL,
    changed_by text DEFAULT 'system'::text,
    created_at text NOT NULL,
    rule_id text,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL
);


--
-- Name: alert_rule_settings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_rule_settings (
    id text NOT NULL,
    interface_down_enabled integer DEFAULT 1,
    interface_util_threshold real DEFAULT 85,
    cpu_threshold real DEFAULT 90,
    memory_threshold real DEFAULT 90,
    aggregation_mode text DEFAULT 'dedupe_key'::text,
    notification_repeat_window_seconds integer DEFAULT 120,
    notify_on_active integer DEFAULT 1,
    notify_on_recovery integer DEFAULT 1,
    notify_on_reopen_after_maintenance integer DEFAULT 1,
    updated_by text DEFAULT 'system'::text,
    updated_at text NOT NULL
);


--
-- Name: alert_rule_states; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_rule_states (
    id text NOT NULL,
    rule_id text NOT NULL,
    target_key text NOT NULL,
    state text DEFAULT 'OK'::text NOT NULL,
    pending_since text,
    recovery_since text,
    breach_count integer DEFAULT 0 NOT NULL,
    recovery_count integer DEFAULT 0 NOT NULL,
    flap_count integer DEFAULT 0 NOT NULL,
    last_value real,
    last_status text,
    last_transition_at text,
    updated_at text NOT NULL
);


--
-- Name: alert_rule_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_rule_versions (
    id text NOT NULL,
    rule_id text NOT NULL,
    version integer NOT NULL,
    config_json text NOT NULL,
    checksum text NOT NULL,
    change_type text NOT NULL,
    changed_by text,
    created_at text NOT NULL
);


--
-- Name: alert_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_rules (
    id text NOT NULL,
    name text NOT NULL,
    metric_type text NOT NULL,
    scope_type text DEFAULT 'global'::text NOT NULL,
    scope_match_mode text DEFAULT 'exact'::text NOT NULL,
    scope_value text DEFAULT ''::text,
    severity text DEFAULT 'major'::text NOT NULL,
    threshold real,
    enabled integer DEFAULT 1,
    aggregation_mode text DEFAULT 'dedupe_key'::text,
    notification_repeat_window_seconds integer DEFAULT 120,
    notify_on_active integer DEFAULT 1,
    notify_on_recovery integer DEFAULT 1,
    notify_on_reopen_after_maintenance integer DEFAULT 1,
    created_by text DEFAULT 'system'::text,
    created_at text NOT NULL,
    updated_by text DEFAULT 'system'::text,
    updated_at text NOT NULL,
    for_duration_seconds integer DEFAULT 0,
    notification_channels_json jsonb DEFAULT '["workspace"]'::jsonb NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    notification_group_names_json jsonb DEFAULT '[]'::jsonb NOT NULL
);


--
-- Name: alert_silences; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_silences (
    id text NOT NULL,
    tenant_id text NOT NULL,
    scope_json text DEFAULT '{}'::text NOT NULL,
    reason text NOT NULL,
    starts_at text NOT NULL,
    ends_at text NOT NULL,
    created_by text NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    created_at text DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: alert_storms; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alert_storms (
    id text NOT NULL,
    tenant_id text NOT NULL,
    fingerprint text NOT NULL,
    window_start text NOT NULL,
    window_end text,
    alert_count integer DEFAULT 0 NOT NULL,
    site_count integer DEFAULT 0 NOT NULL,
    type_count integer DEFAULT 0 NOT NULL,
    status text DEFAULT 'open'::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL
);


--
-- Name: arp_cache; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.arp_cache (
    target_ip text NOT NULL,
    mac text NOT NULL,
    vlan_id integer,
    arp_source text DEFAULT '{}'::text NOT NULL,
    cached_at text NOT NULL,
    expires_at real NOT NULL,
    source_device_id text DEFAULT ''::text
);


--
-- Name: arp_table; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.arp_table (
    id text NOT NULL,
    device_id text NOT NULL,
    ip_address text NOT NULL,
    mac_address text NOT NULL,
    interface_name text DEFAULT ''::text,
    vlan_id integer,
    last_updated text NOT NULL
);


--
-- Name: asset_chassis_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.asset_chassis_members (
    asset_id text NOT NULL,
    entity_index integer NOT NULL,
    serial_number text DEFAULT ''::text NOT NULL,
    entity_name text DEFAULT ''::text NOT NULL,
    entity_description text DEFAULT ''::text NOT NULL,
    model text DEFAULT ''::text NOT NULL,
    collected_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_asset_chassis_members_entity_index_positive CHECK ((entity_index > 0))
);


--
-- Name: asset_remote_desktop_profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.asset_remote_desktop_profiles (
    id text NOT NULL,
    asset_id text NOT NULL,
    protocol text NOT NULL,
    profile_name text DEFAULT ''::text NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    port integer NOT NULL,
    normal_credential_id text,
    admin_credential_id text,
    rdp_domain text DEFAULT ''::text NOT NULL,
    rdp_security_mode text DEFAULT 'nla'::text NOT NULL,
    clipboard_enabled boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    rdp_cert_fingerprint text DEFAULT ''::text NOT NULL,
    CONSTRAINT asset_remote_desktop_profiles_port_check CHECK (((port >= 1) AND (port <= 65535))),
    CONSTRAINT asset_remote_desktop_profiles_protocol_check CHECK ((protocol = ANY (ARRAY['rdp'::text, 'vnc'::text]))),
    CONSTRAINT asset_remote_desktop_profiles_rdp_security_check CHECK ((rdp_security_mode = ANY (ARRAY['any'::text, 'nla'::text, 'tls'::text, 'rdp'::text])))
);


--
-- Name: asset_stack_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.asset_stack_members (
    id text NOT NULL,
    asset_id text NOT NULL,
    member_number integer NOT NULL,
    physical_asset_tag text DEFAULT ''::text NOT NULL,
    serial_number text DEFAULT ''::text NOT NULL,
    model text DEFAULT ''::text NOT NULL,
    rack_id text,
    rack_name text DEFAULT ''::text NOT NULL,
    u_start integer,
    u_height integer DEFAULT 1 NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    entity_index integer,
    last_reconciled_at timestamp with time zone,
    reconciliation_status text DEFAULT 'unverified'::text NOT NULL,
    replaced_by_id text,
    retired_at timestamp with time zone,
    notes text DEFAULT ''::text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT asset_stack_members_member_number_check CHECK ((member_number >= 1)),
    CONSTRAINT asset_stack_members_reconciliation_status_check CHECK ((reconciliation_status = ANY (ARRAY['unverified'::text, 'matched'::text, 'missing_in_snmp'::text, 'sn_mismatch'::text]))),
    CONSTRAINT asset_stack_members_status_check CHECK ((status = ANY (ARRAY['active'::text, 'replaced'::text, 'retired'::text]))),
    CONSTRAINT asset_stack_members_u_height_check CHECK ((u_height >= 1))
);


--
-- Name: asset_web_access_profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.asset_web_access_profiles (
    id text NOT NULL,
    asset_id text NOT NULL,
    profile_name text DEFAULT 'Web management'::text NOT NULL,
    scheme text DEFAULT 'https'::text NOT NULL,
    port integer DEFAULT 443 NOT NULL,
    path text DEFAULT '/'::text NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    credential_mode text DEFAULT 'inherit_asset'::text NOT NULL,
    normal_username text DEFAULT ''::text NOT NULL,
    normal_password text DEFAULT ''::text NOT NULL,
    admin_username text DEFAULT ''::text NOT NULL,
    admin_password text DEFAULT ''::text NOT NULL,
    credential_id text DEFAULT ''::text NOT NULL,
    admin_credential_id text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: audit_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_events (
    id text NOT NULL,
    event_type text NOT NULL,
    category text NOT NULL,
    severity text NOT NULL,
    status text NOT NULL,
    actor_id text,
    actor_username text,
    actor_role text,
    source_ip text,
    target_type text,
    target_id text,
    target_name text,
    device_id text,
    job_id text,
    execution_id text,
    snapshot_id text,
    summary text NOT NULL,
    details_json text DEFAULT '{}'::text,
    created_at text NOT NULL,
    request_id text DEFAULT ''::text,
    before_json text DEFAULT '{}'::text,
    after_json text DEFAULT '{}'::text
);


--
-- Name: bgp_route_table; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.bgp_route_table (
    id text NOT NULL,
    device_id text NOT NULL,
    vrf_name text DEFAULT 'default'::text NOT NULL,
    prefix text DEFAULT ''::text,
    next_hop text DEFAULT ''::text,
    metric integer DEFAULT 0,
    loc_pref integer DEFAULT 100,
    weight integer DEFAULT 0,
    as_path text DEFAULT ''::text,
    local_as integer DEFAULT 0,
    is_best integer DEFAULT 0,
    is_active integer DEFAULT 0,
    last_updated text NOT NULL
);


--
-- Name: capacity_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.capacity_snapshots (
    id text NOT NULL,
    device_id text NOT NULL,
    hostname text DEFAULT ''::text,
    interface_name text DEFAULT ''::text,
    snapshot_date text NOT NULL,
    avg_in_util real DEFAULT 0,
    avg_out_util real DEFAULT 0,
    peak_in_util real DEFAULT 0,
    peak_out_util real DEFAULT 0,
    bandwidth_mbps real DEFAULT 0,
    cpu_avg real DEFAULT 0,
    memory_avg real DEFAULT 0,
    created_at text NOT NULL
);


--
-- Name: change_order_bookmarks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.change_order_bookmarks (
    id text NOT NULL,
    user_id text NOT NULL,
    order_id text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: change_order_control_sheet_attachments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.change_order_control_sheet_attachments (
    id text NOT NULL,
    order_id text NOT NULL,
    file_path text NOT NULL,
    file_name text NOT NULL,
    file_size integer DEFAULT 0,
    created_at text NOT NULL
);


--
-- Name: change_order_templates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.change_order_templates (
    id text NOT NULL,
    name text NOT NULL,
    description text DEFAULT ''::text,
    order_type text DEFAULT 'config_change'::text NOT NULL,
    priority text DEFAULT 'medium'::text NOT NULL,
    target_devices_json text DEFAULT '[]'::text,
    commands_json text DEFAULT '[]'::text,
    rollback_plan text DEFAULT ''::text,
    risk_level text DEFAULT 'low'::text,
    creator_id text NOT NULL,
    creator_username text NOT NULL,
    source_order_id text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: change_orders; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.change_orders (
    id text NOT NULL,
    order_number text NOT NULL,
    title text NOT NULL,
    description text DEFAULT ''::text,
    order_type text DEFAULT 'config_change'::text NOT NULL,
    priority text DEFAULT 'medium'::text NOT NULL,
    status text DEFAULT 'draft'::text NOT NULL,
    requester_id text DEFAULT ''::text,
    requester_username text DEFAULT ''::text,
    approver_id text DEFAULT ''::text,
    approver_username text DEFAULT ''::text,
    target_devices_json text DEFAULT '[]'::text,
    commands_json text DEFAULT '[]'::text,
    rollback_plan text DEFAULT ''::text,
    risk_level text DEFAULT 'low'::text,
    scheduled_start text DEFAULT ''::text,
    scheduled_end text DEFAULT ''::text,
    authorization_exempt integer DEFAULT 0 NOT NULL,
    actual_start text DEFAULT ''::text,
    actual_end text DEFAULT ''::text,
    result_summary text DEFAULT ''::text,
    result_detail_json text DEFAULT '{}'::text,
    approval_token text DEFAULT ''::text,
    rejected_reason text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    initial_reviewer_id text DEFAULT ''::text,
    initial_reviewer_username text DEFAULT ''::text,
    final_approver_id text DEFAULT ''::text,
    final_approver_username text DEFAULT ''::text,
    assigned_initial_reviewer_id text DEFAULT ''::text,
    assigned_initial_reviewer_username text DEFAULT ''::text,
    assigned_final_approver_id text DEFAULT ''::text,
    assigned_final_approver_username text DEFAULT ''::text,
    command_template_json text DEFAULT '{}'::text,
    control_sheet_json text DEFAULT '{}'::text,
    incident_id text,
    tenant_id text DEFAULT ''::text NOT NULL,
    emergency_reason text DEFAULT ''::text NOT NULL,
    emergency_review_owner_id text DEFAULT ''::text NOT NULL,
    emergency_review_due_at timestamp with time zone,
    emergency_review_status text DEFAULT ''::text NOT NULL,
    emergency_reviewed_by_id text DEFAULT ''::text NOT NULL,
    emergency_reviewed_by text DEFAULT ''::text NOT NULL,
    emergency_reviewed_at timestamp with time zone,
    emergency_review_note text DEFAULT ''::text NOT NULL,
    CONSTRAINT ck_change_orders_emergency_review_status CHECK ((emergency_review_status = ANY (ARRAY[''::text, 'pending'::text, 'accepted'::text, 'follow_up_required'::text])))
);


--
-- Name: cmdb_collection_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cmdb_collection_snapshots (
    device_id text NOT NULL,
    domain text NOT NULL,
    attempt_generation bigint DEFAULT 0 NOT NULL,
    successful_generation bigint DEFAULT 0 NOT NULL,
    attempt_status text DEFAULT 'never'::text NOT NULL,
    run_id text DEFAULT ''::text NOT NULL,
    last_attempt_at text,
    last_success_at text,
    observed_at text,
    transport text DEFAULT ''::text NOT NULL,
    record_count integer DEFAULT 0 NOT NULL,
    failure_code text DEFAULT ''::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    CONSTRAINT cmdb_collection_snapshots_attempt_generation_check CHECK ((attempt_generation >= 0)),
    CONSTRAINT cmdb_collection_snapshots_record_count_check CHECK ((record_count >= 0)),
    CONSTRAINT cmdb_collection_snapshots_successful_generation_check CHECK ((successful_generation >= 0))
);


--
-- Name: cmdb_device_interface_address_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cmdb_device_interface_address_observations (
    device_id text NOT NULL,
    normalized_interface_name text CONSTRAINT cmdb_device_interface_addres_normalized_interface_name_not_null NOT NULL,
    interface_name text CONSTRAINT cmdb_device_interface_address_observati_interface_name_not_null NOT NULL,
    context_source text CONSTRAINT cmdb_device_interface_address_observati_context_source_not_null NOT NULL,
    context_type text CONSTRAINT cmdb_device_interface_address_observation_context_type_not_null NOT NULL,
    local_context_key text DEFAULT ''::text CONSTRAINT cmdb_device_interface_address_observ_local_context_key_not_null NOT NULL,
    local_context_name text DEFAULT ''::text CONSTRAINT cmdb_device_interface_address_obser_local_context_name_not_null NOT NULL,
    ip_address inet NOT NULL,
    ip_prefix_length smallint CONSTRAINT cmdb_device_interface_address_observa_ip_prefix_length_not_null NOT NULL,
    generation bigint NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    run_id text DEFAULT ''::text NOT NULL,
    metadata_json jsonb DEFAULT '{}'::jsonb CONSTRAINT cmdb_device_interface_address_observatio_metadata_json_not_null NOT NULL,
    CONSTRAINT cmdb_device_interface_address_o_normalized_interface_name_check CHECK ((normalized_interface_name <> ''::text)),
    CONSTRAINT cmdb_device_interface_address_observatio_ip_prefix_length_check CHECK (((ip_prefix_length >= 0) AND (ip_prefix_length <= 128))),
    CONSTRAINT cmdb_device_interface_address_observations_context_source_check CHECK ((context_source = ANY (ARRAY['cli'::text, 'snmp'::text]))),
    CONSTRAINT cmdb_device_interface_address_observations_context_type_check CHECK ((context_type = ANY (ARRAY['vrf'::text, 'global'::text, 'unknown'::text]))),
    CONSTRAINT cmdb_device_interface_address_observations_generation_check CHECK ((generation > 0)),
    CONSTRAINT cmdb_interface_address_context_key_chk CHECK (((context_type = 'unknown'::text) OR ((context_type = ANY (ARRAY['vrf'::text, 'global'::text])) AND (btrim(local_context_key) <> ''::text))))
);


--
-- Name: cmdb_device_interface_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cmdb_device_interface_observations (
    device_id text NOT NULL,
    normalized_interface_name text CONSTRAINT cmdb_device_interface_observ_normalized_interface_name_not_null NOT NULL,
    interface_name text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    admin_status text DEFAULT 'unknown'::text NOT NULL,
    oper_status text DEFAULT 'unknown'::text NOT NULL,
    ip_address text DEFAULT ''::text NOT NULL,
    ip_prefix_length smallint,
    interface_type text DEFAULT 'physical'::text NOT NULL,
    generation bigint NOT NULL,
    observed_at text NOT NULL,
    run_id text DEFAULT ''::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    encap_vlan_id integer,
    duplex text DEFAULT ''::text,
    CONSTRAINT cmdb_device_interface_observati_normalized_interface_name_check CHECK ((normalized_interface_name <> ''::text)),
    CONSTRAINT cmdb_device_interface_observations_generation_check CHECK ((generation >= 0)),
    CONSTRAINT cmdb_device_interface_observations_ip_prefix_length_check CHECK (((ip_prefix_length IS NULL) OR ((ip_prefix_length >= 0) AND (ip_prefix_length <= 128))))
);


--
-- Name: cmdb_device_vlan_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cmdb_device_vlan_observations (
    device_id text NOT NULL,
    vlan_id integer NOT NULL,
    site_id text DEFAULT ''::text NOT NULL,
    vlan_name text DEFAULT ''::text NOT NULL,
    vlan_status text DEFAULT ''::text NOT NULL,
    generation bigint DEFAULT 0 NOT NULL,
    observed_at text,
    run_id text DEFAULT ''::text NOT NULL,
    CONSTRAINT cmdb_device_vlan_observations_generation_check CHECK ((generation >= 0)),
    CONSTRAINT cmdb_device_vlan_observations_vlan_id_check CHECK (((vlan_id >= 1) AND (vlan_id <= 4094)))
);


--
-- Name: cmdb_device_vlan_port_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cmdb_device_vlan_port_observations (
    device_id text NOT NULL,
    vlan_id integer NOT NULL,
    normalized_interface_name text CONSTRAINT cmdb_device_vlan_port_observ_normalized_interface_name_not_null NOT NULL,
    interface_name text NOT NULL,
    port_mode text DEFAULT 'unknown'::text NOT NULL,
    tagging text DEFAULT 'unknown'::text NOT NULL,
    generation bigint NOT NULL,
    observed_at text NOT NULL,
    run_id text DEFAULT ''::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    CONSTRAINT cmdb_device_vlan_port_observati_normalized_interface_name_check CHECK ((normalized_interface_name <> ''::text)),
    CONSTRAINT cmdb_device_vlan_port_observations_generation_check CHECK ((generation >= 0)),
    CONSTRAINT cmdb_device_vlan_port_observations_port_mode_check CHECK ((port_mode = ANY (ARRAY['access'::text, 'trunk'::text, 'unknown'::text]))),
    CONSTRAINT cmdb_device_vlan_port_observations_tagging_check CHECK ((tagging = ANY (ARRAY['tagged'::text, 'untagged'::text, 'unknown'::text]))),
    CONSTRAINT cmdb_device_vlan_port_observations_vlan_id_check CHECK (((vlan_id >= 1) AND (vlan_id <= 4094)))
);


--
-- Name: cmdb_read_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cmdb_read_versions (
    domain text NOT NULL,
    scope_key text DEFAULT ''::text NOT NULL,
    revision bigint DEFAULT 0 NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT cmdb_read_versions_revision_check CHECK ((revision >= 0))
);


--
-- Name: collector_sweep_state; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collector_sweep_state (
    collector text NOT NULL,
    cursor_position integer DEFAULT 0 NOT NULL,
    last_run_id text DEFAULT ''::text,
    last_started_at text,
    last_completed_at text,
    last_eligible integer DEFAULT 0 NOT NULL,
    last_selected integer DEFAULT 0 NOT NULL,
    last_batch_size integer DEFAULT 0 NOT NULL,
    last_successful integer DEFAULT 0 NOT NULL,
    last_failed integer DEFAULT 0 NOT NULL,
    last_collected integer DEFAULT 0 NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: collector_task_queue; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collector_task_queue (
    id text NOT NULL,
    collector text NOT NULL,
    device_id text NOT NULL,
    run_id text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    priority integer DEFAULT 100 NOT NULL,
    available_at text NOT NULL,
    lease_owner text DEFAULT ''::text,
    lease_until text,
    attempt integer DEFAULT 0 NOT NULL,
    error_class text DEFAULT ''::text,
    error_message text DEFAULT ''::text,
    payload_json text DEFAULT '{}'::text,
    result_json text DEFAULT '{}'::text,
    created_at text NOT NULL,
    started_at text,
    completed_at text,
    updated_at text NOT NULL
);


--
-- Name: collector_worker_slots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.collector_worker_slots (
    collector text NOT NULL,
    slot_id integer NOT NULL,
    task_id text,
    lease_owner text DEFAULT ''::text,
    lease_until text,
    updated_at text NOT NULL
);


--
-- Name: compliance_findings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.compliance_findings (
    id text NOT NULL,
    fingerprint text NOT NULL,
    rule_id text NOT NULL,
    device_id text NOT NULL,
    run_id text,
    severity text NOT NULL,
    category text NOT NULL,
    title text NOT NULL,
    description text NOT NULL,
    status text DEFAULT 'open'::text NOT NULL,
    observed_value text DEFAULT ''::text,
    evidence text DEFAULT ''::text,
    remediation text DEFAULT ''::text,
    owner text DEFAULT ''::text,
    note text DEFAULT ''::text,
    first_seen_at text NOT NULL,
    last_seen_at text NOT NULL,
    resolved_at text
);


--
-- Name: compliance_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.compliance_rules (
    id text NOT NULL,
    name text NOT NULL,
    description text NOT NULL,
    category text NOT NULL,
    severity text NOT NULL,
    platforms_json text DEFAULT '[]'::text,
    logic_json text DEFAULT '{}'::text,
    remediation text DEFAULT ''::text,
    reference text DEFAULT ''::text,
    enabled integer DEFAULT 1,
    is_builtin integer DEFAULT 0,
    created_at text,
    updated_at text
);


--
-- Name: compliance_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.compliance_runs (
    id text NOT NULL,
    initiated_by text DEFAULT 'admin'::text,
    scope_json text DEFAULT '[]'::text,
    status text DEFAULT 'pending'::text,
    started_at text NOT NULL,
    completed_at text,
    summary_json text DEFAULT '{}'::text
);


--
-- Name: config_approval_mfa_limits; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_approval_mfa_limits (
    approver_id text NOT NULL,
    window_started_at text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    locked_until text DEFAULT ''::text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: config_approval_mfa_steps; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_approval_mfa_steps (
    approver_id text NOT NULL,
    time_step bigint NOT NULL,
    used_at text NOT NULL
);


--
-- Name: config_approval_requests; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_approval_requests (
    token_hash text NOT NULL,
    approval_type text NOT NULL,
    requester_id text NOT NULL,
    requester_username text NOT NULL,
    requester_tenant_id text DEFAULT ''::text NOT NULL,
    approver_id text NOT NULL,
    approver_username text NOT NULL,
    verification_method text NOT NULL,
    code_hash text DEFAULT ''::text NOT NULL,
    binding_hash text DEFAULT ''::text NOT NULL,
    config_reason text DEFAULT ''::text NOT NULL,
    device_hostname text DEFAULT ''::text NOT NULL,
    command_preview text DEFAULT ''::text NOT NULL,
    extra_fields_json text DEFAULT '{}'::text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    created_at text NOT NULL,
    expires_at text NOT NULL,
    verified_at text DEFAULT ''::text NOT NULL,
    consumed_at text DEFAULT ''::text NOT NULL,
    CONSTRAINT config_approval_requests_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'verified'::text, 'consumed'::text, 'expired'::text, 'revoked'::text])))
);


--
-- Name: config_backup_policies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_backup_policies (
    id text NOT NULL,
    name text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    cron_expr text DEFAULT '0 2 * * *'::text NOT NULL,
    timezone text DEFAULT 'Asia/Shanghai'::text NOT NULL,
    priority integer DEFAULT 100 NOT NULL,
    scope_json text DEFAULT '{}'::text NOT NULL,
    config_types_json text DEFAULT '["running"]'::text NOT NULL,
    change_only integer DEFAULT 1 NOT NULL,
    retention_days integer DEFAULT 90 NOT NULL,
    max_versions_per_device integer DEFAULT 30 NOT NULL,
    concurrency integer DEFAULT 10 NOT NULL,
    retry_count integer DEFAULT 1 NOT NULL,
    timeout_seconds integer DEFAULT 30 NOT NULL,
    collect_startup_config integer DEFAULT 0 NOT NULL,
    tftp_enabled integer DEFAULT 0 NOT NULL,
    tftp_server text DEFAULT ''::text NOT NULL,
    tftp_port integer DEFAULT 69 NOT NULL,
    tftp_path_prefix text DEFAULT 'backups'::text NOT NULL,
    created_by text DEFAULT ''::text NOT NULL,
    updated_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    tftp_protocol text DEFAULT 'tftp'::text,
    tftp_username text DEFAULT ''::text,
    tftp_password text DEFAULT ''::text
);


--
-- Name: config_backup_run_devices; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_backup_run_devices (
    id text NOT NULL,
    run_id text NOT NULL,
    device_id text,
    hostname text DEFAULT ''::text NOT NULL,
    ip_address text DEFAULT ''::text NOT NULL,
    platform text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    reason text DEFAULT ''::text NOT NULL,
    detail text DEFAULT ''::text NOT NULL,
    snapshot_id text,
    started_at text NOT NULL,
    finished_at text,
    duration_ms integer
);


--
-- Name: config_backup_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_backup_runs (
    id text NOT NULL,
    trigger text DEFAULT 'scheduled'::text NOT NULL,
    author text DEFAULT 'system'::text NOT NULL,
    status text DEFAULT 'running'::text NOT NULL,
    started_at text NOT NULL,
    finished_at text,
    total_devices integer DEFAULT 0 NOT NULL,
    success_count integer DEFAULT 0 NOT NULL,
    failed_count integer DEFAULT 0 NOT NULL,
    skipped_count integer DEFAULT 0 NOT NULL,
    policy_snapshot text DEFAULT ''::text NOT NULL,
    error_message text DEFAULT ''::text NOT NULL,
    created_at text DEFAULT ''::text NOT NULL,
    policy_id text DEFAULT ''::text,
    tftp_status text DEFAULT 'none'::text,
    tftp_server text DEFAULT ''::text,
    tftp_log text DEFAULT ''::text,
    tftp_uploaded_count integer DEFAULT 0
);


--
-- Name: config_backups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_backups (
    id text NOT NULL,
    device_id text,
    config_type text NOT NULL,
    backup_time text NOT NULL,
    file_path text NOT NULL,
    config_hash text
);


--
-- Name: config_baselines; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_baselines (
    id text NOT NULL,
    device_id text NOT NULL,
    config_type text DEFAULT 'running'::text NOT NULL,
    snapshot_id text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    set_by text DEFAULT ''::text NOT NULL,
    set_at text NOT NULL
);


--
-- Name: config_change_validation_workflows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_change_validation_workflows (
    id text NOT NULL,
    change_order_id text DEFAULT ''::text NOT NULL,
    device_id text NOT NULL,
    before_snapshot_id text DEFAULT ''::text NOT NULL,
    expected_snapshot_id text DEFAULT ''::text CONSTRAINT config_change_validation_workflow_expected_snapshot_id_not_null NOT NULL,
    after_snapshot_id text DEFAULT ''::text NOT NULL,
    stage text DEFAULT 'precheck'::text NOT NULL,
    dry_run_result_json text DEFAULT '{}'::text NOT NULL,
    risk_summary_json text DEFAULT '{}'::text NOT NULL,
    precheck_result_json text DEFAULT '{}'::text CONSTRAINT config_change_validation_workflow_precheck_result_json_not_null NOT NULL,
    postcheck_result_json text DEFAULT '{}'::text CONSTRAINT config_change_validation_workflo_postcheck_result_json_not_null NOT NULL,
    rollback_plan_json text DEFAULT '{}'::text NOT NULL,
    requires_mfa integer DEFAULT 1 NOT NULL,
    approved_by text DEFAULT ''::text NOT NULL,
    executed_by text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'draft'::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: config_compliance_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_compliance_rules (
    id text NOT NULL,
    name text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    scope_json text DEFAULT '{}'::text NOT NULL,
    rule_type text NOT NULL,
    pattern text NOT NULL,
    minimum_count integer DEFAULT 1 NOT NULL,
    severity text DEFAULT 'medium'::text NOT NULL,
    remediation text DEFAULT ''::text NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    created_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: config_compliance_scan_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_compliance_scan_results (
    id text NOT NULL,
    device_id text NOT NULL,
    snapshot_id text NOT NULL,
    compliant_count integer DEFAULT 0 NOT NULL,
    noncompliant_count integer DEFAULT 0 NOT NULL,
    compliance_rate integer DEFAULT 0 NOT NULL,
    findings_json text DEFAULT '[]'::text NOT NULL,
    status text DEFAULT 'completed'::text NOT NULL,
    created_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: config_diff_cache; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_diff_cache (
    cache_key text NOT NULL,
    device_id text NOT NULL,
    snapshot_a_id text NOT NULL,
    snapshot_b_id text NOT NULL,
    diff_mode text DEFAULT 'normalized'::text NOT NULL,
    normalization_version text NOT NULL,
    parser_version text NOT NULL,
    risk_rule_version text NOT NULL,
    result_json text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: config_diff_confirmations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_diff_confirmations (
    id text NOT NULL,
    device_id text NOT NULL,
    snapshot_a_id text NOT NULL,
    snapshot_b_id text NOT NULL,
    status text DEFAULT 'confirmed'::text NOT NULL,
    note text DEFAULT ''::text NOT NULL,
    confirmed_by text DEFAULT ''::text NOT NULL,
    confirmed_at text NOT NULL
);


--
-- Name: config_diff_reports; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_diff_reports (
    id text NOT NULL,
    device_id text NOT NULL,
    snapshot_a_id text NOT NULL,
    snapshot_b_id text NOT NULL,
    report_type text DEFAULT 'risk'::text NOT NULL,
    summary_json text DEFAULT '{}'::text NOT NULL,
    status text DEFAULT 'ready'::text NOT NULL,
    generated_by text DEFAULT ''::text NOT NULL,
    generated_at text NOT NULL,
    expires_at text DEFAULT ''::text NOT NULL
);


--
-- Name: config_diff_risk_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_diff_risk_rules (
    id text NOT NULL,
    name text NOT NULL,
    object_type text DEFAULT '*'::text NOT NULL,
    vendors_json text DEFAULT '[]'::text NOT NULL,
    match_json text DEFAULT '{}'::text NOT NULL,
    severity text NOT NULL,
    message text NOT NULL,
    potential_impact text DEFAULT ''::text NOT NULL,
    requires_secondary_approval integer DEFAULT 0 NOT NULL,
    requires_mfa integer DEFAULT 0 NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    rule_version text DEFAULT 'risk-v1'::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: config_diff_source_links; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_diff_source_links (
    id text NOT NULL,
    device_id text NOT NULL,
    snapshot_a_id text NOT NULL,
    snapshot_b_id text NOT NULL,
    source_type text NOT NULL,
    source_id text NOT NULL,
    source_label text DEFAULT ''::text NOT NULL,
    linked_by text DEFAULT ''::text NOT NULL,
    linked_at text NOT NULL
);


--
-- Name: config_drift_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_drift_results (
    id text NOT NULL,
    device_id text NOT NULL,
    hostname text,
    baseline_snapshot_id text,
    current_snapshot_id text,
    drift_status text DEFAULT 'unknown'::text NOT NULL,
    added_lines integer DEFAULT 0,
    removed_lines integer DEFAULT 0,
    changed_lines integer DEFAULT 0,
    diff_summary text DEFAULT ''::text,
    checked_at text NOT NULL,
    baseline_source text DEFAULT 'previous'::text,
    diff_mode text DEFAULT 'normalized'::text
);


--
-- Name: config_golden_baselines; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_golden_baselines (
    id text NOT NULL,
    name text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    scope_json text DEFAULT '{}'::text NOT NULL,
    source_type text DEFAULT 'snapshot'::text NOT NULL,
    snapshot_id text DEFAULT ''::text NOT NULL,
    template_id text DEFAULT ''::text NOT NULL,
    expected_config text DEFAULT ''::text NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    created_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: config_search_audit; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_search_audit (
    id text NOT NULL,
    actor_username text DEFAULT ''::text NOT NULL,
    query_text text NOT NULL,
    search_type text NOT NULL,
    search_scope text NOT NULL,
    filters_json text DEFAULT '{}'::text NOT NULL,
    result_count integer DEFAULT 0 NOT NULL,
    duration_ms integer DEFAULT 0 NOT NULL,
    created_at text NOT NULL,
    result_device_count integer DEFAULT 0 NOT NULL,
    result_object_count integer DEFAULT 0 NOT NULL,
    result_line_count integer DEFAULT 0 NOT NULL,
    viewed_sensitive_content integer DEFAULT 0 NOT NULL,
    exported integer DEFAULT 0 NOT NULL,
    client_ip text DEFAULT ''::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL
);


--
-- Name: config_search_documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_search_documents (
    snapshot_id text NOT NULL,
    device_id text NOT NULL,
    content_hash text DEFAULT ''::text NOT NULL,
    parser_version text DEFAULT 'ncm-search-v1'::text NOT NULL,
    line_count integer DEFAULT 0 NOT NULL,
    object_count integer DEFAULT 0 NOT NULL,
    index_status text DEFAULT 'ready'::text NOT NULL,
    error_text text DEFAULT ''::text NOT NULL,
    indexed_at text NOT NULL
);


--
-- Name: config_search_index_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_search_index_jobs (
    id text NOT NULL,
    scope_type text DEFAULT 'all'::text NOT NULL,
    scope_value text DEFAULT ''::text NOT NULL,
    parser_version text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    total_items integer DEFAULT 0 NOT NULL,
    completed_items integer DEFAULT 0 NOT NULL,
    failed_items integer DEFAULT 0 NOT NULL,
    error_text text DEFAULT ''::text NOT NULL,
    requested_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    started_at text DEFAULT ''::text NOT NULL,
    completed_at text DEFAULT ''::text NOT NULL
);


--
-- Name: config_search_objects; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_search_objects (
    id text NOT NULL,
    snapshot_id text NOT NULL,
    device_id text NOT NULL,
    vendor text DEFAULT ''::text NOT NULL,
    object_type text NOT NULL,
    object_key text NOT NULL,
    start_line integer DEFAULT 0 NOT NULL,
    end_line integer DEFAULT 0 NOT NULL,
    search_text text DEFAULT ''::text NOT NULL,
    attributes_json text DEFAULT '{}'::text NOT NULL,
    parent_type text DEFAULT ''::text NOT NULL,
    parent_name text DEFAULT ''::text NOT NULL,
    object_hash text DEFAULT ''::text NOT NULL,
    first_seen_at text DEFAULT ''::text NOT NULL,
    last_seen_at text DEFAULT ''::text NOT NULL,
    current_present integer DEFAULT 1 NOT NULL,
    confidence real DEFAULT 0.0 NOT NULL
);


--
-- Name: config_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_snapshots (
    id text NOT NULL,
    device_id text,
    hostname text,
    vendor text,
    "timestamp" text,
    trigger text,
    author text,
    tag text DEFAULT ''::text,
    file_path text,
    size integer DEFAULT 0,
    raw_hash text DEFAULT ''::text,
    normalized_hash text DEFAULT ''::text,
    line_count integer DEFAULT 0,
    section_count integer DEFAULT 0,
    integrity_status text DEFAULT 'unknown'::text,
    lifecycle_status text DEFAULT 'stored_raw'::text,
    normalizer_version text DEFAULT 'ncm-v1'::text,
    collected_at text DEFAULT ''::text,
    task_id text DEFAULT ''::text,
    policy_id text DEFAULT ''::text,
    config_type text DEFAULT 'running'::text,
    has_unsaved_changes integer DEFAULT 0,
    unsaved_diff_summary text DEFAULT ''::text,
    platform text DEFAULT ''::text,
    os_version text DEFAULT ''::text,
    collection_source text DEFAULT 'unknown'::text,
    collection_task_id text DEFAULT ''::text,
    change_ticket_id text DEFAULT ''::text,
    operator_id text DEFAULT ''::text,
    credential_id text DEFAULT ''::text,
    command_used text DEFAULT ''::text,
    validation_status text DEFAULT 'unknown'::text,
    validation_message text DEFAULT ''::text,
    is_duplicate integer DEFAULT 0,
    is_baseline integer DEFAULT 0,
    is_latest integer DEFAULT 0,
    parent_snapshot_id text DEFAULT ''::text,
    updated_at text DEFAULT ''::text,
    storage_backend text DEFAULT 'local'::text NOT NULL,
    storage_bucket text DEFAULT ''::text NOT NULL,
    object_key text DEFAULT ''::text NOT NULL,
    object_version_id text DEFAULT ''::text NOT NULL,
    object_size integer DEFAULT 0 NOT NULL,
    object_sha256 text DEFAULT ''::text NOT NULL,
    content_type text DEFAULT ''::text NOT NULL,
    storage_status text DEFAULT 'LEGACY'::text NOT NULL,
    storage_error text DEFAULT ''::text NOT NULL,
    storage_updated_at text DEFAULT ''::text NOT NULL,
    storage_spool_path text DEFAULT ''::text NOT NULL,
    storage_config_id text
);


--
-- Name: config_template_compatibility; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_template_compatibility (
    id text NOT NULL,
    template_id text NOT NULL,
    vendor text DEFAULT ''::text NOT NULL,
    platform text DEFAULT ''::text NOT NULL,
    model_pattern text DEFAULT ''::text NOT NULL,
    min_version text DEFAULT ''::text NOT NULL,
    max_version text DEFAULT ''::text NOT NULL,
    required_capabilities_json text DEFAULT '[]'::text CONSTRAINT config_template_compatibili_required_capabilities_json_not_null NOT NULL,
    excluded_versions_json text DEFAULT '[]'::text NOT NULL
);


--
-- Name: config_template_favorites; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_template_favorites (
    template_id text NOT NULL,
    username text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: config_template_import_audit; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_template_import_audit (
    id text NOT NULL,
    template_id text NOT NULL,
    source_type text DEFAULT 'custom'::text NOT NULL,
    source_name text DEFAULT ''::text NOT NULL,
    checksum text NOT NULL,
    expected_checksum text DEFAULT ''::text NOT NULL,
    signature_status text DEFAULT 'unsigned'::text NOT NULL,
    imported_by text NOT NULL,
    imported_at text NOT NULL
);


--
-- Name: config_template_parameter_profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_template_parameter_profiles (
    id text NOT NULL,
    template_id text NOT NULL,
    template_version text NOT NULL,
    name text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    values_json text DEFAULT '{}'::text NOT NULL,
    value_sources_json text DEFAULT '{}'::text NOT NULL,
    scope text DEFAULT 'private'::text NOT NULL,
    is_default integer DEFAULT 0 NOT NULL,
    created_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: config_template_render_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_template_render_history (
    id text NOT NULL,
    template_id text NOT NULL,
    template_version text NOT NULL,
    parameter_profile_id text DEFAULT ''::text NOT NULL,
    parameters_json text DEFAULT '{}'::text NOT NULL,
    rendered_output text DEFAULT ''::text NOT NULL,
    render_status text NOT NULL,
    validation_result_json text DEFAULT '{}'::text NOT NULL,
    created_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: config_template_reviews; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_template_reviews (
    id text NOT NULL,
    template_id text NOT NULL,
    template_version text NOT NULL,
    action text NOT NULL,
    note text DEFAULT ''::text NOT NULL,
    reviewer text NOT NULL,
    reviewed_at text NOT NULL
);


--
-- Name: config_template_task_drafts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_template_task_drafts (
    id text NOT NULL,
    template_id text NOT NULL,
    template_version text NOT NULL,
    parameter_profile_id text DEFAULT ''::text NOT NULL,
    parameters_json text DEFAULT '{}'::text NOT NULL,
    rendered_output text DEFAULT ''::text NOT NULL,
    render_summary_json text DEFAULT '{}'::text NOT NULL,
    risk_level text DEFAULT 'low'::text NOT NULL,
    validation_result_json text DEFAULT '{}'::text NOT NULL,
    status text DEFAULT 'draft'::text NOT NULL,
    created_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: config_template_tests; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_template_tests (
    id text NOT NULL,
    template_id text NOT NULL,
    template_version text DEFAULT '1.0'::text NOT NULL,
    name text NOT NULL,
    parameters_json text DEFAULT '{}'::text NOT NULL,
    expected_contains_json text DEFAULT '[]'::text NOT NULL,
    expected_not_contains_json text DEFAULT '[]'::text NOT NULL,
    expected_risk_level text DEFAULT ''::text NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    last_status text DEFAULT 'never'::text NOT NULL,
    last_result_json text DEFAULT '{}'::text NOT NULL,
    last_run_at text DEFAULT ''::text NOT NULL,
    created_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: config_template_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.config_template_versions (
    id text NOT NULL,
    template_id text NOT NULL,
    version text NOT NULL,
    source text NOT NULL,
    rollback_source text DEFAULT ''::text NOT NULL,
    variable_schema_json text DEFAULT '[]'::text NOT NULL,
    example_values_json text DEFAULT '{}'::text NOT NULL,
    render_options_json text DEFAULT '{}'::text NOT NULL,
    change_summary text DEFAULT ''::text NOT NULL,
    checksum text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'draft'::text NOT NULL,
    created_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    published_at text DEFAULT ''::text NOT NULL
);


--
-- Name: credential_password_sync_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.credential_password_sync_jobs (
    job_id text NOT NULL,
    credential_id text NOT NULL,
    new_password text DEFAULT ''::text,
    new_enable_password text DEFAULT ''::text,
    actor_username text DEFAULT ''::text,
    status text DEFAULT 'queued'::text NOT NULL,
    central_commit_status text DEFAULT 'pending'::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    central_committed_at text DEFAULT ''::text
);


--
-- Name: credential_password_sync_locks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.credential_password_sync_locks (
    credential_id text NOT NULL,
    job_id text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: credential_password_sync_targets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.credential_password_sync_targets (
    job_target_id text NOT NULL,
    job_id text NOT NULL,
    device_id text NOT NULL,
    role text NOT NULL,
    target_username text DEFAULT ''::text,
    old_target_password text DEFAULT ''::text,
    old_admin_username text DEFAULT ''::text,
    old_admin_password text DEFAULT ''::text,
    old_enable_password text DEFAULT ''::text,
    device_snapshot_json text DEFAULT '{}'::text NOT NULL
);


--
-- Name: credentials; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.credentials (
    id text NOT NULL,
    credential_name text,
    credential_type text,
    username text DEFAULT ''::text,
    account_role text DEFAULT 'unbound'::text,
    encrypted_password text DEFAULT ''::text,
    enable_password text DEFAULT ''::text,
    private_key text DEFAULT ''::text,
    snmp_community text DEFAULT ''::text,
    created_at text,
    snmp_server text DEFAULT ''::text,
    snmp_security_level text DEFAULT 'authPriv'::text NOT NULL,
    snmp_auth_protocol text DEFAULT 'SHA'::text NOT NULL,
    snmp_auth_password text DEFAULT ''::text NOT NULL,
    snmp_priv_protocol text DEFAULT 'AES'::text NOT NULL,
    snmp_priv_password text DEFAULT ''::text NOT NULL,
    snmp_context_name text DEFAULT ''::text NOT NULL
);


--
-- Name: custom_scenarios; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.custom_scenarios (
    id text NOT NULL,
    data_json text NOT NULL,
    tenant_id text,
    created_by text DEFAULT 'admin'::text,
    created_at text,
    updated_at text
);


--
-- Name: device_collection_status; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.device_collection_status (
    device_id text NOT NULL,
    collector text NOT NULL,
    status text DEFAULT 'unknown'::text NOT NULL,
    transport text DEFAULT ''::text,
    source text DEFAULT ''::text,
    last_attempt_at text,
    last_success_at text,
    duration_ms real,
    consecutive_failures integer DEFAULT 0,
    coverage_total integer DEFAULT 0,
    coverage_supported integer DEFAULT 0,
    error_code text DEFAULT ''::text,
    error_message text DEFAULT ''::text,
    metadata_json text DEFAULT '{}'::text,
    next_retry_at text,
    failure_class text DEFAULT ''::text,
    circuit_state text DEFAULT 'closed'::text,
    last_failure_at text,
    updated_at text NOT NULL
);


--
-- Name: device_health_samples; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.device_health_samples (
    ts text NOT NULL,
    device_id text NOT NULL,
    hostname text,
    status text,
    health_status text NOT NULL,
    health_score integer NOT NULL,
    open_alert_count integer DEFAULT 0,
    critical_open_alerts integer DEFAULT 0,
    major_open_alerts integer DEFAULT 0,
    warning_open_alerts integer DEFAULT 0,
    interface_down_count integer DEFAULT 0,
    interface_flap_count integer DEFAULT 0,
    high_util_interface_count integer DEFAULT 0,
    interface_error_count integer DEFAULT 0,
    health_summary text DEFAULT ''::text,
    health_reasons_json text DEFAULT '[]'::text,
    health_score_available integer DEFAULT 1 NOT NULL,
    availability_status text DEFAULT 'unknown'::text NOT NULL,
    collection_status text DEFAULT 'unknown'::text NOT NULL,
    data_confidence integer DEFAULT 0 NOT NULL
);


--
-- Name: device_telemetry_hourly; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.device_telemetry_hourly (
    ts_hour text NOT NULL,
    device_id text NOT NULL,
    samples integer DEFAULT 0,
    avg_cpu_load real,
    max_cpu_load real,
    avg_cpu_util real,
    max_cpu_util real,
    avg_mem_avail real,
    max_mem_avail real,
    avg_swap_util real,
    max_swap_util real,
    avg_io_wait real,
    max_io_wait real,
    avg_io_latency real,
    max_io_latency real,
    avg_disk_util real,
    max_disk_util real,
    avg_inode_util real,
    max_inode_util real,
    avg_tcp_conns real,
    max_tcp_conns real,
    avg_tcp_retrans real,
    max_tcp_retrans real,
    avg_tcp_estab real,
    max_tcp_estab real,
    avg_tcp_time_wait real,
    max_tcp_time_wait real,
    avg_tcp_close_wait real,
    max_tcp_close_wait real,
    avg_tcp_syn_recv real,
    max_tcp_syn_recv real,
    avg_tcp_listen real,
    max_tcp_listen real,
    avg_process_health real
);


--
-- Name: device_telemetry_samples; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.device_telemetry_samples (
    ts text NOT NULL,
    device_id text NOT NULL,
    cpu_load real,
    cpu_util real,
    mem_avail real,
    swap_util real,
    io_wait real,
    io_latency real,
    disk_util real,
    inode_util real,
    tcp_conns integer,
    tcp_retrans real,
    tcp_estab integer,
    tcp_time_wait integer,
    tcp_close_wait integer,
    tcp_syn_recv integer,
    tcp_listen integer,
    process_health integer,
    service_sshd integer DEFAULT 0,
    service_crond integer DEFAULT 0,
    service_docker integer DEFAULT 0
);


--
-- Name: device_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.device_types (
    id text NOT NULL,
    vendor text DEFAULT ''::text NOT NULL,
    model text DEFAULT ''::text NOT NULL,
    part_number text DEFAULT ''::text,
    u_height integer DEFAULT 1,
    device_role text DEFAULT 'switch'::text,
    is_full_depth integer DEFAULT 1,
    depth_class text DEFAULT 'unknown'::text NOT NULL,
    width_mm integer,
    depth_mm integer,
    height_mm integer,
    weight_kg numeric,
    dimension_status text DEFAULT 'unknown'::text NOT NULL,
    default_mount_kind text DEFAULT 'u_mount'::text NOT NULL,
    model_family text DEFAULT ''::text NOT NULL,
    catalog_key text DEFAULT ''::text NOT NULL,
    description text DEFAULT ''::text,
    created_at text,
    updated_at text,
    power_watts integer DEFAULT 0
);


--
-- Name: devices; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.devices (
    id text NOT NULL,
    hostname text,
    ip_address text,
    platform text,
    status text,
    compliance text,
    sn text,
    model text,
    version text,
    role text,
    site text,
    uptime text,
    connection_method text,
    username text,
    password text,
    current_config text,
    config_history text,
    cpu_usage integer DEFAULT 0,
    memory_usage integer DEFAULT 0,
    snmp_community text DEFAULT 'public'::text,
    snmp_port integer DEFAULT 161,
    snmp_cpu_oid text DEFAULT ''::text,
    snmp_memory_oid text DEFAULT ''::text,
    snmp_metric_profile_id text DEFAULT ''::text,
    cpu_history text DEFAULT '[]'::text,
    memory_history text DEFAULT '[]'::text,
    temp integer DEFAULT 35,
    fan_status text DEFAULT 'ok'::text,
    psu_status text DEFAULT 'redundant'::text,
    sys_name text,
    sys_location text,
    sys_contact text,
    credential_source text DEFAULT 'local'::text,
    vault_path text DEFAULT ''::text,
    ports_count integer DEFAULT 0,
    ports_bandwidth_gbps real DEFAULT 0.0,
    switching_capacity_gbps real DEFAULT 0.0,
    snmp_collection_enabled boolean DEFAULT true NOT NULL,
    normal_username text DEFAULT ''::text,
    normal_password text DEFAULT ''::text,
    admin_username text DEFAULT ''::text,
    admin_password text DEFAULT ''::text,
    auth_model text DEFAULT 'single'::text,
    normal_password_last_rotated text DEFAULT ''::text,
    normal_password_expires_at text DEFAULT ''::text,
    admin_password_last_rotated text DEFAULT ''::text,
    admin_password_expires_at text DEFAULT ''::text,
    enable_password_last_rotated text DEFAULT ''::text,
    enable_password_expires_at text DEFAULT ''::text,
    management_port integer DEFAULT 22,
    is_managed integer DEFAULT 0,
    takeover_error text DEFAULT ''::text,
    tenant_id text DEFAULT 'tenant-default'::text,
    site_id text DEFAULT ''::text,
    device_group_id text DEFAULT ''::text,
    rack_id text DEFAULT ''::text,
    device_type_id text DEFAULT ''::text,
    asset_tag text DEFAULT ''::text,
    serial_number text DEFAULT ''::text,
    os_version text DEFAULT ''::text,
    firmware_version text DEFAULT ''::text,
    lifecycle_status text DEFAULT 'staging'::text,
    purchase_date text DEFAULT ''::text,
    warranty_expire text DEFAULT ''::text,
    owner_team text DEFAULT ''::text,
    criticality text DEFAULT 'P3'::text,
    monitoring_enabled integer DEFAULT 1,
    config_backup_enabled integer DEFAULT 1,
    last_discovered text DEFAULT ''::text,
    collection_policy_json text DEFAULT '{}'::text,
    source_type text DEFAULT 'manual'::text,
    source_ref text DEFAULT ''::text,
    confidence real DEFAULT 1.0,
    last_confirmed_at text,
    last_observed_at text,
    confirmed_by text DEFAULT ''::text,
    asset_id text,
    credential_id text,
    admin_credential_id text DEFAULT ''::text,
    snmp_credential_id text DEFAULT ''::text,
    vendor text DEFAULT ''::text,
    enable_password text DEFAULT ''::text,
    priv_username text DEFAULT ''::text,
    onboarding_status text DEFAULT 'active'::text,
    onboarding_updated_at text DEFAULT ''::text,
    password_last_rotated text DEFAULT ''::text,
    password_expires_at text DEFAULT ''::text,
    rotation_status text DEFAULT ''::text,
    device_category text DEFAULT ''::text,
    function text DEFAULT ''::text,
    zone text DEFAULT 'Unknown'::text,
    power_watts integer DEFAULT 0,
    ssh_algorithm_profile text DEFAULT 'auto'::text NOT NULL,
    platform_profile_id text,
    platform_source text DEFAULT 'LEGACY'::text,
    platform_locked integer DEFAULT 0,
    ssh_host_key_fingerprint text DEFAULT ''::text,
    vsys_id text DEFAULT 'default'::text NOT NULL,
    ha_cluster_id text DEFAULT ''::text,
    ha_role text DEFAULT 'STANDALONE'::text NOT NULL,
    base_mac text DEFAULT ''::text,
    CONSTRAINT ck_devices_ssh_algorithm_profile CHECK ((ssh_algorithm_profile = ANY (ARRAY['auto'::text, 'modern'::text, 'legacy_compat'::text, 'legacy_break_glass'::text])))
);


--
-- Name: discovery_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.discovery_jobs (
    id text NOT NULL,
    job_type text NOT NULL,
    target text NOT NULL,
    status text NOT NULL,
    start_time text NOT NULL,
    finish_time text,
    result text DEFAULT '{}'::text
);


--
-- Name: discovery_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.discovery_observations (
    id text NOT NULL,
    run_id text NOT NULL,
    source_device_id text,
    source_type text NOT NULL,
    observed_type text NOT NULL,
    observed_key text NOT NULL,
    payload_json text DEFAULT '{}'::text,
    confidence real DEFAULT 0.5,
    first_seen_at text NOT NULL,
    last_seen_at text NOT NULL,
    is_active integer DEFAULT 1
);


--
-- Name: discovery_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.discovery_runs (
    id text NOT NULL,
    run_type text DEFAULT 'network'::text NOT NULL,
    status text DEFAULT 'queued'::text NOT NULL,
    requested_by text DEFAULT 'system'::text,
    scope_json text DEFAULT '{}'::text,
    started_at text NOT NULL,
    completed_at text,
    summary_json text DEFAULT '{}'::text
);


--
-- Name: endpoint_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.endpoint_history (
    id text NOT NULL,
    ip text NOT NULL,
    mac text NOT NULL,
    old_switch_id text,
    old_switch_port text,
    old_vlan text,
    new_switch_id text,
    new_switch_port text,
    new_vlan text,
    drift_type text NOT NULL,
    detected_at text NOT NULL
);


--
-- Name: events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.events (
    event_id text NOT NULL,
    event_type text NOT NULL,
    event_source text NOT NULL,
    event_time text NOT NULL,
    payload text DEFAULT '{}'::text
);


--
-- Name: execution_device_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.execution_device_results (
    id text NOT NULL,
    execution_id text NOT NULL,
    device_id text,
    hostname text DEFAULT ''::text,
    ip_address text DEFAULT ''::text,
    status text DEFAULT 'pending'::text,
    error_message text DEFAULT ''::text,
    phases_json text DEFAULT '{}'::text,
    started_at text,
    completed_at text,
    duration_ms integer DEFAULT 0,
    phases_encrypted text,
    raw_output_expires_at text
);


--
-- Name: global_notification_channels; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.global_notification_channels (
    platform text NOT NULL,
    webhook_url text,
    enabled integer DEFAULT 0,
    secret text DEFAULT ''::text,
    creator_username text,
    updated_at text
);


--
-- Name: global_vars; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.global_vars (
    id text NOT NULL,
    key text,
    value text,
    created_at text DEFAULT ''::text,
    updated_at text DEFAULT ''::text
);


--
-- Name: host_resource_samples; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.host_resource_samples (
    ts text NOT NULL,
    status text NOT NULL,
    cpu_percent real,
    memory_percent real,
    disk_percent real,
    load_1m real,
    process_memory_mb real,
    process_cpu_percent real,
    memory_used_gb real,
    memory_total_gb real,
    disk_used_gb real,
    disk_total_gb real,
    disk_free_gb real,
    uptime_hours real,
    database_ok integer DEFAULT 0,
    database_status text DEFAULT ''::text
);


--
-- Name: incident_ticket_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident_ticket_events (
    id text NOT NULL,
    ticket_id text NOT NULL,
    event_type text NOT NULL,
    actor_id text DEFAULT ''::text NOT NULL,
    actor_username text DEFAULT ''::text NOT NULL,
    details_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    source_status text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: incident_ticket_links; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident_ticket_links (
    id text NOT NULL,
    ticket_id text NOT NULL,
    change_order_id text NOT NULL,
    linked_by_id text DEFAULT ''::text NOT NULL,
    linked_by_username text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: incident_tickets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.incident_tickets (
    id text NOT NULL,
    ticket_number text NOT NULL,
    source_incident_id text NOT NULL,
    tenant_id text NOT NULL,
    title text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    severity text DEFAULT 'warning'::text NOT NULL,
    priority text DEFAULT 'P3'::text NOT NULL,
    status text DEFAULT 'open'::text NOT NULL,
    primary_device_id text,
    site_id text DEFAULT ''::text NOT NULL,
    device_group_id text DEFAULT ''::text NOT NULL,
    assigned_group_id text,
    assignee_id text,
    assignee_username text DEFAULT ''::text NOT NULL,
    created_by_id text DEFAULT ''::text NOT NULL,
    created_by_username text DEFAULT ''::text NOT NULL,
    merged_into_id text,
    source_status text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    closed_at timestamp with time zone,
    CONSTRAINT incident_tickets_status_check CHECK ((status = ANY (ARRAY['open'::text, 'in_progress'::text, 'pending_confirmation'::text, 'closed'::text, 'cancelled'::text, 'merged'::text])))
);


--
-- Name: inspection_correlation_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.inspection_correlation_rules (
    id text NOT NULL,
    name text NOT NULL,
    name_zh text NOT NULL,
    description text DEFAULT ''::text,
    severity text DEFAULT 'warning'::text NOT NULL,
    suggestion text DEFAULT ''::text,
    conditions_json text DEFAULT '[]'::text NOT NULL,
    enabled integer DEFAULT 1,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: inspection_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.inspection_items (
    id text NOT NULL,
    name text NOT NULL,
    name_zh text NOT NULL,
    category text NOT NULL,
    check_key text NOT NULL,
    description text DEFAULT ''::text,
    method text DEFAULT 'SNMP'::text,
    command text DEFAULT ''::text,
    script_id text DEFAULT ''::text,
    warning_threshold real,
    critical_threshold real,
    vendor text DEFAULT ''::text,
    oid text DEFAULT ''::text,
    unit text DEFAULT ''::text NOT NULL,
    threshold_direction text DEFAULT 'above'::text NOT NULL,
    use_admin_creds integer DEFAULT 0,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    parse_type text DEFAULT 'numeric'::text,
    textfsm_template text DEFAULT ''::text,
    parse_field text DEFAULT ''::text,
    parse_filter text DEFAULT ''::text,
    fallback_regex text DEFAULT ''::text,
    enabled integer DEFAULT 1,
    expected_value text DEFAULT ''::text
);


--
-- Name: inspection_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.inspection_results (
    id text NOT NULL,
    run_id text NOT NULL,
    device_id text NOT NULL,
    hostname text DEFAULT ''::text,
    ip_address text DEFAULT ''::text,
    platform text DEFAULT ''::text,
    role text DEFAULT ''::text,
    site text DEFAULT ''::text,
    ping_ok integer DEFAULT 0,
    ping_latency_ms real,
    ssh_ok integer DEFAULT 0,
    ssh_error text DEFAULT ''::text,
    health_score integer,
    health_status text DEFAULT 'unknown'::text,
    cpu_usage real,
    memory_usage real,
    temperature real,
    fan_status text DEFAULT ''::text,
    psu_status text DEFAULT ''::text,
    interface_total integer DEFAULT 0,
    interface_up integer DEFAULT 0,
    interface_down integer DEFAULT 0,
    interface_flapping integer DEFAULT 0,
    interface_high_util integer DEFAULT 0,
    interface_errors integer DEFAULT 0,
    open_alerts integer DEFAULT 0,
    critical_alerts integer DEFAULT 0,
    compliance_status text DEFAULT 'unknown'::text,
    compliance_findings integer DEFAULT 0,
    findings_json text DEFAULT '[]'::text,
    metrics_json text DEFAULT '{}'::text,
    checked_at text NOT NULL,
    raw_outputs_json text DEFAULT '{}'::text,
    analysis_json text DEFAULT '[]'::text,
    correlated_risks_json text DEFAULT '[]'::text,
    exception_type text DEFAULT ''::text
);


--
-- Name: inspection_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.inspection_runs (
    id text NOT NULL,
    schedule_id text,
    trigger_type text DEFAULT 'manual'::text NOT NULL,
    scope_type text DEFAULT 'all'::text NOT NULL,
    scope_filter text DEFAULT ''::text,
    status text DEFAULT 'pending'::text NOT NULL,
    started_at text NOT NULL,
    completed_at text,
    total_devices integer DEFAULT 0,
    success_count integer DEFAULT 0,
    failed_count integer DEFAULT 0,
    unreachable_count integer DEFAULT 0,
    healthy_count integer DEFAULT 0,
    warning_count integer DEFAULT 0,
    critical_count integer DEFAULT 0,
    avg_health_score real DEFAULT 0,
    summary_json text DEFAULT '{}'::text,
    created_by text DEFAULT 'system'::text,
    analysis_summary_json text DEFAULT '{}'::text
);


--
-- Name: inspection_schedules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.inspection_schedules (
    id text NOT NULL,
    name text NOT NULL,
    cron_expr text NOT NULL,
    scope_type text DEFAULT 'all'::text NOT NULL,
    scope_filter text DEFAULT ''::text,
    enabled integer DEFAULT 1,
    created_by text DEFAULT 'system'::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    last_run_at text,
    scheduled_at text DEFAULT ''::text,
    expires_at text DEFAULT ''::text,
    description text DEFAULT ''::text,
    check_items text DEFAULT '[]'::text
);


--
-- Name: interface_telemetry_1m; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.interface_telemetry_1m (
    ts_minute text NOT NULL,
    device_id text NOT NULL,
    interface_name text NOT NULL,
    samples integer DEFAULT 0,
    avg_in_bps real,
    max_in_bps real,
    avg_out_bps real,
    max_out_bps real,
    avg_bw_in_pct real,
    max_bw_in_pct real,
    avg_bw_out_pct real,
    max_bw_out_pct real,
    in_pkts_sum numeric DEFAULT 0,
    out_pkts_sum numeric DEFAULT 0,
    err_delta_sum numeric DEFAULT 0,
    discard_delta_sum numeric DEFAULT 0,
    fcs_sum numeric DEFAULT 0
);


--
-- Name: interface_telemetry_raw; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.interface_telemetry_raw (
    id integer NOT NULL,
    ts text NOT NULL,
    device_id text NOT NULL,
    interface_name text NOT NULL,
    status text,
    speed_mbps real,
    in_bps real,
    out_bps real,
    bw_in_pct real,
    bw_out_pct real,
    in_pkts numeric(20,0),
    out_pkts numeric(20,0),
    in_errors bigint,
    out_errors bigint,
    in_discards bigint,
    out_discards bigint,
    fcs_errors numeric(20,0),
    frame_too_long_errors numeric(20,0),
    mac_rx_errors numeric(20,0),
    symbol_errors numeric(20,0),
    packet_counter_source text,
    fcs_source text
);


--
-- Name: interface_telemetry_raw_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.interface_telemetry_raw_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: interface_telemetry_raw_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.interface_telemetry_raw_id_seq OWNED BY public.interface_telemetry_raw.id;


--
-- Name: interfaces; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.interfaces (
    id text NOT NULL,
    device_id text NOT NULL,
    interface_name text NOT NULL,
    description text DEFAULT ''::text,
    admin_status text DEFAULT 'down'::text,
    oper_status text DEFAULT 'down'::text,
    mac_address text DEFAULT ''::text,
    mtu integer DEFAULT 1500,
    speed real DEFAULT 0.0,
    interface_type text DEFAULT 'physical'::text,
    duplex text DEFAULT 'auto'::text,
    bandwidth real DEFAULT 0.0,
    parent_interface_id text,
    channel_group integer,
    vrf_id text,
    switchport_mode text DEFAULT 'access'::text,
    access_vlan integer,
    native_vlan integer,
    allowed_vlans text DEFAULT ''::text,
    ip_enabled integer DEFAULT 0,
    last_flapped text,
    interface_role text DEFAULT 'unclassified'::text NOT NULL,
    utilization_warn_pct numeric(5,2) DEFAULT 60 NOT NULL,
    utilization_high_pct numeric(5,2) DEFAULT 75 NOT NULL,
    utilization_critical_pct numeric(5,2) DEFAULT 90 NOT NULL,
    name_raw text DEFAULT ''::text,
    name_display text DEFAULT ''::text,
    primary_ip text DEFAULT ''::text,
    ip_address text DEFAULT ''::text,
    ip_prefix_length integer,
    ip_version integer,
    is_l3 boolean DEFAULT false,
    last_change text,
    last_seen text,
    lag_id text DEFAULT ''::text,
    vlan_mode text DEFAULT 'access'::text,
    source_type text DEFAULT 'manual'::text,
    source_ref text DEFAULT ''::text,
    confidence real DEFAULT 1.0,
    last_confirmed_at text,
    last_observed_at text,
    confirmed_by text DEFAULT ''::text,
    aggregation_protocol text DEFAULT ''::text NOT NULL,
    if_index integer,
    status_observed_at text,
    status_observation_source text DEFAULT ''::text NOT NULL,
    certified_admin_status text,
    certified_oper_status text,
    encap_vlan_id integer,
    CONSTRAINT interfaces_monitoring_role_chk CHECK ((interface_role = ANY (ARRAY['uplink'::text, 'wan'::text, 'transit'::text, 'server'::text, 'storage'::text, 'management'::text, 'access'::text, 'loopback'::text, 'other'::text, 'unclassified'::text]))),
    CONSTRAINT interfaces_monitoring_utilization_order_chk CHECK (((utilization_warn_pct >= (0)::numeric) AND (utilization_warn_pct < utilization_high_pct) AND (utilization_high_pct < utilization_critical_pct) AND (utilization_critical_pct <= (100)::numeric)))
);


--
-- Name: ip_addresses; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ip_addresses (
    id text NOT NULL,
    subnet_id text NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    address text NOT NULL,
    pool_id text,
    hostname text DEFAULT ''::text,
    device_id text,
    interface_name text DEFAULT ''::text,
    mac_address text DEFAULT ''::text,
    device_type text DEFAULT ''::text,
    status text DEFAULT 'active'::text,
    description text DEFAULT ''::text,
    last_seen text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    ip_address text DEFAULT ''::text,
    prefix_id text DEFAULT ''::text,
    vrf_id text DEFAULT ''::text,
    tenant_id text DEFAULT 'tenant-default'::text,
    site_id text DEFAULT ''::text,
    interface_id text,
    address_inet inet NOT NULL,
    ip_version integer DEFAULT 0,
    released_at text,
    available_after text,
    expires_at text,
    purpose text DEFAULT ''::text,
    requested_by text DEFAULT ''::text,
    source_type text DEFAULT 'manual'::text,
    source_ref text DEFAULT ''::text,
    last_confirmed_at text,
    confirmed_by text DEFAULT ''::text,
    address_space_id text
);


--
-- Name: ip_inventory; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ip_inventory (
    ip text NOT NULL,
    mask text DEFAULT '255.255.255.255'::text NOT NULL,
    device_id text DEFAULT ''::text NOT NULL,
    interface text DEFAULT ''::text NOT NULL,
    type text NOT NULL,
    last_seen text NOT NULL,
    vrf_name text DEFAULT 'default'::text NOT NULL
);


--
-- Name: ip_subnets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ip_subnets (
    id text NOT NULL,
    name text DEFAULT ''::text NOT NULL,
    network text NOT NULL,
    prefix_len integer NOT NULL,
    vlan_id integer,
    vlan_name text DEFAULT ''::text,
    gateway text DEFAULT ''::text,
    description text DEFAULT ''::text,
    site text DEFAULT ''::text,
    status text DEFAULT 'active'::text,
    total_ips integer DEFAULT 0,
    used_ips integer DEFAULT 0,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: ipam_address_spaces; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_address_spaces (
    id text NOT NULL,
    security_tenant_id text NOT NULL,
    name text NOT NULL,
    kind text NOT NULL,
    vrf_id text,
    status text DEFAULT 'active'::text NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT ipam_address_spaces_kind_check CHECK ((kind = ANY (ARRAY['global'::text, 'vrf'::text]))),
    CONSTRAINT ipam_address_spaces_kind_vrf_chk CHECK ((((kind = 'global'::text) AND (vrf_id IS NULL)) OR ((kind = 'vrf'::text) AND (vrf_id IS NOT NULL)))),
    CONSTRAINT ipam_address_spaces_revision_check CHECK ((revision > 0)),
    CONSTRAINT ipam_address_spaces_status_check CHECK ((status = ANY (ARRAY['active'::text, 'inactive'::text])))
);


--
-- Name: ipam_aggregates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_aggregates (
    id text NOT NULL,
    prefix text NOT NULL,
    prefix_cidr cidr NOT NULL,
    ip_version smallint NOT NULL,
    rir_id text NOT NULL,
    date_added text DEFAULT ''::text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ipam_aggregates_ip_version_check CHECK ((ip_version = ANY (ARRAY[4, 6])))
);


--
-- Name: ipam_asns; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_asns (
    id text NOT NULL,
    asn bigint NOT NULL,
    rir_id text NOT NULL,
    site_id text,
    description text DEFAULT ''::text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ipam_asns_asn_check CHECK (((asn >= 1) AND (asn <= '4294967295'::bigint)))
);


--
-- Name: ipam_current_endpoint_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_current_endpoint_observations (
    source_device_id text NOT NULL,
    observation_source text NOT NULL,
    context_source text NOT NULL,
    context_type text NOT NULL,
    local_context_key text DEFAULT ''::text NOT NULL,
    local_context_name text DEFAULT ''::text NOT NULL,
    ip_address inet NOT NULL,
    mac_address text NOT NULL,
    interface_name text DEFAULT ''::text NOT NULL,
    normalized_interface_name text DEFAULT ''::text CONSTRAINT ipam_current_endpoint_observ_normalized_interface_name_not_null NOT NULL,
    vlan_key smallint DEFAULT 0 NOT NULL,
    generation bigint NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    run_id text DEFAULT ''::text NOT NULL,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT ck_ipam_current_endpoint_address_family CHECK ((((observation_source = 'arp'::text) AND (family(ip_address) = 4)) OR ((observation_source = 'ndp'::text) AND (family(ip_address) = 6)))),
    CONSTRAINT ck_ipam_current_endpoint_context_key CHECK (((context_type = 'unknown'::text) OR ((context_type = ANY (ARRAY['vrf'::text, 'global'::text])) AND (btrim(local_context_key) <> ''::text)))),
    CONSTRAINT ck_ipam_current_endpoint_observation_source CHECK ((observation_source = ANY (ARRAY['arp'::text, 'ndp'::text]))),
    CONSTRAINT ipam_current_endpoint_observations_context_source_check CHECK ((context_source = ANY (ARRAY['cli'::text, 'snmp'::text]))),
    CONSTRAINT ipam_current_endpoint_observations_context_type_check CHECK ((context_type = ANY (ARRAY['vrf'::text, 'global'::text, 'unknown'::text]))),
    CONSTRAINT ipam_current_endpoint_observations_generation_check CHECK ((generation > 0)),
    CONSTRAINT ipam_current_endpoint_observations_vlan_key_check CHECK (((vlan_key >= 0) AND (vlan_key <= 4094)))
);


--
-- Name: ipam_current_fdb_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_current_fdb_observations (
    source_device_id text NOT NULL,
    observation_source text NOT NULL,
    context_source text NOT NULL,
    context_type text NOT NULL,
    local_context_key text DEFAULT ''::text NOT NULL,
    local_context_name text DEFAULT ''::text NOT NULL,
    mac_address text NOT NULL,
    interface_name text DEFAULT ''::text NOT NULL,
    normalized_interface_name text DEFAULT ''::text CONSTRAINT ipam_current_fdb_observation_normalized_interface_name_not_null NOT NULL,
    vlan_key smallint DEFAULT 0 NOT NULL,
    entry_type text DEFAULT ''::text NOT NULL,
    generation bigint NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    run_id text DEFAULT ''::text NOT NULL,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT ck_ipam_current_fdb_context_key CHECK (((context_type = 'unknown'::text) OR ((context_type = ANY (ARRAY['vrf'::text, 'global'::text])) AND (btrim(local_context_key) <> ''::text)))),
    CONSTRAINT ipam_current_fdb_observations_context_source_check CHECK ((context_source = ANY (ARRAY['cli'::text, 'snmp'::text]))),
    CONSTRAINT ipam_current_fdb_observations_context_type_check CHECK ((context_type = ANY (ARRAY['vrf'::text, 'global'::text, 'unknown'::text]))),
    CONSTRAINT ipam_current_fdb_observations_generation_check CHECK ((generation > 0)),
    CONSTRAINT ipam_current_fdb_observations_observation_source_check CHECK ((observation_source = 'fdb'::text)),
    CONSTRAINT ipam_current_fdb_observations_vlan_key_check CHECK (((vlan_key >= 0) AND (vlan_key <= 4094)))
);


--
-- Name: ipam_current_fhrp_collection_states; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_current_fhrp_collection_states (
    device_id text NOT NULL,
    protocol text NOT NULL,
    latest_attempt_generation bigint DEFAULT 0 CONSTRAINT ipam_current_fhrp_collection_latest_attempt_generation_not_null NOT NULL,
    latest_status text DEFAULT 'never'::text NOT NULL,
    last_attempt_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    last_completed_at timestamp with time zone,
    last_success_generation bigint DEFAULT 0 CONSTRAINT ipam_current_fhrp_collection_s_last_success_generation_not_null NOT NULL,
    last_success_at timestamp with time zone,
    current_row_count integer DEFAULT 0 NOT NULL,
    last_error_code text DEFAULT ''::text NOT NULL,
    last_run_id text DEFAULT ''::text NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_ipam_current_fhrp_collection_state_count CHECK ((current_row_count >= 0)),
    CONSTRAINT ck_ipam_current_fhrp_collection_state_generation CHECK (((latest_attempt_generation >= 0) AND (last_success_generation >= 0))),
    CONSTRAINT ck_ipam_current_fhrp_collection_state_protocol CHECK ((protocol = ANY (ARRAY['hsrp'::text, 'vrrp'::text]))),
    CONSTRAINT ck_ipam_current_fhrp_collection_state_status CHECK ((latest_status = ANY (ARRAY['never'::text, 'running'::text, 'complete'::text, 'partial'::text, 'failed'::text, 'unsupported'::text])))
);


--
-- Name: ipam_current_fhrp_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_current_fhrp_observations (
    device_id text NOT NULL,
    protocol text NOT NULL,
    group_id integer NOT NULL,
    address_family smallint NOT NULL,
    interface_name text NOT NULL,
    normalized_interface_name text CONSTRAINT ipam_current_fhrp_observatio_normalized_interface_name_not_null NOT NULL,
    priority smallint,
    state text NOT NULL,
    master_address inet,
    virtual_ip inet,
    virtual_ip_key text DEFAULT ''::text NOT NULL,
    virtual_mac text,
    generation bigint NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    run_id text DEFAULT ''::text NOT NULL,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT ck_ipam_current_fhrp_observation_addresses CHECK ((((master_address IS NULL) OR ((address_family <> 0) AND (family(master_address) = address_family))) AND ((virtual_ip IS NULL) OR ((address_family <> 0) AND (family(virtual_ip) = address_family))))),
    CONSTRAINT ck_ipam_current_fhrp_observation_family CHECK ((address_family = ANY (ARRAY[0, 4, 6]))),
    CONSTRAINT ck_ipam_current_fhrp_observation_generation CHECK ((generation > 0)),
    CONSTRAINT ck_ipam_current_fhrp_observation_group CHECK ((group_id >= 0)),
    CONSTRAINT ck_ipam_current_fhrp_observation_priority CHECK (((priority IS NULL) OR ((priority >= 0) AND (priority <= 255)))),
    CONSTRAINT ck_ipam_current_fhrp_observation_protocol CHECK ((protocol = ANY (ARRAY['hsrp'::text, 'vrrp'::text]))),
    CONSTRAINT ck_ipam_current_fhrp_observation_state CHECK (((btrim(state) <> ''::text) AND (btrim(interface_name) <> ''::text) AND (btrim(normalized_interface_name) <> ''::text))),
    CONSTRAINT ck_ipam_current_fhrp_observation_virtual_ip_key CHECK ((((virtual_ip IS NULL) AND (virtual_ip_key = ''::text)) OR ((virtual_ip IS NOT NULL) AND (virtual_ip_key <> ''::text)))),
    CONSTRAINT ck_ipam_current_fhrp_observation_virtual_mac CHECK (((virtual_mac IS NULL) OR (virtual_mac ~ '^[0-9a-f]{2}(:[0-9a-f]{2}){5}$'::text)))
);


--
-- Name: ipam_device_routing_contexts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_device_routing_contexts (
    id text NOT NULL,
    device_id text NOT NULL,
    context_source text NOT NULL,
    context_type text NOT NULL,
    local_context_key text NOT NULL,
    local_context_name text DEFAULT ''::text NOT NULL,
    address_space_id text NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    last_verified_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ipam_device_routing_contexts_context_source_check CHECK ((context_source = ANY (ARRAY['cli'::text, 'snmp'::text]))),
    CONSTRAINT ipam_device_routing_contexts_context_type_check CHECK ((context_type = ANY (ARRAY['vrf'::text, 'global'::text]))),
    CONSTRAINT ipam_device_routing_contexts_local_context_key_check CHECK ((btrim(local_context_key) <> ''::text)),
    CONSTRAINT ipam_device_routing_contexts_revision_check CHECK ((revision > 0)),
    CONSTRAINT ipam_device_routing_contexts_status_check CHECK ((status = ANY (ARRAY['active'::text, 'disabled'::text])))
);


--
-- Name: ipam_dhcp_leases; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_dhcp_leases (
    id text NOT NULL,
    address text NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    address_space_id text,
    pool_id text,
    external_id text,
    scope_status text DEFAULT 'scope_unknown'::text NOT NULL,
    mac_address text NOT NULL,
    hostname text DEFAULT ''::text,
    dhcp_server text DEFAULT ''::text,
    lease_state text DEFAULT 'active'::text,
    tenant_id text DEFAULT 'tenant-default'::text,
    lease_start text DEFAULT ''::text,
    lease_end text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT ck_ipam_lease_scope_link CHECK ((((pool_id IS NULL) AND (address_space_id IS NULL) AND (scope_status = 'scope_unknown'::text)) OR ((pool_id IS NOT NULL) AND (address_space_id IS NOT NULL) AND (scope_status = 'scope_resolved'::text)))),
    CONSTRAINT ck_ipam_lease_scope_status CHECK ((scope_status = ANY (ARRAY['scope_unknown'::text, 'scope_resolved'::text])))
);


--
-- Name: ipam_discovery_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_discovery_observations (
    id text NOT NULL,
    snapshot_id text NOT NULL,
    source_type text NOT NULL,
    source_device_id text NOT NULL,
    source_device_name text DEFAULT ''::text NOT NULL,
    tenant_id text,
    site_id text,
    vrf_id text,
    vrf_context_status text DEFAULT 'unknown'::text NOT NULL,
    scope_status text DEFAULT 'scope_pending'::text NOT NULL,
    ip text,
    mac text,
    interface_name text DEFAULT ''::text NOT NULL,
    vlan text DEFAULT ''::text NOT NULL,
    source_identity_key text NOT NULL,
    source_observed_at text,
    timestamp_status text DEFAULT 'unknown'::text NOT NULL,
    projected_at text NOT NULL
);


--
-- Name: ipam_discovery_scope_assertions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_discovery_scope_assertions (
    id text NOT NULL,
    observation_id text,
    source_identity_key text NOT NULL,
    subnet_id text NOT NULL,
    tenant_id text NOT NULL,
    site_id text NOT NULL,
    vrf_id text DEFAULT ''::text NOT NULL,
    subnet_prefix text DEFAULT ''::text NOT NULL,
    prior_scope_status text DEFAULT 'scope_pending'::text NOT NULL,
    prior_tenant_id text,
    prior_site_id text,
    prior_vrf_id text,
    asserted_by text DEFAULT ''::text NOT NULL,
    asserted_at text NOT NULL,
    confirmation text DEFAULT 'confirmed_scope'::text NOT NULL
);


--
-- Name: ipam_discovery_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_discovery_snapshots (
    id text NOT NULL,
    collector text NOT NULL,
    device_id text NOT NULL,
    source_device_name text DEFAULT ''::text NOT NULL,
    tenant_id text,
    site_id text,
    vrf_id text,
    vrf_context_status text DEFAULT 'unknown'::text NOT NULL,
    scope_status text DEFAULT 'scope_pending'::text NOT NULL,
    source_run_id text DEFAULT ''::text NOT NULL,
    source_version text NOT NULL,
    source_status text DEFAULT 'unknown'::text NOT NULL,
    coverage_status text DEFAULT 'unavailable'::text NOT NULL,
    coverage_complete smallint DEFAULT 0 NOT NULL,
    coverage_reason text DEFAULT ''::text NOT NULL,
    entry_count integer DEFAULT 0 NOT NULL,
    observed_at text,
    projected_at text NOT NULL
);


--
-- Name: ipam_endpoint_collection_states; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_endpoint_collection_states (
    device_id text NOT NULL,
    observation_source text NOT NULL,
    context_source text NOT NULL,
    context_type text NOT NULL,
    local_context_key text DEFAULT ''::text NOT NULL,
    latest_attempt_generation bigint DEFAULT 0 CONSTRAINT ipam_endpoint_collection_sta_latest_attempt_generation_not_null NOT NULL,
    latest_status text DEFAULT 'unsupported'::text NOT NULL,
    last_attempt_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    last_success_generation bigint DEFAULT 0 CONSTRAINT ipam_endpoint_collection_state_last_success_generation_not_null NOT NULL,
    last_success_at timestamp with time zone,
    current_row_count integer DEFAULT 0 NOT NULL,
    last_error_code text DEFAULT ''::text NOT NULL,
    last_run_id text DEFAULT ''::text NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_ipam_endpoint_state_context_key CHECK (((context_type = 'unknown'::text) OR ((context_type = ANY (ARRAY['vrf'::text, 'global'::text])) AND (btrim(local_context_key) <> ''::text)))),
    CONSTRAINT ck_ipam_endpoint_state_generation_order CHECK ((last_success_generation <= latest_attempt_generation)),
    CONSTRAINT ck_ipam_endpoint_state_source CHECK ((observation_source = ANY (ARRAY['arp'::text, 'fdb'::text, 'ndp'::text]))),
    CONSTRAINT ipam_endpoint_collection_states_context_source_check CHECK ((context_source = ANY (ARRAY['cli'::text, 'snmp'::text]))),
    CONSTRAINT ipam_endpoint_collection_states_context_type_check CHECK ((context_type = ANY (ARRAY['vrf'::text, 'global'::text, 'unknown'::text]))),
    CONSTRAINT ipam_endpoint_collection_states_current_row_count_check CHECK ((current_row_count >= 0)),
    CONSTRAINT ipam_endpoint_collection_states_last_success_generation_check CHECK ((last_success_generation >= 0)),
    CONSTRAINT ipam_endpoint_collection_states_latest_attempt_generation_check CHECK ((latest_attempt_generation >= 0)),
    CONSTRAINT ipam_endpoint_collection_states_latest_status_check CHECK ((latest_status = ANY (ARRAY['running'::text, 'complete'::text, 'partial'::text, 'failed'::text, 'unsupported'::text, 'scope_unknown'::text])))
);


--
-- Name: ipam_fhrp_group_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_fhrp_group_members (
    id text NOT NULL,
    group_id text NOT NULL,
    device_id text NOT NULL,
    interface_id text,
    interface_name text NOT NULL,
    normalized_interface_name text NOT NULL,
    role text,
    priority integer,
    status text DEFAULT 'active'::text NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ipam_fhrp_group_members_interface_name_check CHECK ((btrim(interface_name) <> ''::text)),
    CONSTRAINT ipam_fhrp_group_members_normalized_interface_name_check CHECK ((btrim(normalized_interface_name) <> ''::text)),
    CONSTRAINT ipam_fhrp_group_members_priority_check CHECK (((priority >= 0) AND (priority <= 255))),
    CONSTRAINT ipam_fhrp_group_members_revision_check CHECK ((revision > 0)),
    CONSTRAINT ipam_fhrp_group_members_status_check CHECK ((status = ANY (ARRAY['active'::text, 'disabled'::text])))
);


--
-- Name: ipam_fhrp_group_vips; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_fhrp_group_vips (
    id text NOT NULL,
    group_id text NOT NULL,
    vip_id text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: ipam_fhrp_groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_fhrp_groups (
    id text NOT NULL,
    security_tenant_id text NOT NULL,
    address_space_id text NOT NULL,
    group_type text NOT NULL,
    protocol text NOT NULL,
    group_id text NOT NULL,
    address_family smallint NOT NULL,
    display_name text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ck_ipam_fhrp_group_protocol CHECK ((((group_type = 'fhrp'::text) AND (protocol = ANY (ARRAY['hsrp'::text, 'vrrp'::text]))) OR ((group_type = 'anycast'::text) AND (protocol = 'anycast'::text)))),
    CONSTRAINT ipam_fhrp_groups_address_family_check CHECK ((address_family = ANY (ARRAY[4, 6]))),
    CONSTRAINT ipam_fhrp_groups_group_id_check CHECK ((btrim(group_id) <> ''::text)),
    CONSTRAINT ipam_fhrp_groups_group_type_check CHECK ((group_type = ANY (ARRAY['fhrp'::text, 'anycast'::text]))),
    CONSTRAINT ipam_fhrp_groups_protocol_check CHECK ((protocol = ANY (ARRAY['hsrp'::text, 'vrrp'::text, 'anycast'::text]))),
    CONSTRAINT ipam_fhrp_groups_revision_check CHECK ((revision > 0)),
    CONSTRAINT ipam_fhrp_groups_status_check CHECK ((status = ANY (ARRAY['active'::text, 'disabled'::text])))
);


--
-- Name: ipam_idempotency_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_idempotency_records (
    tenant_id text NOT NULL,
    operation text NOT NULL,
    idempotency_key text NOT NULL,
    request_hash text NOT NULL,
    response_json jsonb NOT NULL,
    resource_type text NOT NULL,
    resource_id text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: ipam_pools; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_pools (
    id text NOT NULL,
    name text NOT NULL,
    prefix_id text NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    address_space_id text,
    start_ip text NOT NULL,
    end_ip text NOT NULL,
    description text DEFAULT ''::text,
    status text DEFAULT 'active'::text,
    management_mode text,
    allocation_allowed boolean,
    mark_populated boolean DEFAULT false NOT NULL,
    mark_utilized boolean DEFAULT false NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT ck_ipam_pools_management_mode CHECK (((management_mode IS NULL) OR (management_mode = ANY (ARRAY['local_static'::text, 'reserved'::text, 'external_dhcp'::text, 'external_other'::text])))),
    CONSTRAINT ck_ipam_pools_mode_allocation CHECK (((management_mode IS NULL) OR (management_mode = 'local_static'::text) OR (allocation_allowed IS FALSE)))
);


--
-- Name: ipam_rirs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_rirs (
    id text NOT NULL,
    name text NOT NULL,
    slug text DEFAULT ''::text NOT NULL,
    is_private boolean DEFAULT false NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: ipam_route_targets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_route_targets (
    id text NOT NULL,
    name text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);


--
-- Name: ipam_vips; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_vips (
    id text NOT NULL,
    address text NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    address_inet inet,
    prefix_id text,
    address_space_id text,
    vip_type text NOT NULL,
    device_id text,
    interface_name text DEFAULT ''::text,
    description text DEFAULT ''::text,
    real_servers text DEFAULT ''::text,
    status text DEFAULT 'active'::text,
    tenant_id text DEFAULT 'tenant-default'::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    backup_device_id text,
    CONSTRAINT ck_ipam_vips_scope_pair CHECK ((((prefix_id IS NULL) AND (address_space_id IS NULL) AND (address_inet IS NULL)) OR ((prefix_id IS NOT NULL) AND (address_space_id IS NOT NULL) AND (address_inet IS NOT NULL))))
);


--
-- Name: ipam_vlan_groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_vlan_groups (
    id text NOT NULL,
    name text NOT NULL,
    slug text DEFAULT ''::text NOT NULL,
    scope_type text DEFAULT ''::text NOT NULL,
    scope_id text DEFAULT ''::text NOT NULL,
    min_vid integer DEFAULT 1 NOT NULL,
    max_vid integer DEFAULT 4094 NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ipam_vlan_groups_check CHECK ((((max_vid >= 1) AND (max_vid <= 4094)) AND (max_vid >= min_vid))),
    CONSTRAINT ipam_vlan_groups_min_vid_check CHECK (((min_vid >= 1) AND (min_vid <= 4094))),
    CONSTRAINT ipam_vlan_groups_scope_type_check CHECK ((scope_type = ANY (ARRAY[''::text, 'site'::text])))
);


--
-- Name: ipam_vrf_route_targets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ipam_vrf_route_targets (
    vrf_id text NOT NULL,
    route_target_id text NOT NULL,
    direction text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT ipam_vrf_route_targets_direction_check CHECK ((direction = ANY (ARRAY['import'::text, 'export'::text])))
);


--
-- Name: job_artifacts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.job_artifacts (
    id text NOT NULL,
    job_id text NOT NULL,
    artifact_type text NOT NULL,
    name text NOT NULL,
    uri text NOT NULL,
    metadata_json text DEFAULT '{}'::text,
    created_at text NOT NULL
);


--
-- Name: job_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.job_events (
    id text NOT NULL,
    job_id text NOT NULL,
    event_type text NOT NULL,
    severity text DEFAULT 'info'::text,
    message text NOT NULL,
    details_json text DEFAULT '{}'::text,
    created_at text NOT NULL
);


--
-- Name: job_steps; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.job_steps (
    id text NOT NULL,
    job_id text NOT NULL,
    step_name text NOT NULL,
    step_order integer DEFAULT 0 NOT NULL,
    status text DEFAULT 'queued'::text NOT NULL,
    started_at text,
    finished_at text,
    error_message text DEFAULT ''::text,
    result_json text DEFAULT '{}'::text
);


--
-- Name: job_targets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.job_targets (
    id text NOT NULL,
    job_id text NOT NULL,
    target_type text DEFAULT 'device'::text NOT NULL,
    target_id text NOT NULL,
    site_id text,
    vendor text,
    status text DEFAULT 'queued'::text NOT NULL,
    attempt_count integer DEFAULT 0,
    started_at text,
    finished_at text,
    error_message text DEFAULT ''::text,
    result_json text DEFAULT '{}'::text
);


--
-- Name: jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.jobs (
    id text NOT NULL,
    device_id text,
    task_name text,
    status text,
    output text,
    created_at text,
    job_type text DEFAULT 'generic'::text,
    created_by text DEFAULT 'system'::text,
    started_at text,
    finished_at text,
    updated_at text,
    progress integer DEFAULT 0,
    total_targets integer DEFAULT 0,
    success_count integer DEFAULT 0,
    failed_count integer DEFAULT 0,
    cancel_requested integer DEFAULT 0,
    error_summary text DEFAULT ''::text,
    concurrency_limit integer DEFAULT 5,
    retry_limit integer DEFAULT 0,
    timeout_seconds integer DEFAULT 300,
    scope_json text DEFAULT '{}'::text
);


--
-- Name: kb_product_alias; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.kb_product_alias (
    id text NOT NULL,
    tenant_id text NOT NULL,
    product_model_id text NOT NULL,
    alias text NOT NULL,
    normalized_alias text NOT NULL,
    alias_kind text DEFAULT 'exact'::text NOT NULL,
    status text DEFAULT 'draft'::text NOT NULL,
    created_by text NOT NULL,
    created_at text NOT NULL,
    updated_by text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT kb_product_alias_alias_kind_check CHECK ((alias_kind = ANY (ARRAY['exact'::text, 'canonical'::text, 'prefix'::text, 'trigram'::text]))),
    CONSTRAINT kb_product_alias_status_check CHECK ((status = ANY (ARRAY['draft'::text, 'active'::text, 'disabled'::text, 'archived'::text, 'deleted'::text])))
);


--
-- Name: kb_product_family; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.kb_product_family (
    id text NOT NULL,
    tenant_id text NOT NULL,
    vendor_id text NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    source_kind text DEFAULT 'custom'::text NOT NULL,
    created_by text NOT NULL,
    created_at text NOT NULL,
    updated_by text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT kb_product_family_status_check CHECK ((status = ANY (ARRAY['draft'::text, 'active'::text, 'disabled'::text, 'archived'::text, 'deleted'::text])))
);


--
-- Name: kb_product_model; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.kb_product_model (
    id text NOT NULL,
    tenant_id text NOT NULL,
    series_id text NOT NULL,
    code text NOT NULL,
    display_name text NOT NULL,
    status text DEFAULT 'draft'::text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    review_status text DEFAULT 'manual_review'::text NOT NULL,
    source_refs_json text DEFAULT '[]'::text NOT NULL,
    software_scope_json text DEFAULT '{}'::text NOT NULL,
    platform_binding_advisory_json text DEFAULT '{}'::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    source_kind text DEFAULT 'custom'::text NOT NULL,
    created_by text NOT NULL,
    created_at text NOT NULL,
    updated_by text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT kb_product_model_status_check CHECK ((status = ANY (ARRAY['draft'::text, 'active'::text, 'disabled'::text, 'archived'::text, 'deleted'::text])))
);


--
-- Name: kb_product_series; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.kb_product_series (
    id text NOT NULL,
    tenant_id text NOT NULL,
    family_id text NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    source_kind text DEFAULT 'custom'::text NOT NULL,
    created_by text NOT NULL,
    created_at text NOT NULL,
    updated_by text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT kb_product_series_status_check CHECK ((status = ANY (ARRAY['draft'::text, 'active'::text, 'disabled'::text, 'archived'::text, 'deleted'::text])))
);


--
-- Name: kb_vendor; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.kb_vendor (
    id text NOT NULL,
    tenant_id text NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    source_kind text DEFAULT 'custom'::text NOT NULL,
    created_by text NOT NULL,
    created_at text NOT NULL,
    updated_by text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT kb_vendor_status_check CHECK ((status = ANY (ARRAY['draft'::text, 'active'::text, 'disabled'::text, 'archived'::text, 'deleted'::text])))
);


--
-- Name: legacy_user_rbac_assignments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.legacy_user_rbac_assignments (
    user_id text NOT NULL,
    previous_role text DEFAULT ''::text NOT NULL,
    previous_role_profile text DEFAULT ''::text NOT NULL,
    previous_scope_mode text DEFAULT ''::text NOT NULL,
    previous_scopes_json text DEFAULT '[]'::text NOT NULL,
    captured_at text NOT NULL
);


--
-- Name: librenms_device_bindings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.librenms_device_bindings (
    id text NOT NULL,
    tenant_id text NOT NULL,
    asset_id text NOT NULL,
    device_id text NOT NULL,
    instance_id text NOT NULL,
    librenms_device_id text,
    librenms_hostname text DEFAULT ''::text NOT NULL,
    collector_id text DEFAULT ''::text NOT NULL,
    poller_group text DEFAULT ''::text NOT NULL,
    desired_state text DEFAULT 'enabled'::text NOT NULL,
    sync_status text DEFAULT 'pending'::text NOT NULL,
    last_sync_at timestamp with time zone,
    last_discovery_at timestamp with time zone,
    last_poll_at timestamp with time zone,
    last_error_code text DEFAULT ''::text NOT NULL,
    last_error_text text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT librenms_device_bindings_asset_id_check CHECK ((btrim(asset_id) <> ''::text)),
    CONSTRAINT librenms_device_bindings_desired_state_check CHECK ((desired_state = ANY (ARRAY['enabled'::text, 'disabled'::text]))),
    CONSTRAINT librenms_device_bindings_librenms_device_id_check CHECK (((librenms_device_id IS NULL) OR (btrim(librenms_device_id) <> ''::text))),
    CONSTRAINT librenms_device_bindings_sync_status_check CHECK ((sync_status = ANY (ARRAY['pending'::text, 'synced'::text, 'failed'::text, 'disabled'::text]))),
    CONSTRAINT librenms_device_bindings_tenant_id_check CHECK ((btrim(tenant_id) <> ''::text))
);


--
-- Name: librenms_instances; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.librenms_instances (
    id text NOT NULL,
    display_name text NOT NULL,
    base_url text NOT NULL,
    token_credential_id text,
    engine_version text DEFAULT ''::text NOT NULL,
    engine_commit text DEFAULT ''::text NOT NULL,
    enabled boolean DEFAULT false NOT NULL,
    health_state text DEFAULT 'unknown'::text NOT NULL,
    health_checked_at timestamp with time zone,
    health_error_code text DEFAULT ''::text NOT NULL,
    health_error_text text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT librenms_instances_base_url_check CHECK ((btrim(base_url) <> ''::text)),
    CONSTRAINT librenms_instances_display_name_check CHECK ((btrim(display_name) <> ''::text)),
    CONSTRAINT librenms_instances_health_state_check CHECK ((health_state = ANY (ARRAY['unknown'::text, 'healthy'::text, 'unavailable'::text, 'error'::text])))
);


--
-- Name: links; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.links (
    id text NOT NULL,
    link_key text,
    source_device_id text,
    source_hostname text,
    source_port text,
    source_port_normalized text,
    target_device_id text,
    target_hostname text,
    target_port text,
    target_port_normalized text,
    discovery_source text DEFAULT 'lldp'::text,
    confidence real DEFAULT 0.0,
    status text DEFAULT 'up'::text,
    is_inferred integer DEFAULT 0,
    evidence_count integer DEFAULT 1,
    metadata_json text DEFAULT '{}'::text,
    created_at text,
    updated_at text,
    last_seen text
);


--
-- Name: locator_dependency_generations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.locator_dependency_generations (
    dependency_key text NOT NULL,
    scope text DEFAULT 'global'::text NOT NULL,
    generation bigint NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT locator_dependency_generations_generation_check CHECK ((generation > 0)),
    CONSTRAINT locator_dependency_generations_scope_check CHECK ((scope = 'global'::text))
);


--
-- Name: locator_global_access_slots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.locator_global_access_slots (
    purpose text DEFAULT 'ip_locator'::text NOT NULL,
    slot_id integer NOT NULL,
    lease_owner text DEFAULT ''::text NOT NULL,
    lease_token text DEFAULT ''::text NOT NULL,
    run_id text DEFAULT ''::text NOT NULL,
    lease_until timestamp with time zone,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT locator_global_access_slots_slot_id_check CHECK ((slot_id >= 0))
);


--
-- Name: locator_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.locator_history (
    id text NOT NULL,
    run_id text,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    scope_hash text DEFAULT ''::text NOT NULL,
    network_domain_id text DEFAULT ''::text NOT NULL,
    site_id text DEFAULT ''::text NOT NULL,
    vrf_name text DEFAULT 'default'::text NOT NULL,
    target_ip text DEFAULT ''::text NOT NULL,
    outcome text DEFAULT ''::text NOT NULL,
    result_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    source text DEFAULT 'ssh_cli'::text NOT NULL,
    generated_at timestamp with time zone NOT NULL,
    fresh_until timestamp with time zone NOT NULL,
    retain_until timestamp with time zone NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT locator_history_check CHECK ((retain_until >= generated_at))
);


--
-- Name: locator_invalidation_outbox; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.locator_invalidation_outbox (
    id text NOT NULL,
    event_key text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    scope_hash text DEFAULT ''::text NOT NULL,
    entity_type text NOT NULL,
    entity_id text NOT NULL,
    event_type text NOT NULL,
    generation bigint DEFAULT 0 NOT NULL,
    payload_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    available_at timestamp with time zone NOT NULL,
    lease_owner text DEFAULT ''::text NOT NULL,
    lease_token text DEFAULT ''::text NOT NULL,
    lease_until timestamp with time zone,
    last_error text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    processed_at timestamp with time zone,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT locator_invalidation_outbox_attempts_check CHECK ((attempts >= 0)),
    CONSTRAINT locator_invalidation_outbox_generation_check CHECK ((generation >= 0)),
    CONSTRAINT locator_invalidation_outbox_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'processing'::text, 'processed'::text, 'failed'::text])))
);


--
-- Name: locator_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.locator_observations (
    id text NOT NULL,
    observation_key text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    scope_hash text DEFAULT ''::text NOT NULL,
    network_domain_id text DEFAULT ''::text NOT NULL,
    site_id text DEFAULT ''::text NOT NULL,
    vrf_name text DEFAULT 'default'::text NOT NULL,
    device_id text NOT NULL,
    observation_kind text NOT NULL,
    target_ip text DEFAULT ''::text NOT NULL,
    target_mac text DEFAULT ''::text NOT NULL,
    bridge_domain text DEFAULT ''::text NOT NULL,
    vlan_id integer,
    records_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    coverage text DEFAULT 'targeted'::text NOT NULL,
    source text DEFAULT 'ssh_cli'::text NOT NULL,
    collected_at timestamp with time zone NOT NULL,
    fresh_until timestamp with time zone NOT NULL,
    retain_until timestamp with time zone NOT NULL,
    generation bigint DEFAULT 0 NOT NULL,
    action_version text DEFAULT ''::text NOT NULL,
    parser_version text DEFAULT ''::text NOT NULL,
    schema_version text DEFAULT 'locator-v2'::text NOT NULL,
    query_task_id text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT locator_observations_check CHECK ((fresh_until >= collected_at)),
    CONSTRAINT locator_observations_check1 CHECK ((retain_until >= fresh_until)),
    CONSTRAINT locator_observations_coverage_check CHECK ((coverage = ANY (ARRAY['targeted'::text, 'full'::text, 'partial'::text, 'failed'::text]))),
    CONSTRAINT locator_observations_generation_check CHECK ((generation >= 0)),
    CONSTRAINT locator_observations_observation_kind_check CHECK ((observation_kind = ANY (ARRAY['route'::text, 'arp'::text, 'mac'::text, 'interface'::text, 'neighbor'::text, 'topology'::text, 'path'::text])))
);


--
-- Name: locator_query_tasks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.locator_query_tasks (
    id text NOT NULL,
    query_key text NOT NULL,
    deployment_id text DEFAULT ''::text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    scope_hash text DEFAULT ''::text NOT NULL,
    network_domain_id text DEFAULT ''::text NOT NULL,
    site_id text DEFAULT ''::text NOT NULL,
    vrf_name text DEFAULT 'default'::text NOT NULL,
    start_device_id text DEFAULT ''::text NOT NULL,
    operation text NOT NULL,
    device_id text,
    target_ip text DEFAULT ''::text NOT NULL,
    target_mac text DEFAULT ''::text NOT NULL,
    bridge_domain text DEFAULT ''::text NOT NULL,
    vlan_id integer,
    target_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    authorization_scope_hash text DEFAULT ''::text NOT NULL,
    action_version text DEFAULT ''::text NOT NULL,
    parser_version text DEFAULT ''::text NOT NULL,
    priority integer DEFAULT 100 NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    available_at timestamp with time zone NOT NULL,
    deadline_at timestamp with time zone NOT NULL,
    lease_owner text DEFAULT ''::text NOT NULL,
    lease_token text DEFAULT ''::text NOT NULL,
    lease_until timestamp with time zone,
    attempt integer DEFAULT 0 NOT NULL,
    max_attempts integer DEFAULT 2 NOT NULL,
    generation bigint DEFAULT 0 NOT NULL,
    payload_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    result_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    error_code text DEFAULT ''::text NOT NULL,
    error_message text DEFAULT ''::text NOT NULL,
    cancel_requested_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT locator_query_tasks_attempt_check CHECK ((attempt >= 0)),
    CONSTRAINT locator_query_tasks_generation_check CHECK ((generation >= 0)),
    CONSTRAINT locator_query_tasks_max_attempts_check CHECK ((max_attempts > 0)),
    CONSTRAINT locator_query_tasks_operation_check CHECK ((operation = ANY (ARRAY['route'::text, 'arp'::text, 'mac'::text, 'topology'::text, 'interface'::text, 'neighbor'::text]))),
    CONSTRAINT locator_query_tasks_priority_check CHECK ((priority >= 0)),
    CONSTRAINT locator_query_tasks_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'running'::text, 'succeeded'::text, 'failed'::text, 'cancelled'::text, 'expired'::text])))
);


--
-- Name: locator_run_tasks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.locator_run_tasks (
    run_id text NOT NULL,
    task_id text NOT NULL,
    relation_role text DEFAULT 'required'::text NOT NULL,
    required boolean DEFAULT true NOT NULL,
    status text DEFAULT 'subscribed'::text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT locator_run_tasks_status_check CHECK ((status = ANY (ARRAY['subscribed'::text, 'detached'::text, 'fulfilled'::text, 'failed'::text])))
);


--
-- Name: locator_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.locator_runs (
    id text NOT NULL,
    owner_id text NOT NULL,
    deployment_id text DEFAULT ''::text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    scope_hash text DEFAULT ''::text NOT NULL,
    network_domain_id text DEFAULT ''::text NOT NULL,
    site_id text DEFAULT ''::text NOT NULL,
    vrf_name text DEFAULT 'default'::text NOT NULL,
    target_ip text NOT NULL,
    start_device_id text DEFAULT ''::text NOT NULL,
    mode text DEFAULT 'normal'::text NOT NULL,
    force_refresh boolean DEFAULT false NOT NULL,
    authorization_scope_hash text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'queued'::text NOT NULL,
    deadline_at timestamp with time zone NOT NULL,
    result_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    stats_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    error_code text DEFAULT ''::text NOT NULL,
    error_message text DEFAULT ''::text NOT NULL,
    version bigint DEFAULT 1 NOT NULL,
    cancel_requested_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    updated_at timestamp with time zone NOT NULL,
    lease_owner text DEFAULT ''::text NOT NULL,
    lease_token text DEFAULT ''::text NOT NULL,
    lease_until timestamp with time zone,
    dependency_manifest_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT locator_runs_mode_check CHECK ((mode = ANY (ARRAY['normal'::text, 'force_refresh'::text]))),
    CONSTRAINT locator_runs_status_check CHECK ((status = ANY (ARRAY['queued'::text, 'running'::text, 'completed'::text, 'partial'::text, 'failed'::text, 'cancelled'::text, 'needs_context'::text]))),
    CONSTRAINT locator_runs_target_ip_check CHECK ((btrim(target_ip) <> ''::text)),
    CONSTRAINT locator_runs_version_check CHECK ((version > 0))
);


--
-- Name: login_failures; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.login_failures (
    username text NOT NULL,
    count integer DEFAULT 0,
    locked_until real DEFAULT 0
);


--
-- Name: mac_change_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mac_change_log (
    id integer NOT NULL,
    ip text NOT NULL,
    old_mac text NOT NULL,
    new_mac text NOT NULL,
    old_vendor text DEFAULT ''::text NOT NULL,
    new_vendor text DEFAULT ''::text NOT NULL,
    old_device text DEFAULT ''::text NOT NULL,
    new_device text DEFAULT ''::text NOT NULL,
    detected_at text NOT NULL
);


--
-- Name: mac_change_log_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.mac_change_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: mac_change_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.mac_change_log_id_seq OWNED BY public.mac_change_log.id;


--
-- Name: mac_table; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mac_table (
    id text NOT NULL,
    device_id text NOT NULL,
    mac_address text NOT NULL,
    interface_name text NOT NULL,
    vlan_id integer NOT NULL,
    entry_type text DEFAULT 'dynamic'::text NOT NULL,
    last_updated text NOT NULL
);


--
-- Name: monitoring_collection_assignments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitoring_collection_assignments (
    id text NOT NULL,
    asset_id text NOT NULL,
    collector_id text NOT NULL,
    module_variant_id text NOT NULL,
    credential_id text DEFAULT ''::text NOT NULL,
    auth_alias text DEFAULT ''::text NOT NULL,
    interval_seconds integer NOT NULL,
    scrape_timeout_seconds integer CONSTRAINT monitoring_collection_assignmen_scrape_timeout_seconds_not_null NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    source_type text DEFAULT 'PLAN'::text NOT NULL,
    source_plan_id text DEFAULT ''::text NOT NULL,
    assignment_hash text NOT NULL,
    last_compiled_at text,
    last_config_version integer,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: monitoring_collection_plans; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitoring_collection_plans (
    id text NOT NULL,
    name text NOT NULL,
    cli_platform text DEFAULT ''::text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    config_json text DEFAULT '{}'::text NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: monitoring_collectors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitoring_collectors (
    id text NOT NULL,
    name text NOT NULL,
    code text NOT NULL,
    site_id text DEFAULT ''::text NOT NULL,
    collector_type text DEFAULT 'LOCAL'::text NOT NULL,
    status text DEFAULT 'UNKNOWN'::text NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    management_address text DEFAULT ''::text NOT NULL,
    remote_write_endpoint text DEFAULT ''::text NOT NULL,
    last_heartbeat_at text,
    last_config_version integer,
    last_config_applied_at text,
    last_config_status text DEFAULT ''::text NOT NULL,
    max_concurrency integer DEFAULT 8 NOT NULL,
    queue_disk_limit_mb integer DEFAULT 2048 NOT NULL,
    software_version text DEFAULT ''::text NOT NULL,
    vmagent_version text DEFAULT ''::text NOT NULL,
    snmp_exporter_version text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: monitoring_config_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitoring_config_versions (
    id text NOT NULL,
    collector_id text NOT NULL,
    config_version integer NOT NULL,
    status text DEFAULT 'COMPILED'::text NOT NULL,
    artifact_path text DEFAULT ''::text NOT NULL,
    manifest_json text DEFAULT '{}'::text NOT NULL,
    checksum text DEFAULT ''::text NOT NULL,
    error_code text DEFAULT ''::text NOT NULL,
    error_message text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    applied_at text,
    rolled_back_at text
);


--
-- Name: monitoring_incident_alerts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitoring_incident_alerts (
    incident_id text NOT NULL,
    alert_id text NOT NULL,
    linked_at text NOT NULL,
    is_root integer DEFAULT 0 NOT NULL
);


--
-- Name: monitoring_incident_timeline; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitoring_incident_timeline (
    id text NOT NULL,
    incident_id text NOT NULL,
    event_type text NOT NULL,
    actor text DEFAULT ''::text NOT NULL,
    message text DEFAULT ''::text NOT NULL,
    details_json text DEFAULT '{}'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: monitoring_incidents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitoring_incidents (
    id text NOT NULL,
    incident_key text NOT NULL,
    title text NOT NULL,
    summary text DEFAULT ''::text NOT NULL,
    severity text DEFAULT 'warning'::text NOT NULL,
    status text DEFAULT 'open'::text NOT NULL,
    source text DEFAULT 'alert_events'::text NOT NULL,
    root_cause_alert_id text,
    primary_device_id text,
    site text DEFAULT ''::text,
    first_seen_at text NOT NULL,
    last_seen_at text NOT NULL,
    impact_device_count integer DEFAULT 0 NOT NULL,
    impact_alert_count integer DEFAULT 0 NOT NULL,
    acknowledged_by text,
    acknowledged_at text,
    assigned_to text,
    resolved_at text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: monitoring_metric_definitions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitoring_metric_definitions (
    id text NOT NULL,
    metric_key text NOT NULL,
    semantic text DEFAULT ''::text NOT NULL,
    unit text DEFAULT ''::text NOT NULL,
    query text DEFAULT ''::text NOT NULL,
    metric_type text DEFAULT 'gauge'::text NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: monitoring_shadow_comparisons; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitoring_shadow_comparisons (
    id text NOT NULL,
    asset_id text NOT NULL,
    metric_key text NOT NULL,
    native_value real,
    vm_value real,
    delta real,
    tolerance real DEFAULT 0.05 NOT NULL,
    status text NOT NULL,
    sampled_at text NOT NULL,
    details_json text DEFAULT '{}'::text NOT NULL
);


--
-- Name: monitoring_target_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.monitoring_target_snapshots (
    id text NOT NULL,
    collector_id text NOT NULL,
    config_version integer NOT NULL,
    snapshot_json text DEFAULT '[]'::text NOT NULL,
    checksum text NOT NULL,
    is_last_known_good integer DEFAULT 0 NOT NULL,
    created_at text NOT NULL
);


--
-- Name: neighbor_table; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.neighbor_table (
    id text NOT NULL,
    device_id text NOT NULL,
    local_interface text NOT NULL,
    neighbor_hostname text NOT NULL,
    neighbor_interface text NOT NULL,
    neighbor_ip text DEFAULT ''::text,
    protocol text NOT NULL,
    last_updated text NOT NULL
);


--
-- Name: network_device_access_slots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.network_device_access_slots (
    canonical_device_id text NOT NULL,
    purpose text DEFAULT 'ip_locator'::text NOT NULL,
    slot_id integer DEFAULT 0 NOT NULL,
    lease_owner text DEFAULT ''::text NOT NULL,
    lease_token text DEFAULT ''::text NOT NULL,
    task_id text,
    lease_until timestamp with time zone,
    connection_state text DEFAULT 'idle'::text NOT NULL,
    last_acquired_at timestamp with time zone,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT network_device_access_slots_connection_state_check CHECK ((connection_state = ANY (ARRAY['idle'::text, 'leased'::text, 'draining'::text]))),
    CONSTRAINT network_device_access_slots_slot_id_check CHECK ((slot_id >= 0))
);


--
-- Name: network_endpoints; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.network_endpoints (
    id text NOT NULL,
    ip text,
    mac text NOT NULL,
    hostname text DEFAULT ''::text NOT NULL,
    vendor text DEFAULT ''::text NOT NULL,
    os_type text DEFAULT ''::text NOT NULL,
    asset_type text DEFAULT 'host'::text NOT NULL,
    switch_id text NOT NULL,
    switch_port text NOT NULL,
    vlan text DEFAULT ''::text NOT NULL,
    vrf text DEFAULT ''::text NOT NULL,
    site text DEFAULT ''::text NOT NULL,
    source_type text DEFAULT 'arp'::text NOT NULL,
    confidence text DEFAULT '95%'::text NOT NULL,
    first_seen text NOT NULL,
    last_seen text NOT NULL,
    is_active integer DEFAULT 1 NOT NULL
);


--
-- Name: network_global_access_slots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.network_global_access_slots (
    purpose text DEFAULT 'network_ssh'::text NOT NULL,
    slot_id integer NOT NULL,
    lease_owner text DEFAULT ''::text NOT NULL,
    lease_token text DEFAULT ''::text NOT NULL,
    lease_until timestamp with time zone,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT network_global_access_slots_slot_id_check CHECK ((slot_id >= 0))
);


--
-- Name: notification_reads; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notification_reads (
    user_id text NOT NULL,
    notification_id text NOT NULL,
    read_at text
);


--
-- Name: notification_smtp_configs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notification_smtp_configs (
    id text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    name text DEFAULT 'primary'::text NOT NULL,
    enabled boolean DEFAULT false NOT NULL,
    host text DEFAULT ''::text NOT NULL,
    port integer DEFAULT 587 NOT NULL,
    security text DEFAULT 'starttls'::text NOT NULL,
    username text DEFAULT ''::text NOT NULL,
    password_ciphertext text DEFAULT ''::text NOT NULL,
    from_address text DEFAULT ''::text NOT NULL,
    from_name text DEFAULT 'Nexora'::text NOT NULL,
    reply_to text DEFAULT ''::text NOT NULL,
    connect_timeout_seconds integer DEFAULT 10 NOT NULL,
    send_timeout_seconds integer DEFAULT 20 NOT NULL,
    rate_limit_per_minute integer DEFAULT 60 NOT NULL,
    created_by text DEFAULT 'system'::text NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    updated_by text DEFAULT 'system'::text NOT NULL,
    updated_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    display_name text DEFAULT ''::text NOT NULL,
    recipient_targets_json jsonb DEFAULT '[]'::jsonb NOT NULL,
    CONSTRAINT notification_smtp_configs_security_check CHECK ((security = ANY (ARRAY['ssl'::text, 'starttls'::text, 'none'::text])))
);


--
-- Name: nsot_collection_templates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.nsot_collection_templates (
    id text NOT NULL,
    name_zh text NOT NULL,
    name_en text NOT NULL,
    description_zh text DEFAULT ''::text NOT NULL,
    description_en text DEFAULT ''::text NOT NULL,
    collector_keys text DEFAULT '[]'::text NOT NULL,
    builtin integer DEFAULT 0 NOT NULL,
    created_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: odf_frames; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.odf_frames (
    id character varying(50) NOT NULL,
    site_id character varying(50) NOT NULL,
    frame_code character varying(64) NOT NULL,
    name character varying(120) NOT NULL,
    vendor character varying(80) DEFAULT ''::character varying,
    model character varying(120) DEFAULT ''::character varying,
    floor character varying(100) DEFAULT ''::character varying,
    room character varying(100) DEFAULT ''::character varying,
    "row" character varying(50) DEFAULT ''::character varying,
    rack_id character varying(50) DEFAULT ''::character varying,
    tray_count integer DEFAULT 12 NOT NULL,
    ports_per_tray integer DEFAULT 48 NOT NULL,
    total_cores integer DEFAULT 576 NOT NULL,
    connector_type character varying(24) DEFAULT 'LC/UPC'::character varying NOT NULL,
    fiber_mode character varying(24) DEFAULT 'OS2'::character varying NOT NULL,
    status character varying(24) DEFAULT 'active'::character varying NOT NULL,
    remarks text DEFAULT ''::text,
    created_at text DEFAULT ''::text,
    updated_at text DEFAULT ''::text
);


--
-- Name: odf_ports; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.odf_ports (
    id character varying(50) NOT NULL,
    frame_id character varying(50) NOT NULL,
    tray_id character varying(50) NOT NULL,
    tray_no integer NOT NULL,
    port_no integer NOT NULL,
    port_code character varying(48) NOT NULL,
    status character varying(24) DEFAULT 'occupied'::character varying NOT NULL,
    fiber_type character varying(24) DEFAULT 'OS2'::character varying NOT NULL,
    connector_type character varying(24) DEFAULT 'LC/UPC'::character varying NOT NULL,
    a_device_id character varying(64) DEFAULT ''::character varying,
    a_device_name character varying(160) DEFAULT ''::character varying,
    a_interface_name character varying(120) DEFAULT ''::character varying,
    a_rack_name character varying(120) DEFAULT ''::character varying,
    z_endpoint_type character varying(24) DEFAULT 'device'::character varying NOT NULL,
    z_device_id character varying(64) DEFAULT ''::character varying,
    z_device_name character varying(160) DEFAULT ''::character varying,
    z_interface_name character varying(120) DEFAULT ''::character varying,
    z_odf_frame_id character varying(50) DEFAULT ''::character varying,
    z_odf_port_code character varying(48) DEFAULT ''::character varying,
    z_peer_label character varying(200) DEFAULT ''::character varying,
    cable_tag character varying(120) DEFAULT ''::character varying,
    circuit_id character varying(120) DEFAULT ''::character varying,
    attenuation_db real,
    remarks text DEFAULT ''::text,
    updated_by character varying(80) DEFAULT ''::character varying,
    updated_at text DEFAULT ''::text
);


--
-- Name: odf_trays; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.odf_trays (
    id character varying(50) NOT NULL,
    frame_id character varying(50) NOT NULL,
    tray_no integer NOT NULL,
    tray_code character varying(32) NOT NULL,
    label character varying(160) DEFAULT ''::character varying,
    port_count integer DEFAULT 48 NOT NULL,
    fiber_mode character varying(24) DEFAULT 'OS2'::character varying NOT NULL,
    connector_type character varying(24) DEFAULT 'LC/UPC'::character varying NOT NULL,
    status character varying(24) DEFAULT 'active'::character varying NOT NULL,
    remarks text DEFAULT ''::text,
    created_at text DEFAULT ''::text,
    updated_at text DEFAULT ''::text
);


--
-- Name: official_source_suggestion; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.official_source_suggestion (
    id text NOT NULL,
    tenant_id text NOT NULL,
    trace_id text NOT NULL,
    request_id text,
    query_hash text NOT NULL,
    vendor text NOT NULL,
    product_model text,
    software_release text,
    feature text,
    label text NOT NULL,
    suggested_url text NOT NULL,
    reviewed_url text,
    source_kind text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    reviewer_id text,
    reviewed_at text,
    source_registry_id text,
    ingestion_job_id text,
    document_id text,
    recheck_trace_id text,
    recheck_status text,
    error_code text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: outbound_egress_ip_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.outbound_egress_ip_events (
    id text NOT NULL,
    node_id text NOT NULL,
    observed_at text NOT NULL,
    previous_ip text DEFAULT ''::text,
    confirmed_ip text DEFAULT ''::text,
    source_a_ip text DEFAULT ''::text,
    source_b_ip text DEFAULT ''::text,
    consistent boolean DEFAULT false NOT NULL,
    error_message text DEFAULT ''::text,
    public_ip_source character varying(32) DEFAULT 'unknown'::character varying,
    public_ip_verified boolean DEFAULT false
);


--
-- Name: outbound_probe_nodes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.outbound_probe_nodes (
    id text NOT NULL,
    node_name text NOT NULL,
    node_type text DEFAULT 'platform-server'::text NOT NULL,
    source_ip text DEFAULT ''::text,
    enabled boolean DEFAULT true NOT NULL,
    last_seen_at text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: outbound_probe_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.outbound_probe_results (
    id text NOT NULL,
    run_id text NOT NULL,
    target_id text NOT NULL,
    target_name text NOT NULL,
    group_name text NOT NULL,
    probe_type text NOT NULL,
    sampled_at text NOT NULL,
    success boolean DEFAULT false NOT NULL,
    latency_ms real,
    error_type text,
    error_message text,
    resolved_ip text,
    http_status integer,
    dns_answers_json text DEFAULT '[]'::text NOT NULL,
    packet_loss_percent real,
    rtt_jitter_ms real
);


--
-- Name: outbound_probe_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.outbound_probe_runs (
    id text NOT NULL,
    node_id text NOT NULL,
    started_at text NOT NULL,
    finished_at text NOT NULL,
    status text NOT NULL,
    raw_status text NOT NULL,
    status_reason text DEFAULT ''::text NOT NULL,
    success_count integer DEFAULT 0 NOT NULL,
    total_targets integer DEFAULT 0 NOT NULL,
    availability_percent real DEFAULT 0 NOT NULL,
    average_latency_ms real,
    public_ip text DEFAULT ''::text,
    public_ip_changed boolean DEFAULT false NOT NULL,
    consecutive_failure_count integer DEFAULT 0 NOT NULL,
    consecutive_recovery_count integer DEFAULT 0 NOT NULL,
    group_status_json text DEFAULT '{}'::text NOT NULL,
    created_at text NOT NULL,
    public_ip_source character varying(32) DEFAULT 'unknown'::character varying,
    public_ip_verified boolean DEFAULT false
);


--
-- Name: outbound_probe_samples; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.outbound_probe_samples (
    id text NOT NULL,
    "timestamp" text NOT NULL,
    success_count integer NOT NULL,
    total_targets integer NOT NULL,
    success_rate real NOT NULL,
    egress_ip text DEFAULT ''::text,
    avg_latency_ms real NOT NULL,
    node_id text DEFAULT ''::text,
    status text DEFAULT 'unknown'::text,
    status_reason text DEFAULT ''::text,
    public_ip_changed boolean DEFAULT false NOT NULL,
    consecutive_failure_count integer DEFAULT 0 NOT NULL,
    consecutive_recovery_count integer DEFAULT 0 NOT NULL
);


--
-- Name: outbound_probe_targets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.outbound_probe_targets (
    id text NOT NULL,
    target_name text NOT NULL,
    host text NOT NULL,
    port integer NOT NULL,
    probe_type text DEFAULT 'tcp'::text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at text NOT NULL,
    group_name text DEFAULT 'business'::text NOT NULL,
    url text DEFAULT ''::text,
    expected_status_code integer DEFAULT 200,
    expected_keyword text DEFAULT ''::text,
    timeout_ms integer DEFAULT 2000 NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    updated_at text DEFAULT ''::text,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL
);


--
-- Name: pam_access_requests; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_access_requests (
    id text NOT NULL,
    asset_id text,
    device_id text DEFAULT ''::text,
    requester_user_id text DEFAULT ''::text,
    requester_username text DEFAULT ''::text,
    access_level text DEFAULT 'normal'::text NOT NULL,
    session_kind text DEFAULT 'ssh_terminal'::text,
    web_profile_id text DEFAULT ''::text,
    reason text DEFAULT ''::text,
    status text DEFAULT 'pending'::text NOT NULL,
    reviewer_username text DEFAULT ''::text,
    review_comment text DEFAULT ''::text,
    expires_at text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    session_id text DEFAULT ''::text
);


--
-- Name: pam_approval_requests; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_approval_requests (
    id text NOT NULL,
    tenant_id text NOT NULL,
    session_id text,
    command_event_id text,
    requester_id text NOT NULL,
    approver_id text,
    state text DEFAULT 'pending'::text NOT NULL,
    reason text DEFAULT ''::text NOT NULL,
    mfa_verified integer DEFAULT 0 NOT NULL,
    expires_at text,
    decided_at text,
    decision_note text,
    created_at text NOT NULL
);


--
-- Name: pam_batch_operations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_batch_operations (
    id text NOT NULL,
    tenant_id text NOT NULL,
    created_by text NOT NULL,
    state text DEFAULT 'pending_approval'::text NOT NULL,
    target_ids_json text DEFAULT '[]'::text NOT NULL,
    max_targets integer DEFAULT 0 NOT NULL,
    concurrency integer DEFAULT 1 NOT NULL,
    canary_count integer DEFAULT 0 NOT NULL,
    failure_threshold real DEFAULT 0.1 NOT NULL,
    command_risk_level text DEFAULT 'L3'::text NOT NULL,
    blast_radius_json text DEFAULT '{}'::text NOT NULL,
    change_transaction_id text,
    scheduled_at text,
    completed_count integer DEFAULT 0 NOT NULL,
    failed_count integer DEFAULT 0 NOT NULL,
    stopped_reason text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: pam_behavior_flags; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_behavior_flags (
    id text NOT NULL,
    tenant_id text NOT NULL,
    user_id text,
    session_id text,
    risk_level text DEFAULT 'L1'::text NOT NULL,
    risk_score integer DEFAULT 0 NOT NULL,
    signals_json text DEFAULT '{}'::text NOT NULL,
    state text DEFAULT 'open'::text NOT NULL,
    created_at text NOT NULL,
    reviewed_by text,
    reviewed_at text
);


--
-- Name: pam_break_glass_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_break_glass_events (
    id text NOT NULL,
    tenant_id text NOT NULL,
    grant_id text NOT NULL,
    subject_user_id text NOT NULL,
    reason text NOT NULL,
    mfa_verified integer DEFAULT 0 NOT NULL,
    post_review_state text DEFAULT 'pending'::text NOT NULL,
    reviewed_by text,
    reviewed_at text,
    created_at text NOT NULL
);


--
-- Name: pam_change_transactions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_change_transactions (
    id text NOT NULL,
    tenant_id text NOT NULL,
    session_id text,
    device_id text,
    ticket_id text,
    state text DEFAULT 'draft'::text NOT NULL,
    risk_level text DEFAULT 'L3'::text NOT NULL,
    before_snapshot_id text,
    after_snapshot_id text,
    diff_json text DEFAULT '{}'::text NOT NULL,
    rollback_plan_json text DEFAULT '{}'::text NOT NULL,
    created_by text NOT NULL,
    approved_by text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    target_type text,
    target_name text,
    config_diff_id text,
    verification_state text DEFAULT 'pending'::text,
    rollback_state text DEFAULT 'not_requested'::text,
    commit_model text DEFAULT 'direct'::text
);


--
-- Name: pam_command_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_command_events (
    id text NOT NULL,
    operation_event_id text,
    session_id text NOT NULL,
    command_index integer NOT NULL,
    command_safe text NOT NULL,
    canonical_action text NOT NULL,
    vendor_platform text,
    cli_mode text,
    risk_level text DEFAULT 'L0'::text NOT NULL,
    risk_dimensions_json text DEFAULT '{}'::text NOT NULL,
    policy_decision text NOT NULL,
    confirmation_required integer DEFAULT 0 NOT NULL,
    accepted_state text DEFAULT 'unknown'::text NOT NULL,
    execution_status text DEFAULT 'pending'::text NOT NULL,
    approval_id text,
    started_at text,
    finished_at text,
    created_at text NOT NULL
);


--
-- Name: pam_command_outputs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_command_outputs (
    id text NOT NULL,
    command_event_id text NOT NULL,
    output_safe text DEFAULT ''::text NOT NULL,
    output_hash text NOT NULL,
    device_state text DEFAULT 'unknown'::text NOT NULL,
    dlp_categories_json text DEFAULT '[]'::text NOT NULL,
    recording_offset_start integer,
    recording_offset_end integer,
    created_at text NOT NULL
);


--
-- Name: pam_deferred_actions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_deferred_actions (
    id text NOT NULL,
    tenant_id text NOT NULL,
    session_id text,
    command_event_id text,
    action_code text NOT NULL,
    execute_at text NOT NULL,
    state text DEFAULT 'scheduled'::text NOT NULL,
    risk_level text DEFAULT 'L3'::text NOT NULL,
    reason text DEFAULT ''::text NOT NULL,
    created_by text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: pam_external_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_external_events (
    id text NOT NULL,
    tenant_id text NOT NULL,
    session_id text,
    event_type text NOT NULL,
    destination_type text NOT NULL,
    payload_json text DEFAULT '{}'::text NOT NULL,
    state text DEFAULT 'queued'::text NOT NULL,
    error_code text,
    created_at text NOT NULL,
    delivered_at text
);


--
-- Name: pam_file_transfer_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_file_transfer_events (
    id text NOT NULL,
    tenant_id text NOT NULL,
    session_id text,
    direction text NOT NULL,
    file_name_safe text NOT NULL,
    content_hash text NOT NULL,
    size_bytes integer DEFAULT 0 NOT NULL,
    policy_decision text DEFAULT 'BLOCK'::text NOT NULL,
    actor_id text,
    created_at text NOT NULL
);


--
-- Name: pam_jit_grants; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_jit_grants (
    id text NOT NULL,
    tenant_id text NOT NULL,
    subject_user_id text NOT NULL,
    scope_json text DEFAULT '{}'::text NOT NULL,
    allowed_actions_json text DEFAULT '[]'::text NOT NULL,
    denied_actions_json text DEFAULT '[]'::text NOT NULL,
    starts_at text NOT NULL,
    ends_at text NOT NULL,
    reason text DEFAULT ''::text NOT NULL,
    created_by text NOT NULL,
    state text DEFAULT 'active'::text NOT NULL,
    break_glass integer DEFAULT 0 NOT NULL,
    mfa_verified integer DEFAULT 0 NOT NULL,
    created_at text NOT NULL,
    revoked_at text
);


--
-- Name: pam_operation_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_operation_events (
    id text NOT NULL,
    tenant_id text NOT NULL,
    session_id text,
    source_type text NOT NULL,
    actor_id text,
    device_id text,
    action_code text NOT NULL,
    risk_level text DEFAULT 'L0'::text NOT NULL,
    policy_decision text NOT NULL,
    accepted_state text DEFAULT 'unknown'::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    previous_hash text,
    event_hash text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: pam_policy_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_policy_events (
    id text NOT NULL,
    session_id text,
    command_event_id text,
    event_type text NOT NULL,
    decision text NOT NULL,
    reason_code text NOT NULL,
    actor_id text,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: pam_privilege_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_privilege_events (
    id text NOT NULL,
    session_id text NOT NULL,
    from_mode text,
    to_mode text,
    actor_id text,
    evidence_safe text,
    created_at text NOT NULL
);


--
-- Name: pam_recordings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_recordings (
    id text NOT NULL,
    session_id text NOT NULL,
    storage_uri text,
    sha256 text,
    size_bytes integer DEFAULT 0 NOT NULL,
    retention_until text,
    status text DEFAULT 'active'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: pam_rollback_checkpoints; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_rollback_checkpoints (
    id text NOT NULL,
    tenant_id text NOT NULL,
    change_transaction_id text NOT NULL,
    device_id text,
    checkpoint_type text DEFAULT 'pre_change'::text NOT NULL,
    snapshot_id text,
    health_state text DEFAULT 'unknown'::text NOT NULL,
    verification_state text DEFAULT 'pending'::text NOT NULL,
    rollback_state text DEFAULT 'not_requested'::text NOT NULL,
    details_json text DEFAULT '{}'::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: pam_session_interventions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_session_interventions (
    id text NOT NULL,
    tenant_id text NOT NULL,
    session_id text NOT NULL,
    action text NOT NULL,
    actor_id text NOT NULL,
    reason text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: pam_session_summaries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_session_summaries (
    id text NOT NULL,
    tenant_id text NOT NULL,
    session_id text NOT NULL,
    summary_json text DEFAULT '{}'::text NOT NULL,
    generated_by text DEFAULT 'deterministic'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: pam_session_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_session_tokens (
    token text NOT NULL,
    request_id text NOT NULL,
    asset_id text NOT NULL,
    access_level text DEFAULT 'normal'::text NOT NULL,
    username text DEFAULT ''::text,
    expires_at text NOT NULL,
    consumed integer DEFAULT 0 NOT NULL,
    created_at text NOT NULL
);


--
-- Name: pam_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_sessions (
    id text NOT NULL,
    request_id text DEFAULT ''::text,
    asset_id text DEFAULT ''::text,
    device_id text DEFAULT ''::text,
    requester_username text NOT NULL,
    access_level text DEFAULT 'normal'::text NOT NULL,
    session_kind text DEFAULT 'ssh_terminal'::text,
    login_username text DEFAULT ''::text,
    connect_method text DEFAULT 'web'::text,
    target_ip text DEFAULT ''::text,
    target_port integer DEFAULT 22,
    target_scheme text DEFAULT ''::text,
    target_path text DEFAULT '/'::text,
    web_profile_id text DEFAULT ''::text,
    agent_id text DEFAULT ''::text,
    agent_token_hash text DEFAULT ''::text,
    last_heartbeat_at text,
    recording_status text DEFAULT 'not_started'::text,
    status text DEFAULT 'connecting'::text NOT NULL,
    connected_at text,
    closed_at text,
    close_reason text DEFAULT ''::text,
    duration_seconds integer DEFAULT 0,
    command_count integer DEFAULT 0,
    recording_path text DEFAULT ''::text,
    risk_level text DEFAULT 'low'::text,
    risk_summary text DEFAULT ''::text,
    target_hostname text DEFAULT ''::text,
    archived integer DEFAULT 0,
    session_token text,
    token_expires_at text NOT NULL,
    token_consumed integer DEFAULT 0,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text,
    source_type text DEFAULT 'interactive'::text,
    platform_user_id text,
    device_account_id text,
    recording_id text,
    last_event_hash text,
    recording_spool_path text DEFAULT ''::text NOT NULL,
    storage_backend text DEFAULT 'local'::text NOT NULL,
    storage_bucket text DEFAULT ''::text NOT NULL,
    object_key text DEFAULT ''::text NOT NULL,
    object_version_id text DEFAULT ''::text NOT NULL,
    object_size integer DEFAULT 0 NOT NULL,
    object_sha256 text DEFAULT ''::text NOT NULL,
    content_type text DEFAULT ''::text NOT NULL,
    storage_status text DEFAULT 'LEGACY'::text NOT NULL,
    storage_error text DEFAULT ''::text NOT NULL,
    storage_updated_at text DEFAULT ''::text NOT NULL,
    storage_config_id text,
    remote_desktop_protocol text DEFAULT ''::text NOT NULL,
    remote_desktop_profile_id text DEFAULT ''::text NOT NULL,
    remote_desktop_ticket_hash text DEFAULT ''::text NOT NULL,
    remote_desktop_requester_id text DEFAULT ''::text NOT NULL,
    remote_desktop_lease_owner text DEFAULT ''::text NOT NULL,
    remote_desktop_lease_until timestamp with time zone,
    remote_desktop_guac_id text DEFAULT ''::text NOT NULL,
    remote_desktop_recording_closed boolean DEFAULT false NOT NULL
);


--
-- Name: pam_tacacs_reconciliations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pam_tacacs_reconciliations (
    id text NOT NULL,
    tenant_id text NOT NULL,
    session_id text,
    command_event_id text,
    nexora_action text NOT NULL,
    external_action text NOT NULL,
    matched integer DEFAULT 0 NOT NULL,
    details_json text DEFAULT '{}'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: parser_template_audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.parser_template_audit_logs (
    id text NOT NULL,
    template_id text NOT NULL,
    version_id text,
    event_type text NOT NULL,
    actor_id text,
    actor_username text,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: parser_template_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.parser_template_versions (
    id text NOT NULL,
    template_id text NOT NULL,
    version_number integer NOT NULL,
    status text DEFAULT 'DRAFT'::text NOT NULL,
    content text NOT NULL,
    checksum text NOT NULL,
    field_contract_json text DEFAULT '{}'::text NOT NULL,
    test_summary_json text DEFAULT '{}'::text NOT NULL,
    created_by text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    submitted_by text DEFAULT ''::text,
    approved_by text DEFAULT ''::text,
    published_by text DEFAULT ''::text,
    lock_version integer DEFAULT 1 NOT NULL
);


--
-- Name: parser_templates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.parser_templates (
    id text NOT NULL,
    tenant_id text,
    platform_profile_id text,
    platform_code text NOT NULL,
    template_code text NOT NULL,
    source_filename text DEFAULT ''::text NOT NULL,
    name text DEFAULT ''::text NOT NULL,
    source text DEFAULT 'CUSTOM'::text NOT NULL,
    status text DEFAULT 'ACTIVE'::text NOT NULL,
    created_by text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    lock_version integer DEFAULT 1 NOT NULL,
    command text DEFAULT ''::text NOT NULL,
    CONSTRAINT parser_templates_template_code_check CHECK ((template_code ~ '^[A-Z][A-Z0-9_]{0,63}$'::text))
);


--
-- Name: parser_test_samples; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.parser_test_samples (
    id text NOT NULL,
    template_version_id text NOT NULL,
    sample_name text NOT NULL,
    sample_output text NOT NULL,
    expected_records_json text DEFAULT '[]'::text NOT NULL,
    checksum text NOT NULL,
    created_by text DEFAULT ''::text,
    created_at text NOT NULL,
    sample_output_encrypted text,
    raw_output_expires_at text
);


--
-- Name: password_reset_codes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.password_reset_codes (
    id integer NOT NULL,
    username text NOT NULL,
    code text NOT NULL,
    created_at real NOT NULL,
    expires_at real NOT NULL,
    used integer DEFAULT 0
);


--
-- Name: password_reset_codes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.password_reset_codes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: password_reset_codes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.password_reset_codes_id_seq OWNED BY public.password_reset_codes.id;


--
-- Name: password_rotation_notification_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.password_rotation_notification_log (
    dedup_key text NOT NULL,
    device_id text NOT NULL,
    role text NOT NULL,
    event_type text NOT NULL,
    message text DEFAULT ''::text NOT NULL,
    notified_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT password_rotation_notification_log_event_type_check CHECK ((event_type = ANY (ARRAY['expiring'::text, 'expired'::text, 'failed'::text])))
);


--
-- Name: password_rotation_policy; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.password_rotation_policy (
    id text NOT NULL,
    auto_rotate_enabled boolean DEFAULT false NOT NULL,
    interval_days integer DEFAULT 90 NOT NULL,
    notify_days integer DEFAULT 14 NOT NULL,
    schedule_hour integer DEFAULT 2 NOT NULL,
    schedule_minute integer DEFAULT 0 NOT NULL,
    included_roles_json text DEFAULT '["admin"]'::text NOT NULL,
    updated_by text DEFAULT ''::text NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT password_rotation_policy_interval_days_check CHECK (((interval_days >= 1) AND (interval_days <= 3650))),
    CONSTRAINT password_rotation_policy_notify_days_check CHECK (((notify_days >= 1) AND (notify_days <= 365))),
    CONSTRAINT password_rotation_policy_schedule_hour_check CHECK (((schedule_hour >= 0) AND (schedule_hour <= 23))),
    CONSTRAINT password_rotation_policy_schedule_minute_check CHECK (((schedule_minute >= 0) AND (schedule_minute <= 59)))
);


--
-- Name: path_measurements; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.path_measurements (
    id integer NOT NULL,
    trace_id text NOT NULL,
    src_ip text NOT NULL,
    dst_ip text NOT NULL,
    hop_index integer NOT NULL,
    device_id integer,
    device_name text,
    interface_name text,
    vrf_name text DEFAULT 'default'::text,
    vlan_id integer,
    hop_ip text,
    icmp_rtt real,
    tcp_rtt real,
    loss real DEFAULT 0.0,
    cpu_usage real,
    memory_usage real,
    status text DEFAULT 'active'::text,
    "timestamp" text NOT NULL
);


--
-- Name: path_measurements_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.path_measurements_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: path_measurements_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.path_measurements_id_seq OWNED BY public.path_measurements.id;


--
-- Name: performance_metrics; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.performance_metrics (
    id text NOT NULL,
    device_id text,
    metric_name text NOT NULL,
    metric_value real NOT NULL,
    "timestamp" text NOT NULL
);


--
-- Name: physical_assets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.physical_assets (
    id text NOT NULL,
    asset_type text DEFAULT 'server'::text NOT NULL,
    asset_tag text DEFAULT ''::text,
    serial_number text DEFAULT ''::text,
    vendor text DEFAULT ''::text,
    model text DEFAULT ''::text,
    hostname text DEFAULT ''::text,
    site_id text DEFAULT ''::text,
    rack text DEFAULT ''::text,
    rack_unit text DEFAULT ''::text,
    rack_id text,
    rack_position text,
    rack_mount_kind text,
    rack_location_status text DEFAULT 'unplaced'::text NOT NULL,
    management_ip text DEFAULT ''::text,
    business_ip text DEFAULT ''::text,
    device_role text DEFAULT ''::text,
    vlan text DEFAULT ''::text,
    uplink_switch text DEFAULT ''::text,
    uplink_port text DEFAULT ''::text,
    status text DEFAULT 'active'::text,
    purchase_date text DEFAULT ''::text,
    warranty_expiry text DEFAULT ''::text,
    department text DEFAULT ''::text,
    notes text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    lifecycle_status text DEFAULT 'staging'::text,
    platform text DEFAULT ''::text,
    connection_method text DEFAULT 'ssh'::text,
    username text DEFAULT ''::text,
    password text DEFAULT ''::text,
    normal_username text DEFAULT ''::text,
    normal_password text DEFAULT ''::text,
    admin_username text DEFAULT ''::text,
    admin_password text DEFAULT ''::text,
    enable_password text DEFAULT ''::text,
    auth_model text DEFAULT 'single'::text,
    normal_password_last_rotated text DEFAULT ''::text,
    normal_password_expires_at text DEFAULT ''::text,
    admin_password_last_rotated text DEFAULT ''::text,
    admin_password_expires_at text DEFAULT ''::text,
    enable_password_last_rotated text DEFAULT ''::text,
    enable_password_expires_at text DEFAULT ''::text,
    credential_id text DEFAULT ''::text,
    admin_credential_id text DEFAULT ''::text,
    snmp_credential_id text DEFAULT ''::text,
    credential_source text DEFAULT 'local'::text,
    vault_path text DEFAULT ''::text,
    requires_strict_audit integer DEFAULT 1,
    snmp_community text DEFAULT 'public'::text,
    snmp_port integer DEFAULT 161,
    management_port integer DEFAULT 22,
    is_managed integer DEFAULT 0,
    takeover_error text DEFAULT ''::text,
    credential_governance_mode text DEFAULT 'managed'::text,
    takeover_exempt_reason text DEFAULT ''::text,
    takeover_exempt_at text DEFAULT ''::text,
    asset_origin text DEFAULT 'new'::text,
    source_type text DEFAULT 'manual'::text,
    source_ref text DEFAULT ''::text,
    confidence real DEFAULT 1.0,
    last_confirmed_at text,
    last_observed_at text,
    confirmed_by text DEFAULT ''::text,
    u_height integer DEFAULT 1 NOT NULL,
    planned_start_u integer,
    device_category text DEFAULT ''::text,
    function text DEFAULT ''::text,
    zone text DEFAULT 'Unknown'::text,
    power_watts integer DEFAULT 0,
    winrm_enabled boolean DEFAULT false NOT NULL,
    winrm_port integer DEFAULT 5986 NOT NULL,
    winrm_auth_mode text DEFAULT 'ntlm'::text NOT NULL,
    winrm_tls_mode text DEFAULT 'pin_fingerprint'::text NOT NULL,
    winrm_cert_fingerprint text DEFAULT ''::text NOT NULL,
    ssh_algorithm_profile text DEFAULT 'auto'::text NOT NULL,
    ssh_host_key_fingerprint text DEFAULT ''::text,
    serial_number_source text DEFAULT ''::text NOT NULL,
    chassis_observed_at timestamp with time zone,
    CONSTRAINT ck_physical_assets_ssh_algorithm_profile CHECK ((ssh_algorithm_profile = ANY (ARRAY['auto'::text, 'modern'::text, 'legacy_compat'::text, 'legacy_break_glass'::text]))),
    CONSTRAINT ck_physical_assets_winrm_auth_mode CHECK ((winrm_auth_mode = ANY (ARRAY['ntlm'::text, 'basic'::text]))),
    CONSTRAINT ck_physical_assets_winrm_port CHECK (((winrm_port >= 1) AND (winrm_port <= 65535))),
    CONSTRAINT ck_physical_assets_winrm_tls_mode CHECK ((winrm_tls_mode = ANY (ARRAY['verify_ca'::text, 'pin_fingerprint'::text, 'insecure_lab'::text])))
);


--
-- Name: platform_action_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.platform_action_runs (
    id text NOT NULL,
    tenant_id text,
    device_id text NOT NULL,
    platform_profile_id text,
    platform_release_id text,
    action_code text NOT NULL,
    parser_template_version_id text,
    status text DEFAULT 'FAILED'::text NOT NULL,
    failure_stage text,
    error_code text,
    record_count integer DEFAULT 0 NOT NULL,
    duration_ms integer DEFAULT 0 NOT NULL,
    output_bytes integer DEFAULT 0 NOT NULL,
    raw_output text DEFAULT '{}'::text NOT NULL,
    raw_output_encrypted text,
    raw_output_expires_at text,
    created_at text NOT NULL,
    CONSTRAINT platform_action_runs_duration_ms_check CHECK ((duration_ms >= 0)),
    CONSTRAINT platform_action_runs_output_bytes_check CHECK ((output_bytes >= 0)),
    CONSTRAINT platform_action_runs_record_count_check CHECK ((record_count >= 0)),
    CONSTRAINT platform_action_runs_status_check CHECK ((status = ANY (ARRAY['SUCCESS'::text, 'FAILED'::text])))
);


--
-- Name: platform_identification_conflicts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.platform_identification_conflicts (
    id text NOT NULL,
    tenant_id text,
    device_id text NOT NULL,
    status text DEFAULT 'OPEN'::text NOT NULL,
    conflict_fingerprint text NOT NULL,
    platform_candidates_json jsonb DEFAULT '[]'::jsonb CONSTRAINT platform_identification_confl_platform_candidates_json_not_null NOT NULL,
    observation_commands_json jsonb DEFAULT '[]'::jsonb CONSTRAINT platform_identification_conf_observation_commands_json_not_null NOT NULL,
    resolved_profile_id text,
    resolved_by text,
    resolution_reason text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    resolved_at text,
    CONSTRAINT platform_identification_conflicts_status_check CHECK ((status = ANY (ARRAY['OPEN'::text, 'RESOLVED'::text, 'IGNORED'::text])))
);


--
-- Name: platform_identification_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.platform_identification_rules (
    id text NOT NULL,
    platform_profile_id text NOT NULL,
    command text NOT NULL,
    match_type text NOT NULL,
    pattern text NOT NULL,
    logic_group text DEFAULT 'ALL'::text NOT NULL,
    rule_order integer DEFAULT 100 NOT NULL,
    confidence real DEFAULT 0 NOT NULL,
    negate integer DEFAULT 0 NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    created_at text NOT NULL
);


--
-- Name: platform_profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.platform_profiles (
    id text NOT NULL,
    tenant_id text,
    platform_code text NOT NULL,
    name_zh text DEFAULT ''::text NOT NULL,
    name_en text DEFAULT ''::text NOT NULL,
    vendor text DEFAULT ''::text NOT NULL,
    connection_driver text NOT NULL,
    parser_platform text NOT NULL,
    source text DEFAULT 'CUSTOM'::text NOT NULL,
    status text DEFAULT 'ACTIVE'::text NOT NULL,
    description text DEFAULT ''::text,
    current_release_id text,
    created_by text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    lock_version integer DEFAULT 1 NOT NULL,
    adaptation_status text DEFAULT 'UNVERIFIED'::text NOT NULL,
    sample_status text DEFAULT 'MISSING'::text NOT NULL,
    CONSTRAINT platform_profiles_platform_code_check CHECK ((platform_code ~ '^[a-z][a-z0-9_]{2,63}$'::text)),
    CONSTRAINT platform_profiles_source_check CHECK ((source = ANY (ARRAY['SYSTEM'::text, 'CUSTOM'::text, 'FORKED'::text])))
);


--
-- Name: platform_release_actions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.platform_release_actions (
    id text NOT NULL,
    release_id text NOT NULL,
    action_code text NOT NULL,
    command text NOT NULL,
    parser_template_version_id text,
    field_contract_json text DEFAULT '{}'::text NOT NULL,
    command_checksum text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: platform_release_audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.platform_release_audit_logs (
    id text NOT NULL,
    release_id text NOT NULL,
    event_type text NOT NULL,
    actor_id text,
    actor_username text,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: platform_releases; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.platform_releases (
    id text NOT NULL,
    profile_id text NOT NULL,
    release_number integer NOT NULL,
    status text DEFAULT 'DRAFT'::text NOT NULL,
    connection_driver text NOT NULL,
    parser_platform text NOT NULL,
    safety_policy_json text DEFAULT '{}'::text NOT NULL,
    checksum text DEFAULT ''::text NOT NULL,
    validation_status text DEFAULT 'PENDING'::text NOT NULL,
    validation_result_json text DEFAULT '{}'::text NOT NULL,
    created_by text DEFAULT ''::text,
    submitted_by text DEFAULT ''::text,
    approved_by text DEFAULT ''::text,
    published_by text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    lock_version integer DEFAULT 1 NOT NULL
);


--
-- Name: playbook_execution_approvals; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.playbook_execution_approvals (
    id text NOT NULL,
    execution_id text NOT NULL,
    tenant_id text,
    step_path text NOT NULL,
    title text DEFAULT ''::text NOT NULL,
    message text DEFAULT ''::text NOT NULL,
    required_role text DEFAULT 'Administrator'::text NOT NULL,
    status text DEFAULT 'PENDING'::text NOT NULL,
    requested_by text DEFAULT ''::text NOT NULL,
    requested_by_username text DEFAULT ''::text NOT NULL,
    requested_by_role text DEFAULT ''::text NOT NULL,
    decided_by text,
    decided_by_username text,
    decision_reason text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    decided_at text,
    updated_at text NOT NULL,
    CONSTRAINT playbook_execution_approvals_required_role_check CHECK ((required_role = 'Administrator'::text)),
    CONSTRAINT playbook_execution_approvals_status_check CHECK ((status = ANY (ARRAY['PENDING'::text, 'APPROVED'::text, 'REJECTED'::text])))
);


--
-- Name: playbook_executions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.playbook_executions (
    id text NOT NULL,
    scenario_id text,
    scenario_name text,
    platform text DEFAULT 'cisco_ios'::text,
    device_ids text DEFAULT '[]'::text,
    variables text DEFAULT '{}'::text,
    status text DEFAULT 'pending'::text,
    dry_run integer DEFAULT 0,
    author text DEFAULT 'admin'::text,
    concurrency integer DEFAULT 1,
    phases_json text DEFAULT '{}'::text,
    results_json text DEFAULT '{}'::text,
    total_devices integer DEFAULT 0,
    success_count integer DEFAULT 0,
    failed_count integer DEFAULT 0,
    partial_count integer DEFAULT 0,
    created_at text,
    updated_at text,
    playbook_version_id text,
    tenant_id text,
    results_encrypted text,
    raw_output_expires_at text,
    commit_confirmed_ttl integer DEFAULT 0 NOT NULL
);


--
-- Name: playbook_release_audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.playbook_release_audit_logs (
    id text NOT NULL,
    playbook_id text NOT NULL,
    playbook_version_id text,
    event_type text NOT NULL,
    actor_id text,
    actor_username text,
    platform_release_ids_json text DEFAULT '[]'::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: playbook_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.playbook_versions (
    id text NOT NULL,
    playbook_id text NOT NULL,
    tenant_id text,
    version_number integer NOT NULL,
    status text DEFAULT 'DRAFT'::text NOT NULL,
    name text DEFAULT ''::text NOT NULL,
    definition_json text DEFAULT '{}'::text NOT NULL,
    checksum text NOT NULL,
    validation_status text DEFAULT 'PENDING'::text NOT NULL,
    validation_result_json text DEFAULT '{}'::text NOT NULL,
    created_by text DEFAULT ''::text,
    submitted_by text,
    approved_by text,
    published_by text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    published_at text,
    lock_version integer DEFAULT 1 NOT NULL,
    CONSTRAINT playbook_versions_status_check CHECK ((status = ANY (ARRAY['DRAFT'::text, 'IN_REVIEW'::text, 'APPROVED'::text, 'PUBLISHED'::text, 'DEPRECATED'::text, 'SNAPSHOT'::text])))
);


--
-- Name: prefix_classification_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.prefix_classification_history (
    id text NOT NULL,
    prefix_id text NOT NULL,
    collection_run_id text DEFAULT ''::text,
    previous_type text DEFAULT ''::text,
    next_type text DEFAULT ''::text,
    confidence real DEFAULT 0,
    source text DEFAULT ''::text,
    evidence_json text DEFAULT '{}'::text,
    created_at text NOT NULL
);


--
-- Name: prefix_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.prefix_observations (
    id text NOT NULL,
    prefix_id text NOT NULL,
    collection_run_id text NOT NULL,
    source_device_id text DEFAULT ''::text,
    source_type text NOT NULL,
    observed_value text NOT NULL,
    evidence_json text DEFAULT '{}'::text,
    confidence real DEFAULT 0,
    first_seen_at text NOT NULL,
    last_seen_at text NOT NULL,
    miss_count integer DEFAULT 0,
    is_active integer DEFAULT 1
);


--
-- Name: prefixes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.prefixes (
    id text NOT NULL,
    prefix text NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    vrf_id text,
    vlan_id text,
    site_id text,
    tenant_id text,
    status text DEFAULT 'active'::text,
    name text DEFAULT ''::text,
    gateway text DEFAULT ''::text,
    description text DEFAULT ''::text,
    created_at text DEFAULT ''::text,
    updated_at text DEFAULT ''::text,
    parent_prefix_id text,
    network_type text DEFAULT 'server'::text,
    gateway_device_id text,
    gateway_interface_id text,
    traceable integer DEFAULT 1,
    prefix_cidr cidr NOT NULL,
    ip_version integer DEFAULT 0,
    prefix_len integer DEFAULT 0,
    classification_status text DEFAULT 'auto'::text,
    classification_source text DEFAULT 'auto'::text,
    classification_confidence real DEFAULT 0,
    classification_rule_version text DEFAULT 'prefix-classification-v1'::text,
    manual_override integer DEFAULT 0,
    manual_network_type text DEFAULT ''::text,
    mixed_network integer DEFAULT 0,
    address_roles_json text DEFAULT '[]'::text,
    discovered_devices_json text DEFAULT '[]'::text,
    observed_interfaces_json text DEFAULT '[]'::text,
    observed_vlans_json text DEFAULT '[]'::text,
    observed_vrfs_json text DEFAULT '[]'::text,
    evidence_json text DEFAULT '[]'::text,
    candidate_scores_json text DEFAULT '{}'::text,
    conflict_status text DEFAULT ''::text,
    conflict_json text DEFAULT '{}'::text,
    first_seen_at text,
    last_seen_at text,
    miss_count integer DEFAULT 0,
    is_active integer DEFAULT 1,
    source_type text DEFAULT 'manual'::text,
    source_ref text DEFAULT ''::text,
    confidence real DEFAULT 1.0,
    last_confirmed_at text,
    last_observed_at text,
    confirmed_by text DEFAULT ''::text,
    address_space_id text
);


--
-- Name: protocol_peer_state; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.protocol_peer_state (
    metric_type text NOT NULL,
    device_id text NOT NULL,
    peer text NOT NULL,
    object_name text,
    updated_at text NOT NULL
);


--
-- Name: rack_data_quality_issues; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rack_data_quality_issues (
    id text NOT NULL,
    entity_type text NOT NULL,
    entity_id text NOT NULL,
    issue_code text NOT NULL,
    severity text DEFAULT 'warning'::text NOT NULL,
    details_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    status text DEFAULT 'open'::text NOT NULL,
    detected_at text NOT NULL,
    resolved_at text,
    resolved_by text,
    resolution_note text DEFAULT ''::text NOT NULL
);


--
-- Name: rack_devices; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rack_devices (
    id text NOT NULL,
    name text NOT NULL,
    rack_id text NOT NULL,
    device_type_id text NOT NULL,
    start_u integer,
    "position" text DEFAULT 'front'::text NOT NULL,
    mount_kind text DEFAULT 'u_mount'::text NOT NULL,
    height_u integer,
    placement_status text DEFAULT 'unknown'::text NOT NULL,
    placement_source text DEFAULT 'legacy_rack_device'::text NOT NULL,
    dimension_status text DEFAULT 'unknown'::text NOT NULL,
    location_note text DEFAULT ''::text NOT NULL,
    model_key text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    serial_number text DEFAULT ''::text,
    asset_id text DEFAULT ''::text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: rack_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rack_types (
    id text NOT NULL,
    name text NOT NULL,
    vendor text DEFAULT ''::text,
    model text DEFAULT ''::text,
    total_u integer DEFAULT 42 NOT NULL,
    width_mm integer DEFAULT 600,
    depth_mm integer DEFAULT 1000,
    max_weight_kg integer DEFAULT 0,
    power_capacity_watts integer DEFAULT 0,
    allow_front_rear_mount integer DEFAULT 1,
    mount_policy text DEFAULT 'front_rear'::text NOT NULL,
    description text DEFAULT ''::text,
    created_at text DEFAULT CURRENT_TIMESTAMP,
    updated_at text DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: racks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.racks (
    id character varying(50) NOT NULL,
    site_id character varying(50) NOT NULL,
    rack_code character varying(50) NOT NULL,
    rack_name character varying(100) NOT NULL,
    name character varying(100) DEFAULT ''::character varying,
    datacenter character varying(100) DEFAULT ''::character varying,
    floor character varying(100) DEFAULT ''::character varying,
    room character varying(100) DEFAULT ''::character varying,
    "row" character varying(50) DEFAULT ''::character varying,
    room_name character varying(100),
    row_name character varying(50),
    total_u integer DEFAULT 42 NOT NULL,
    used_u integer DEFAULT 0 NOT NULL,
    available_u integer DEFAULT 42 NOT NULL,
    power_capacity_w integer DEFAULT 5000,
    power_capacity_watts integer DEFAULT 0,
    current_power_w integer DEFAULT 0,
    power_utilization numeric(5,2) DEFAULT 0,
    max_weight_kg integer,
    current_weight_kg integer DEFAULT 0,
    cooling_zone character varying(50),
    status character varying(20) DEFAULT 'active'::character varying,
    placement_strategy character varying(20) DEFAULT 'bottom_first'::character varying,
    mount_policy character varying(20) DEFAULT 'front_rear'::character varying NOT NULL,
    layout_revision integer DEFAULT 1 NOT NULL,
    remarks text,
    description text DEFAULT ''::text,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    rack_type_id character varying(50) DEFAULT ''::character varying,
    width_mm integer DEFAULT 600,
    depth_mm integer DEFAULT 1000,
    allow_front_rear_mount integer DEFAULT 1
);


--
-- Name: reconciliation_actions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.reconciliation_actions (
    id text NOT NULL,
    finding_id text NOT NULL,
    action_type text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    requested_by text NOT NULL,
    approved_by text,
    payload_json text DEFAULT '{}'::text,
    result_json text DEFAULT '{}'::text,
    error_message text DEFAULT ''::text,
    created_at text NOT NULL,
    applied_at text
);


--
-- Name: reconciliation_findings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.reconciliation_findings (
    id text NOT NULL,
    run_id text NOT NULL,
    observation_id text,
    finding_type text NOT NULL,
    status text DEFAULT 'open'::text NOT NULL,
    risk_level text DEFAULT 'medium'::text NOT NULL,
    target_type text,
    target_id text,
    tenant_id text,
    site_id text,
    observed_json text DEFAULT '{}'::text,
    current_json text DEFAULT '{}'::text,
    proposed_json text DEFAULT '{}'::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    resolved_at text,
    resolved_by text
);


--
-- Name: reconciliation_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.reconciliation_runs (
    id text NOT NULL,
    discovery_run_id text,
    status text DEFAULT 'open'::text NOT NULL,
    requested_by text DEFAULT 'system'::text,
    started_at text NOT NULL,
    completed_at text,
    total_findings integer DEFAULT 0,
    open_findings integer DEFAULT 0,
    summary_json text DEFAULT '{}'::text
);


--
-- Name: roles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.roles (
    id text NOT NULL,
    role_name text NOT NULL,
    description text DEFAULT ''::text
);


--
-- Name: route_cache; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.route_cache (
    id text NOT NULL,
    device_id text NOT NULL,
    vrf_name text DEFAULT 'default'::text NOT NULL,
    prefix text NOT NULL,
    mask text NOT NULL,
    next_hop text NOT NULL,
    protocol text NOT NULL,
    interface text DEFAULT ''::text NOT NULL,
    metric integer DEFAULT 0 NOT NULL,
    last_update text NOT NULL
);


--
-- Name: route_table; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.route_table (
    id text NOT NULL,
    device_id text NOT NULL,
    vrf_name text DEFAULT 'default'::text NOT NULL,
    destination text NOT NULL,
    next_hop text DEFAULT ''::text NOT NULL,
    outgoing_interface text DEFAULT ''::text NOT NULL,
    protocol text DEFAULT 'static'::text NOT NULL,
    metric integer DEFAULT 0,
    preference integer DEFAULT 0,
    active integer DEFAULT 1,
    last_updated text NOT NULL,
    route_source text DEFAULT ''::text,
    age integer DEFAULT 0,
    tag integer DEFAULT 0,
    as_path text DEFAULT ''::text,
    community text DEFAULT ''::text,
    origin text DEFAULT ''::text,
    local_pref integer DEFAULT 0,
    med integer DEFAULT 0
);


--
-- Name: routing_neighbors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.routing_neighbors (
    id text NOT NULL,
    device_id text NOT NULL,
    protocol text NOT NULL,
    neighbor_id text DEFAULT ''::text,
    neighbor_ip text DEFAULT ''::text,
    local_ip text DEFAULT ''::text,
    local_interface text DEFAULT ''::text,
    vrf_name text DEFAULT 'default'::text NOT NULL,
    state text DEFAULT ''::text NOT NULL,
    uptime text DEFAULT ''::text,
    local_as integer DEFAULT 0,
    remote_as integer DEFAULT 0,
    area_id text DEFAULT ''::text,
    last_updated text NOT NULL
);


--
-- Name: saved_config_searches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.saved_config_searches (
    id text NOT NULL,
    owner_username text NOT NULL,
    name text NOT NULL,
    query_text text NOT NULL,
    search_type text DEFAULT 'AUTO'::text NOT NULL,
    search_scope text DEFAULT 'LATEST_VALID_RUNNING'::text NOT NULL,
    filters_json text DEFAULT '{}'::text NOT NULL,
    is_favorite integer DEFAULT 0 NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    last_used_at text DEFAULT ''::text NOT NULL
);


--
-- Name: scheduled_job_authorization_grants; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scheduled_job_authorization_grants (
    grant_id text NOT NULL,
    job_id text NOT NULL,
    version integer NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    owner_id text NOT NULL,
    tenant_id text NOT NULL,
    template_version text DEFAULT ''::text NOT NULL,
    manifest_hash text NOT NULL,
    grant_json jsonb NOT NULL,
    valid_until timestamp with time zone NOT NULL,
    max_runs integer NOT NULL,
    used_runs integer DEFAULT 0 NOT NULL,
    max_targets integer NOT NULL,
    ticket_source_type text NOT NULL,
    ticket_id text NOT NULL,
    ticket_number text DEFAULT ''::text NOT NULL,
    ticket_title text DEFAULT ''::text NOT NULL,
    change_order_id text DEFAULT ''::text NOT NULL,
    change_order_number text DEFAULT ''::text NOT NULL,
    created_by_id text NOT NULL,
    approved_by_id text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    revoked_at timestamp with time zone,
    CONSTRAINT scheduled_job_authorization_grants_max_runs_check CHECK (((max_runs >= 1) AND (max_runs <= 10000))),
    CONSTRAINT scheduled_job_authorization_grants_max_targets_check CHECK (((max_targets >= 1) AND (max_targets <= 10000))),
    CONSTRAINT scheduled_job_authorization_grants_status_check CHECK ((status = ANY (ARRAY['active'::text, 'revoked'::text, 'expired'::text, 'exhausted'::text, 'superseded'::text]))),
    CONSTRAINT scheduled_job_authorization_grants_ticket_source_type_check CHECK ((ticket_source_type = ANY (ARRAY['incident'::text, 'service_request'::text]))),
    CONSTRAINT scheduled_job_authorization_grants_used_runs_check CHECK ((used_runs >= 0)),
    CONSTRAINT scheduled_job_authorization_grants_version_check CHECK ((version > 0))
);


--
-- Name: scheduled_job_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scheduled_job_runs (
    run_id text NOT NULL,
    run_key text NOT NULL,
    job_id text NOT NULL,
    job_name text DEFAULT ''::text NOT NULL,
    job_type text DEFAULT ''::text NOT NULL,
    action_type text DEFAULT ''::text NOT NULL,
    trigger_type text NOT NULL,
    scheduled_for timestamp with time zone NOT NULL,
    grant_id text,
    grant_version integer DEFAULT 0 NOT NULL,
    snapshot_hash text DEFAULT ''::text NOT NULL,
    ticket_source_type text DEFAULT ''::text NOT NULL,
    ticket_id text DEFAULT ''::text NOT NULL,
    ticket_number text DEFAULT ''::text NOT NULL,
    ticket_title text DEFAULT ''::text NOT NULL,
    change_order_id text DEFAULT ''::text NOT NULL,
    change_order_number text DEFAULT ''::text NOT NULL,
    owner_id text DEFAULT ''::text NOT NULL,
    tenant_id text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'queued'::text NOT NULL,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    target_count integer DEFAULT 0 NOT NULL,
    success_count integer DEFAULT 0 NOT NULL,
    failed_count integer DEFAULT 0 NOT NULL,
    error_code text DEFAULT ''::text NOT NULL,
    error_summary text DEFAULT ''::text NOT NULL,
    execution_id text DEFAULT ''::text NOT NULL,
    resolved_from_status text DEFAULT ''::text NOT NULL,
    resolved_outcome text DEFAULT ''::text NOT NULL,
    resolved_by_id text DEFAULT ''::text NOT NULL,
    resolved_by_username text DEFAULT ''::text NOT NULL,
    resolved_at timestamp with time zone,
    resolution_note text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT scheduled_job_runs_failed_count_check CHECK ((failed_count >= 0)),
    CONSTRAINT scheduled_job_runs_status_check CHECK ((status = ANY (ARRAY['queued'::text, 'running'::text, 'succeeded'::text, 'failed'::text, 'partial_failure'::text, 'unknown'::text, 'denied'::text, 'skipped'::text]))),
    CONSTRAINT scheduled_job_runs_success_count_check CHECK ((success_count >= 0)),
    CONSTRAINT scheduled_job_runs_target_count_check CHECK ((target_count >= 0)),
    CONSTRAINT scheduled_job_runs_trigger_type_check CHECK ((trigger_type = ANY (ARRAY['cron'::text, 'once'::text])))
);


--
-- Name: scheduled_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scheduled_jobs (
    id text NOT NULL,
    name text NOT NULL,
    job_type text DEFAULT 'cron'::text NOT NULL,
    action_type text DEFAULT 'command'::text NOT NULL,
    cron_expr text DEFAULT ''::text,
    scheduled_at text DEFAULT ''::text,
    device_scope text DEFAULT 'all'::text NOT NULL,
    device_filter text DEFAULT ''::text,
    commands text DEFAULT ''::text,
    script_id text DEFAULT ''::text,
    is_config integer DEFAULT 0,
    config_reason text DEFAULT ''::text,
    enabled integer DEFAULT 1,
    status text DEFAULT 'pending'::text NOT NULL,
    approved_by text DEFAULT ''::text,
    approved_at text DEFAULT ''::text,
    last_run_at text DEFAULT ''::text,
    last_run_status text DEFAULT ''::text,
    run_count integer DEFAULT 0,
    use_admin_creds integer DEFAULT 0,
    created_by text DEFAULT 'system'::text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    created_by_id text DEFAULT ''::text NOT NULL,
    tenant_id text DEFAULT ''::text NOT NULL,
    script_sha256 text DEFAULT ''::text NOT NULL,
    authorization_manifest_hash text DEFAULT ''::text NOT NULL,
    authorization_mode text DEFAULT 'legacy'::text NOT NULL,
    updated_by text DEFAULT ''::text NOT NULL,
    current_authorization_grant_id text DEFAULT ''::text NOT NULL,
    deleted_at timestamp with time zone
);


--
-- Name: scheduler_locks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scheduler_locks (
    lock_name text NOT NULL,
    owner_token text NOT NULL,
    locked_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone NOT NULL
);


--
-- Name: scripts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.scripts (
    id text NOT NULL,
    name text,
    content text,
    description text,
    platform text,
    category text DEFAULT 'custom'::text,
    script_type text DEFAULT 'shell'::text,
    author text DEFAULT 'admin'::text,
    version text DEFAULT 'v1.0.0'::text,
    status text DEFAULT 'released'::text,
    submitter_id text DEFAULT ''::text,
    submitter_name text DEFAULT ''::text,
    approver_id text DEFAULT ''::text,
    approver_username text DEFAULT ''::text,
    rejected_reason text DEFAULT ''::text,
    created_at text,
    updated_at text,
    parent_script_id text DEFAULT ''::text,
    script_family text DEFAULT ''::text,
    is_latest integer DEFAULT 1,
    created_by_id text DEFAULT ''::text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    approved_by_id text DEFAULT ''::text NOT NULL,
    content_sha256 text DEFAULT ''::text NOT NULL
);


--
-- Name: service_catalog_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_catalog_items (
    id text NOT NULL,
    tenant_id text NOT NULL,
    item_key text NOT NULL,
    name text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    current_version integer DEFAULT 0 NOT NULL,
    active boolean DEFAULT false NOT NULL,
    created_by_id text DEFAULT ''::text NOT NULL,
    created_by_username text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: service_catalog_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_catalog_versions (
    id text NOT NULL,
    catalog_item_id text NOT NULL,
    version integer NOT NULL,
    request_schema_json jsonb DEFAULT '{"fields": []}'::jsonb NOT NULL,
    requires_approval boolean DEFAULT false NOT NULL,
    assignment_group_id text,
    approval_group_id text,
    fulfillment_instructions text DEFAULT ''::text NOT NULL,
    acceptance_criteria text DEFAULT ''::text NOT NULL,
    sla_policy_version_id text,
    published_by_id text DEFAULT ''::text NOT NULL,
    published_by_username text DEFAULT ''::text NOT NULL,
    published_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT service_catalog_versions_check CHECK (((NOT requires_approval) OR (approval_group_id IS NOT NULL)))
);


--
-- Name: service_request_change_order_links; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_request_change_order_links (
    id text NOT NULL,
    service_request_id text NOT NULL,
    change_order_id text NOT NULL,
    linked_by_id text DEFAULT ''::text NOT NULL,
    linked_by_username text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: service_request_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_request_events (
    id text NOT NULL,
    request_id text NOT NULL,
    event_type text NOT NULL,
    actor_id text DEFAULT ''::text NOT NULL,
    actor_username text DEFAULT ''::text NOT NULL,
    summary text DEFAULT ''::text NOT NULL,
    evidence_json jsonb DEFAULT 'null'::jsonb NOT NULL,
    details_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: service_requests; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.service_requests (
    id text NOT NULL,
    request_number text NOT NULL,
    catalog_item_id text NOT NULL,
    catalog_version_id text NOT NULL,
    tenant_id text NOT NULL,
    title text NOT NULL,
    priority text DEFAULT 'P3'::text NOT NULL,
    status text DEFAULT 'submitted'::text NOT NULL,
    requester_id text NOT NULL,
    requester_username text DEFAULT ''::text NOT NULL,
    assignment_group_id text,
    assignee_id text,
    assignee_username text DEFAULT ''::text NOT NULL,
    approval_group_id text,
    details_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    catalog_snapshot_json jsonb NOT NULL,
    delivery_summary text DEFAULT ''::text NOT NULL,
    delivery_evidence_json jsonb DEFAULT 'null'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    completed_at timestamp with time zone,
    CONSTRAINT service_requests_priority_check CHECK ((priority = ANY (ARRAY['P1'::text, 'P2'::text, 'P3'::text, 'P4'::text]))),
    CONSTRAINT service_requests_status_check CHECK ((status = ANY (ARRAY['submitted'::text, 'pending_approval'::text, 'accepted'::text, 'in_progress'::text, 'waiting_external'::text, 'pending_confirmation'::text, 'completed'::text, 'rejected'::text, 'cancelled'::text])))
);


--
-- Name: sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sessions (
    token text NOT NULL,
    user_id text NOT NULL,
    username text NOT NULL,
    role text NOT NULL,
    created_at real NOT NULL
);


--
-- Name: sites; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sites (
    id text NOT NULL,
    site_code text NOT NULL,
    site_name text NOT NULL,
    country text DEFAULT ''::text,
    state_province text DEFAULT ''::text,
    city text DEFAULT ''::text,
    district text DEFAULT ''::text,
    contact_name text DEFAULT ''::text,
    contact_phone text DEFAULT ''::text,
    contact_email text DEFAULT ''::text,
    timezone text DEFAULT 'Asia/Shanghai'::text,
    address text DEFAULT ''::text,
    status text DEFAULT 'active'::text,
    tenant_id text,
    created_at text DEFAULT CURRENT_TIMESTAMP,
    updated_at text DEFAULT CURRENT_TIMESTAMP
);


--
-- Name: snmp_device_discoveries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_device_discoveries (
    device_id text NOT NULL,
    vendor text DEFAULT ''::text NOT NULL,
    platform text DEFAULT ''::text NOT NULL,
    model text DEFAULT ''::text NOT NULL,
    software_version text DEFAULT ''::text NOT NULL,
    sys_object_id text DEFAULT ''::text NOT NULL,
    sys_descr text DEFAULT ''::text NOT NULL,
    sys_name text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    reason text DEFAULT ''::text NOT NULL,
    rule_version text DEFAULT ''::text NOT NULL,
    identity_json text DEFAULT '{}'::text NOT NULL,
    metrics_json text DEFAULT '{}'::text NOT NULL,
    interface_json text DEFAULT '{}'::text NOT NULL,
    exporter_json text DEFAULT '{}'::text NOT NULL,
    observed_at text,
    updated_at text NOT NULL
);


--
-- Name: snmp_hardware_capabilities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_hardware_capabilities (
    device_id text NOT NULL,
    tenant_id text,
    asset_id text,
    source_type text NOT NULL,
    component_class text NOT NULL,
    last_status text NOT NULL,
    coverage_complete boolean DEFAULT false NOT NULL,
    active_sensor_count integer DEFAULT 0 NOT NULL,
    last_discovered_count integer DEFAULT 0 NOT NULL,
    rule_version text DEFAULT ''::text NOT NULL,
    discovery_version text DEFAULT ''::text NOT NULL,
    artifact_version text DEFAULT ''::text NOT NULL,
    last_run_id text DEFAULT ''::text NOT NULL,
    last_attempt_at timestamp with time zone NOT NULL,
    last_success_at timestamp with time zone,
    reason_code text DEFAULT ''::text NOT NULL,
    reason text DEFAULT ''::text NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT snmp_hardware_capabilities_active_sensor_count_check CHECK ((active_sensor_count >= 0)),
    CONSTRAINT snmp_hardware_capabilities_last_discovered_count_check CHECK ((last_discovered_count >= 0)),
    CONSTRAINT snmp_hardware_capabilities_last_status_check CHECK ((last_status = ANY (ARRAY['success'::text, 'partial'::text, 'failed'::text, 'unsupported'::text, 'not_found'::text])))
);


--
-- Name: snmp_hardware_discovery_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_hardware_discovery_runs (
    attempt_id text NOT NULL,
    run_id text NOT NULL,
    device_id text NOT NULL,
    tenant_id text,
    asset_id text,
    source_type text NOT NULL,
    component_class text NOT NULL,
    status text NOT NULL,
    coverage_complete boolean DEFAULT false NOT NULL,
    discovered_count integer DEFAULT 0 NOT NULL,
    rule_version text DEFAULT ''::text NOT NULL,
    discovery_version text DEFAULT ''::text NOT NULL,
    artifact_version text DEFAULT ''::text NOT NULL,
    reason_code text DEFAULT ''::text NOT NULL,
    reason text DEFAULT ''::text NOT NULL,
    started_at timestamp with time zone NOT NULL,
    finished_at timestamp with time zone NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    CONSTRAINT snmp_hardware_discovery_runs_discovered_count_check CHECK ((discovered_count >= 0)),
    CONSTRAINT snmp_hardware_discovery_runs_status_check CHECK ((status = ANY (ARRAY['success'::text, 'partial'::text, 'failed'::text, 'unsupported'::text, 'not_found'::text])))
);


--
-- Name: snmp_hardware_sensors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_hardware_sensors (
    sensor_id text NOT NULL,
    tenant_id text,
    asset_id text,
    device_id text NOT NULL,
    sensor_key text NOT NULL,
    source_type text NOT NULL,
    source_id text DEFAULT ''::text NOT NULL,
    component_class text NOT NULL,
    measurement_type text NOT NULL,
    series_variant text DEFAULT ''::text NOT NULL,
    index_json jsonb DEFAULT '[]'::jsonb NOT NULL,
    index_labels_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    oid text DEFAULT ''::text,
    unit text DEFAULT ''::text NOT NULL,
    scale double precision DEFAULT 1 NOT NULL,
    value_offset double precision DEFAULT 0 NOT NULL,
    states_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    thresholds_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    metadata_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    sensor_name text DEFAULT ''::text NOT NULL,
    entity_name text DEFAULT ''::text NOT NULL,
    group_name text DEFAULT ''::text NOT NULL,
    rule_version text DEFAULT ''::text NOT NULL,
    discovery_status text DEFAULT 'present'::text NOT NULL,
    lifecycle_status text DEFAULT 'active'::text NOT NULL,
    missing_success_count integer DEFAULT 0 NOT NULL,
    last_missing_run_id text DEFAULT ''::text NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    last_value double precision,
    last_raw_value text,
    last_quality text DEFAULT 'missing'::text NOT NULL,
    first_seen timestamp with time zone NOT NULL,
    last_seen timestamp with time zone NOT NULL,
    last_success timestamp with time zone,
    last_run_id text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    data_origin text DEFAULT 'legacy_snmp'::text NOT NULL,
    native_instance_id text,
    native_device_id text,
    native_entity_id text,
    last_sample_at timestamp with time zone,
    CONSTRAINT snmp_hardware_sensors_discovery_status_check CHECK ((discovery_status = ANY (ARRAY['present'::text, 'not_present'::text]))),
    CONSTRAINT snmp_hardware_sensors_last_quality_check CHECK ((last_quality = ANY (ARRAY['good'::text, 'missing'::text, 'invalid'::text, 'stale'::text, 'unsupported_mapping'::text]))),
    CONSTRAINT snmp_hardware_sensors_lifecycle_status_check CHECK ((lifecycle_status = ANY (ARRAY['active'::text, 'pending_retirement'::text, 'retired'::text]))),
    CONSTRAINT snmp_hardware_sensors_missing_success_count_check CHECK ((missing_success_count >= 0))
);


--
-- Name: snmp_interface_counter_samples; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_interface_counter_samples (
    device_id text NOT NULL,
    profile_id text NOT NULL,
    config_hash text DEFAULT ''::text NOT NULL,
    values_json text DEFAULT '{}'::text NOT NULL,
    sampled_at text NOT NULL,
    device_uptime_cs bigint,
    updated_at text NOT NULL
);


--
-- Name: snmp_librenms_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_librenms_rules (
    id text NOT NULL,
    os_key text NOT NULL,
    vendor text DEFAULT ''::text NOT NULL,
    platform text DEFAULT ''::text NOT NULL,
    display_name text DEFAULT ''::text NOT NULL,
    detection_json text DEFAULT '{}'::text NOT NULL,
    oid_candidates_json text DEFAULT '[]'::text NOT NULL,
    source_path text DEFAULT ''::text NOT NULL,
    source_commit text DEFAULT ''::text NOT NULL,
    rule_status text DEFAULT 'active'::text NOT NULL,
    generated_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: snmp_metric_counter_samples; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_metric_counter_samples (
    device_id text NOT NULL,
    profile_id text NOT NULL,
    metric_name text NOT NULL,
    oid text NOT NULL,
    config_hash text DEFAULT ''::text NOT NULL,
    counter_bits integer NOT NULL,
    values_json text DEFAULT '{}'::text NOT NULL,
    sampled_at text NOT NULL,
    device_uptime_cs bigint,
    updated_at text NOT NULL
);


--
-- Name: snmp_metric_profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_metric_profiles (
    id text NOT NULL,
    vendor_key text NOT NULL,
    vendor_name text DEFAULT ''::text NOT NULL,
    model_key text NOT NULL,
    model_name text DEFAULT ''::text NOT NULL,
    cpu_oid text DEFAULT ''::text NOT NULL,
    memory_oid text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    updated_by text DEFAULT ''::text NOT NULL,
    template_name text DEFAULT ''::text NOT NULL,
    source text DEFAULT 'custom'::text NOT NULL,
    official_preset_id text DEFAULT ''::text NOT NULL,
    verification_status text DEFAULT 'unverified'::text NOT NULL,
    last_test_at text,
    last_test_device_id text DEFAULT ''::text NOT NULL,
    last_test_message text DEFAULT ''::text NOT NULL,
    cpu_config_json text DEFAULT '{}'::text NOT NULL,
    memory_config_json text DEFAULT '{}'::text NOT NULL,
    metric_definitions_json text DEFAULT '{}'::text NOT NULL,
    interface_config_json text DEFAULT '{}'::text NOT NULL,
    interface_verification_status text DEFAULT 'unverified'::text NOT NULL,
    interface_last_test_at text,
    interface_last_test_device_id text DEFAULT ''::text NOT NULL,
    interface_last_test_message text DEFAULT ''::text NOT NULL,
    platform_key text DEFAULT ''::text NOT NULL,
    platform_scope_json text DEFAULT '[]'::text NOT NULL,
    model_pattern text DEFAULT ''::text NOT NULL,
    software_version_scope_json text DEFAULT '[]'::text NOT NULL,
    min_version text DEFAULT ''::text NOT NULL,
    max_version text DEFAULT ''::text NOT NULL,
    excluded_versions_json text DEFAULT '[]'::text NOT NULL,
    scope_priority integer DEFAULT 0 NOT NULL
);


--
-- Name: snmp_mib_import_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_mib_import_items (
    id text NOT NULL,
    run_id text NOT NULL,
    source_id text DEFAULT ''::text NOT NULL,
    relative_path text NOT NULL,
    vendor_key text DEFAULT ''::text NOT NULL,
    vendor_name text DEFAULT ''::text NOT NULL,
    filename text DEFAULT ''::text NOT NULL,
    sha256 text DEFAULT ''::text NOT NULL,
    file_size integer DEFAULT 0 NOT NULL,
    raw_file_path text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    mib_id text DEFAULT ''::text NOT NULL,
    module_name text DEFAULT ''::text NOT NULL,
    node_count integer DEFAULT 0 NOT NULL,
    error text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: snmp_mib_import_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_mib_import_runs (
    id text NOT NULL,
    source_id text DEFAULT ''::text NOT NULL,
    source_type text DEFAULT 'librenms'::text NOT NULL,
    source_commit text DEFAULT ''::text NOT NULL,
    source_path text DEFAULT ''::text NOT NULL,
    parser_version text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'running'::text NOT NULL,
    total_files integer DEFAULT 0 NOT NULL,
    processed_files integer DEFAULT 0 NOT NULL,
    imported_files integer DEFAULT 0 NOT NULL,
    updated_files integer DEFAULT 0 NOT NULL,
    skipped_files integer DEFAULT 0 NOT NULL,
    failed_files integer DEFAULT 0 NOT NULL,
    duplicate_files integer DEFAULT 0 NOT NULL,
    zero_node_files integer DEFAULT 0 NOT NULL,
    total_nodes integer DEFAULT 0 NOT NULL,
    current_path text DEFAULT ''::text NOT NULL,
    error text DEFAULT ''::text NOT NULL,
    started_at text NOT NULL,
    completed_at text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: snmp_mib_nodes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_mib_nodes (
    id text NOT NULL,
    mib_id text NOT NULL,
    node_name text NOT NULL,
    oid text NOT NULL,
    parent_oid text DEFAULT ''::text NOT NULL,
    syntax_type text DEFAULT ''::text NOT NULL,
    access_type text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'current'::text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: snmp_mib_sources; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_mib_sources (
    id text NOT NULL,
    source_type text DEFAULT 'librenms'::text NOT NULL,
    source_name text NOT NULL,
    source_commit text DEFAULT ''::text NOT NULL,
    root_path text DEFAULT ''::text NOT NULL,
    manifest_path text DEFAULT ''::text NOT NULL,
    file_count integer DEFAULT 0 NOT NULL,
    status text DEFAULT 'ready'::text NOT NULL,
    error text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: snmp_mibs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_mibs (
    id text NOT NULL,
    name text NOT NULL,
    vendor text DEFAULT 'General'::text NOT NULL,
    filename text NOT NULL,
    file_size integer DEFAULT 0 NOT NULL,
    node_count integer DEFAULT 0 NOT NULL,
    source_type text DEFAULT 'user_upload'::text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    content_text text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    source_id text DEFAULT ''::text NOT NULL,
    source_commit text DEFAULT ''::text NOT NULL,
    relative_path text DEFAULT ''::text NOT NULL,
    raw_file_path text DEFAULT ''::text NOT NULL,
    sha256 text DEFAULT ''::text NOT NULL,
    parse_status text DEFAULT 'legacy'::text NOT NULL,
    parse_error text DEFAULT ''::text NOT NULL,
    parser_version text DEFAULT 'legacy'::text NOT NULL,
    module_oid text DEFAULT ''::text NOT NULL,
    import_run_id text DEFAULT ''::text NOT NULL,
    is_active integer DEFAULT 1 NOT NULL
);


--
-- Name: snmp_module_variants; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_module_variants (
    id text NOT NULL,
    module_id text NOT NULL,
    variant_key text NOT NULL,
    display_name text NOT NULL,
    generator_config_version text DEFAULT ''::text NOT NULL,
    generated_config_version text DEFAULT ''::text NOT NULL,
    max_repetitions integer DEFAULT 25 NOT NULL,
    retries integer DEFAULT 2 NOT NULL,
    request_timeout_ms integer DEFAULT 3000 NOT NULL,
    scrape_timeout_ms integer DEFAULT 20000 NOT NULL,
    supported_models text DEFAULT '[]'::text NOT NULL,
    supported_version_scope text DEFAULT '[]'::text NOT NULL,
    verified_models text DEFAULT '[]'::text NOT NULL,
    verified_versions text DEFAULT '[]'::text NOT NULL,
    mib_bundle_id text DEFAULT ''::text NOT NULL,
    mib_hash text DEFAULT ''::text NOT NULL,
    generator_version text DEFAULT ''::text NOT NULL,
    generator_config_hash text DEFAULT ''::text NOT NULL,
    generated_output_hash text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'DRAFT'::text NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    oid_config_json text DEFAULT '{}'::text NOT NULL,
    supported_platforms text DEFAULT '[]'::text NOT NULL
);


--
-- Name: snmp_modules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.snmp_modules (
    id text NOT NULL,
    module_key text NOT NULL,
    display_name text NOT NULL,
    vendor text DEFAULT ''::text NOT NULL,
    cli_platform text DEFAULT ''::text NOT NULL,
    feature_domain text DEFAULT ''::text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    metric_group text DEFAULT ''::text NOT NULL,
    walk_fingerprint text DEFAULT ''::text NOT NULL,
    enabled integer DEFAULT 1 NOT NULL,
    built_in integer DEFAULT 0 NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: storage_provider_configs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.storage_provider_configs (
    id text NOT NULL,
    name text NOT NULL,
    backend text DEFAULT 's3'::text NOT NULL,
    endpoint_url text NOT NULL,
    bucket text NOT NULL,
    region text DEFAULT 'us-east-1'::text NOT NULL,
    access_key_id_encrypted text DEFAULT ''::text NOT NULL,
    secret_access_key_encrypted text DEFAULT ''::text NOT NULL,
    force_path_style boolean DEFAULT true NOT NULL,
    verify_tls boolean DEFAULT true NOT NULL,
    is_default boolean DEFAULT false NOT NULL,
    notes text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT storage_provider_configs_backend_chk CHECK ((backend = 's3'::text)),
    CONSTRAINT storage_provider_configs_bucket_chk CHECK ((btrim(bucket) <> ''::text)),
    CONSTRAINT storage_provider_configs_endpoint_chk CHECK ((btrim(endpoint_url) <> ''::text))
);


--
-- Name: storage_usage_bindings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.storage_usage_bindings (
    purpose text NOT NULL,
    provider_mode text DEFAULT 'default'::text NOT NULL,
    provider_id text,
    bucket_override text,
    key_prefix text DEFAULT ''::text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT storage_usage_bindings_mode_chk CHECK ((provider_mode = ANY (ARRAY['default'::text, 'environment'::text, 'profile'::text]))),
    CONSTRAINT storage_usage_bindings_prefix_chk CHECK (((btrim(key_prefix) = ''::text) OR ((key_prefix !~~* '/%'::text) AND (POSITION(('..'::text) IN (key_prefix)) = 0)))),
    CONSTRAINT storage_usage_bindings_profile_chk CHECK (((provider_mode <> 'profile'::text) OR (provider_id IS NOT NULL)))
);


--
-- Name: system_settings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.system_settings (
    key text NOT NULL,
    value text DEFAULT ''::text NOT NULL,
    updated_at text
);


--
-- Name: tag_assignment_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tag_assignment_history (
    id text NOT NULL,
    resource_type text NOT NULL,
    resource_id text NOT NULL,
    tag_id text NOT NULL,
    action text NOT NULL,
    source_type text DEFAULT 'manual'::text NOT NULL,
    rule_id text DEFAULT ''::text,
    operator text DEFAULT ''::text,
    reason text DEFAULT ''::text,
    occurred_at text DEFAULT ''::text
);


--
-- Name: tag_assignments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tag_assignments (
    resource_type text NOT NULL,
    resource_id text NOT NULL,
    tag_id text NOT NULL,
    source_type text DEFAULT 'manual'::text NOT NULL,
    rule_id text DEFAULT ''::text,
    inherited_from_type text DEFAULT ''::text,
    inherited_from_id text DEFAULT ''::text,
    expires_at text DEFAULT ''::text,
    created_at text DEFAULT ''::text,
    created_by text DEFAULT ''::text
);


--
-- Name: tag_categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tag_categories (
    code text NOT NULL,
    label text NOT NULL,
    label_zh text DEFAULT ''::text,
    description text DEFAULT ''::text,
    exclusive integer DEFAULT 0,
    sort_order integer DEFAULT 0,
    is_system integer DEFAULT 0,
    is_active integer DEFAULT 1
);


--
-- Name: tag_definitions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tag_definitions (
    id text NOT NULL,
    category text NOT NULL,
    code text NOT NULL,
    label text NOT NULL,
    label_zh text DEFAULT ''::text,
    color text DEFAULT ''::text,
    icon text DEFAULT ''::text,
    description text DEFAULT ''::text,
    resource_types text DEFAULT '["device"]'::text,
    exclusive_group text DEFAULT ''::text,
    priority integer DEFAULT 0,
    source_type text DEFAULT 'manual'::text NOT NULL,
    is_system integer DEFAULT 0,
    is_active integer DEFAULT 1,
    sort_order integer DEFAULT 0,
    built_in integer DEFAULT 0,
    created_at text DEFAULT ''::text,
    updated_at text DEFAULT ''::text
);


--
-- Name: telemetry_collectors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.telemetry_collectors (
    id text NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    collector_type text DEFAULT 'LOCAL'::text NOT NULL,
    status text DEFAULT 'UNKNOWN'::text NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    management_address text DEFAULT ''::text NOT NULL,
    device_limit integer DEFAULT 50 NOT NULL,
    series_limit integer DEFAULT 25000 NOT NULL,
    samples_per_second_limit double precision DEFAULT 5000 NOT NULL,
    message_bytes_limit bigint DEFAULT 4194304 NOT NULL,
    queue_bytes_limit bigint DEFAULT '17179869184'::bigint NOT NULL,
    receiver_config_bytes_limit bigint DEFAULT 8388608 NOT NULL,
    created_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    updated_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    CONSTRAINT telemetry_collectors_collector_type_check CHECK ((collector_type = ANY (ARRAY['LOCAL'::text, 'REMOTE'::text]))),
    CONSTRAINT telemetry_collectors_device_limit_check CHECK ((device_limit > 0)),
    CONSTRAINT telemetry_collectors_message_bytes_limit_check CHECK ((message_bytes_limit > 0)),
    CONSTRAINT telemetry_collectors_queue_bytes_limit_check CHECK ((queue_bytes_limit > 0)),
    CONSTRAINT telemetry_collectors_receiver_config_bytes_limit_check CHECK ((receiver_config_bytes_limit > 0)),
    CONSTRAINT telemetry_collectors_samples_per_second_limit_check CHECK ((samples_per_second_limit > (0)::double precision)),
    CONSTRAINT telemetry_collectors_series_limit_check CHECK ((series_limit > 0))
);


--
-- Name: telemetry_config_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.telemetry_config_jobs (
    id text NOT NULL,
    tenant_id text NOT NULL,
    collector_id text NOT NULL,
    device_config_id text,
    subscription_id text,
    action text NOT NULL,
    desired_version integer NOT NULL,
    idempotency_key text NOT NULL,
    state text DEFAULT 'QUEUED'::text NOT NULL,
    attempt integer DEFAULT 0 NOT NULL,
    lease_owner text DEFAULT ''::text NOT NULL,
    lease_expires_at text,
    next_retry_at text,
    error_code text DEFAULT ''::text NOT NULL,
    created_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    updated_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    CONSTRAINT ck_telemetry_config_jobs_target CHECK (((device_config_id IS NOT NULL) OR (subscription_id IS NOT NULL))),
    CONSTRAINT telemetry_config_jobs_action_check CHECK ((action = ANY (ARRAY['PUBLISH'::text, 'ENABLE'::text, 'DISABLE'::text, 'DELETE'::text, 'RETRY'::text, 'ROLLBACK'::text]))),
    CONSTRAINT telemetry_config_jobs_attempt_check CHECK ((attempt >= 0)),
    CONSTRAINT telemetry_config_jobs_desired_version_check CHECK ((desired_version > 0)),
    CONSTRAINT telemetry_config_jobs_idempotency_key_check CHECK ((btrim(idempotency_key) <> ''::text)),
    CONSTRAINT telemetry_config_jobs_state_check CHECK ((state = ANY (ARRAY['QUEUED'::text, 'RUNNING'::text, 'SUCCEEDED'::text, 'FAILED'::text, 'CANCELLED'::text])))
);


--
-- Name: telemetry_device_configs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.telemetry_device_configs (
    id text NOT NULL,
    tenant_id text NOT NULL,
    asset_id text NOT NULL,
    device_id text NOT NULL,
    device_source_address text,
    collector_id text NOT NULL,
    profile_id text NOT NULL,
    credential_id text,
    tls_profile_id text,
    allowed_sources jsonb DEFAULT '[]'::jsonb NOT NULL,
    enabled boolean DEFAULT false NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    created_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    updated_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    CONSTRAINT telemetry_device_configs_allowed_sources_check CHECK ((jsonb_typeof(allowed_sources) = 'array'::text)),
    CONSTRAINT telemetry_device_configs_revision_check CHECK ((revision > 0))
);


--
-- Name: telemetry_protocol_profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.telemetry_protocol_profiles (
    id text NOT NULL,
    profile_key text NOT NULL,
    vendor text NOT NULL,
    platform text DEFAULT ''::text NOT NULL,
    model_scope text DEFAULT ''::text NOT NULL,
    version_scope text DEFAULT ''::text NOT NULL,
    adapter_key text NOT NULL,
    encoding text NOT NULL,
    auth_mode text DEFAULT 'unknown'::text NOT NULL,
    required_proto_version text DEFAULT ''::text NOT NULL,
    min_interval_seconds integer,
    official_sources jsonb DEFAULT '[]'::jsonb NOT NULL,
    support_status text DEFAULT 'UNKNOWN'::text NOT NULL,
    is_system boolean DEFAULT true NOT NULL,
    created_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    updated_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    CONSTRAINT telemetry_protocol_profiles_min_interval_seconds_check CHECK ((min_interval_seconds > 0)),
    CONSTRAINT telemetry_protocol_profiles_official_sources_check CHECK ((jsonb_typeof(official_sources) = 'array'::text)),
    CONSTRAINT telemetry_protocol_profiles_support_status_check CHECK ((support_status = ANY (ARRAY['DOCUMENTED'::text, 'SAMPLE_VERIFIED'::text, 'DEVICE_VERIFIED'::text, 'UNSUPPORTED'::text, 'UNKNOWN'::text])))
);


--
-- Name: telemetry_subscription_runtime; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.telemetry_subscription_runtime (
    subscription_id text NOT NULL,
    tenant_id text NOT NULL,
    owner_id text DEFAULT ''::text NOT NULL,
    owner_epoch bigint DEFAULT 0 NOT NULL,
    lease_expires_at text,
    applied_version integer,
    connection_state text DEFAULT 'DISABLED'::text NOT NULL,
    data_state text DEFAULT 'NO_DATA'::text NOT NULL,
    last_received_at text,
    last_valid_at text,
    clock_skew_ms bigint,
    active_series bigint DEFAULT 0 NOT NULL,
    sample_rate double precision DEFAULT 0 NOT NULL,
    queue_depth bigint DEFAULT 0 NOT NULL,
    dropped_samples bigint DEFAULT 0 NOT NULL,
    reconnect_count bigint DEFAULT 0 NOT NULL,
    error_code text DEFAULT ''::text NOT NULL,
    updated_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    CONSTRAINT telemetry_subscription_runtime_active_series_check CHECK ((active_series >= 0)),
    CONSTRAINT telemetry_subscription_runtime_connection_state_check CHECK ((connection_state = ANY (ARRAY['DISABLED'::text, 'AWAITING_DEVICE'::text, 'CONNECTING'::text, 'CONNECTED'::text, 'ERROR'::text]))),
    CONSTRAINT telemetry_subscription_runtime_data_state_check CHECK ((data_state = ANY (ARRAY['NO_DATA'::text, 'FRESH'::text, 'PARTIAL'::text, 'STALE'::text, 'INVALID'::text]))),
    CONSTRAINT telemetry_subscription_runtime_dropped_samples_check CHECK ((dropped_samples >= 0)),
    CONSTRAINT telemetry_subscription_runtime_owner_epoch_check CHECK ((owner_epoch >= 0)),
    CONSTRAINT telemetry_subscription_runtime_queue_depth_check CHECK ((queue_depth >= 0)),
    CONSTRAINT telemetry_subscription_runtime_reconnect_count_check CHECK ((reconnect_count >= 0)),
    CONSTRAINT telemetry_subscription_runtime_sample_rate_check CHECK ((sample_rate >= (0)::double precision))
);


--
-- Name: telemetry_subscription_templates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.telemetry_subscription_templates (
    id text NOT NULL,
    tenant_id text NOT NULL,
    profile_id text NOT NULL,
    template_key text NOT NULL,
    version integer NOT NULL,
    metric_mappings jsonb DEFAULT '[]'::jsonb NOT NULL,
    estimated_series integer DEFAULT 0 NOT NULL,
    default_interval_seconds integer CONSTRAINT telemetry_subscription_templa_default_interval_seconds_not_null NOT NULL,
    status text DEFAULT 'DRAFT'::text NOT NULL,
    created_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    updated_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    CONSTRAINT telemetry_subscription_templates_default_interval_seconds_check CHECK ((default_interval_seconds > 0)),
    CONSTRAINT telemetry_subscription_templates_estimated_series_check CHECK ((estimated_series >= 0)),
    CONSTRAINT telemetry_subscription_templates_metric_mappings_check CHECK ((jsonb_typeof(metric_mappings) = 'array'::text)),
    CONSTRAINT telemetry_subscription_templates_status_check CHECK ((status = ANY (ARRAY['DRAFT'::text, 'PUBLISHED'::text, 'RETIRED'::text]))),
    CONSTRAINT telemetry_subscription_templates_version_check CHECK ((version > 0))
);


--
-- Name: telemetry_subscriptions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.telemetry_subscriptions (
    id text NOT NULL,
    tenant_id text NOT NULL,
    config_id text NOT NULL,
    name text NOT NULL,
    template_id text NOT NULL,
    template_version integer NOT NULL,
    interval_seconds integer NOT NULL,
    path_filters jsonb DEFAULT '[]'::jsonb NOT NULL,
    reserved_series integer DEFAULT 0 NOT NULL,
    reserved_sample_rate double precision DEFAULT 0 NOT NULL,
    desired_enabled boolean DEFAULT false NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    created_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    updated_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    deleted_at text,
    CONSTRAINT telemetry_subscriptions_interval_seconds_check CHECK ((interval_seconds > 0)),
    CONSTRAINT telemetry_subscriptions_name_check CHECK ((btrim(name) <> ''::text)),
    CONSTRAINT telemetry_subscriptions_path_filters_check CHECK ((jsonb_typeof(path_filters) = 'array'::text)),
    CONSTRAINT telemetry_subscriptions_reserved_sample_rate_check CHECK ((reserved_sample_rate >= (0)::double precision)),
    CONSTRAINT telemetry_subscriptions_reserved_series_check CHECK ((reserved_series >= 0)),
    CONSTRAINT telemetry_subscriptions_revision_check CHECK ((revision > 0)),
    CONSTRAINT telemetry_subscriptions_template_version_check CHECK ((template_version > 0))
);


--
-- Name: telemetry_tls_profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.telemetry_tls_profiles (
    id text NOT NULL,
    tenant_id text NOT NULL,
    name text NOT NULL,
    ca_certificate_ref text DEFAULT ''::text NOT NULL,
    client_certificate_ref text DEFAULT ''::text NOT NULL,
    encrypted_private_key_ref text DEFAULT ''::text NOT NULL,
    fingerprint text DEFAULT ''::text NOT NULL,
    valid_from text,
    valid_until text,
    version integer DEFAULT 1 NOT NULL,
    status text DEFAULT 'ACTIVE'::text NOT NULL,
    created_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    updated_at text DEFAULT to_char((CURRENT_TIMESTAMP AT TIME ZONE 'UTC'::text), 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'::text) NOT NULL,
    CONSTRAINT telemetry_tls_profiles_name_check CHECK ((btrim(name) <> ''::text)),
    CONSTRAINT telemetry_tls_profiles_status_check CHECK ((status = ANY (ARRAY['ACTIVE'::text, 'ROTATION_PENDING'::text, 'EXPIRED'::text, 'REVOKED'::text]))),
    CONSTRAINT telemetry_tls_profiles_version_check CHECK ((version > 0))
);


--
-- Name: templates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.templates (
    id text NOT NULL,
    name text,
    type text,
    category text,
    vendor text,
    content text,
    rollback text,
    last_used text,
    description text DEFAULT ''::text,
    platform_family text DEFAULT ''::text,
    software_version text DEFAULT ''::text,
    official_reference text DEFAULT ''::text,
    validation_status text DEFAULT 'draft'::text,
    code text DEFAULT ''::text,
    source_type text DEFAULT 'custom'::text,
    risk_level text DEFAULT 'low'::text,
    status text DEFAULT 'draft'::text,
    current_version text DEFAULT '1.0'::text,
    is_official integer DEFAULT 0,
    created_by text DEFAULT ''::text,
    created_at text DEFAULT ''::text,
    updated_at text DEFAULT ''::text,
    variable_schema_json text DEFAULT '[]'::text,
    example_values_json text DEFAULT '{}'::text,
    usage_notes text DEFAULT ''::text,
    risk_notes text DEFAULT ''::text,
    tags_json text DEFAULT '[]'::text,
    favorite_count integer DEFAULT 0,
    use_count integer DEFAULT 0,
    quality_score integer DEFAULT 0
);


--
-- Name: tenants; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tenants (
    id text NOT NULL,
    name text NOT NULL,
    description text DEFAULT ''::text
);


--
-- Name: ticket_assignment_group_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_assignment_group_members (
    id text NOT NULL,
    group_id text NOT NULL,
    user_id text NOT NULL,
    username text DEFAULT ''::text NOT NULL,
    added_by_id text DEFAULT ''::text NOT NULL,
    added_by_username text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: ticket_assignment_groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_assignment_groups (
    id text NOT NULL,
    tenant_id text NOT NULL,
    name text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    created_by_id text DEFAULT ''::text NOT NULL,
    created_by_username text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: ticket_notification_attempts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_notification_attempts (
    id text NOT NULL,
    outbox_id text NOT NULL,
    attempt_no integer NOT NULL,
    phase text NOT NULL,
    worker_id text DEFAULT ''::text NOT NULL,
    error_code text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ticket_notification_attempts_attempt_no_check CHECK ((attempt_no > 0)),
    CONSTRAINT ticket_notification_attempts_phase_check CHECK ((phase = ANY (ARRAY['started'::text, 'sent'::text, 'failed'::text, 'suppressed'::text])))
);


--
-- Name: ticket_notification_outbox; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_notification_outbox (
    id text NOT NULL,
    event_key text NOT NULL,
    source_type text NOT NULL,
    incident_ticket_id text,
    service_request_id text,
    tenant_id text NOT NULL,
    recipient_user_id text NOT NULL,
    payload_json jsonb NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    available_at timestamp with time zone DEFAULT now() NOT NULL,
    lease_owner text DEFAULT ''::text NOT NULL,
    lease_until timestamp with time zone,
    last_error text DEFAULT ''::text NOT NULL,
    sent_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ticket_notification_outbox_check CHECK ((((source_type = 'incident'::text) AND (incident_ticket_id IS NOT NULL) AND (service_request_id IS NULL)) OR ((source_type = 'service_request'::text) AND (service_request_id IS NOT NULL) AND (incident_ticket_id IS NULL)))),
    CONSTRAINT ticket_notification_outbox_source_type_check CHECK ((source_type = ANY (ARRAY['incident'::text, 'service_request'::text]))),
    CONSTRAINT ticket_notification_outbox_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'sending'::text, 'sent'::text, 'failed'::text, 'suppressed'::text])))
);


--
-- Name: ticket_sla_clocks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_sla_clocks (
    id text NOT NULL,
    source_type text NOT NULL,
    incident_ticket_id text,
    service_request_id text,
    kind text NOT NULL,
    policy_version_id text NOT NULL,
    tenant_id text NOT NULL,
    status text DEFAULT 'running'::text NOT NULL,
    started_at timestamp with time zone NOT NULL,
    running_since timestamp with time zone,
    deadline_at timestamp with time zone NOT NULL,
    remaining_work_seconds bigint NOT NULL,
    completed_at timestamp with time zone,
    warning_sent_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ticket_sla_clocks_check CHECK ((((source_type = 'incident'::text) AND (incident_ticket_id IS NOT NULL) AND (service_request_id IS NULL) AND (kind = ANY (ARRAY['response'::text, 'restore'::text]))) OR ((source_type = 'service_request'::text) AND (service_request_id IS NOT NULL) AND (incident_ticket_id IS NULL) AND (kind = ANY (ARRAY['response'::text, 'fulfillment'::text]))))),
    CONSTRAINT ticket_sla_clocks_kind_check CHECK ((kind = ANY (ARRAY['response'::text, 'restore'::text, 'fulfillment'::text]))),
    CONSTRAINT ticket_sla_clocks_remaining_work_seconds_check CHECK ((remaining_work_seconds >= 0)),
    CONSTRAINT ticket_sla_clocks_source_type_check CHECK ((source_type = ANY (ARRAY['incident'::text, 'service_request'::text]))),
    CONSTRAINT ticket_sla_clocks_status_check CHECK ((status = ANY (ARRAY['running'::text, 'paused'::text, 'met'::text, 'breached'::text, 'stopped'::text])))
);


--
-- Name: ticket_sla_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_sla_events (
    id text NOT NULL,
    clock_id text NOT NULL,
    event_type text NOT NULL,
    actor_id text DEFAULT ''::text NOT NULL,
    actor_username text DEFAULT ''::text NOT NULL,
    details_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: ticket_sla_policies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_sla_policies (
    id text NOT NULL,
    tenant_id text NOT NULL,
    name text NOT NULL,
    current_version integer DEFAULT 0 NOT NULL,
    created_by_id text DEFAULT ''::text NOT NULL,
    created_by_username text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: ticket_sla_policy_assignments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_sla_policy_assignments (
    tenant_id text NOT NULL,
    source_type text NOT NULL,
    priority text NOT NULL,
    policy_version_id text NOT NULL,
    updated_by_id text DEFAULT ''::text NOT NULL,
    updated_by_username text DEFAULT ''::text NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ticket_sla_policy_assignments_priority_check CHECK ((priority = ANY (ARRAY['P1'::text, 'P2'::text, 'P3'::text, 'P4'::text]))),
    CONSTRAINT ticket_sla_policy_assignments_source_type_check CHECK ((source_type = ANY (ARRAY['incident'::text, 'service_request'::text])))
);


--
-- Name: ticket_sla_policy_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_sla_policy_versions (
    id text NOT NULL,
    policy_id text NOT NULL,
    version integer NOT NULL,
    source_type text NOT NULL,
    priority text NOT NULL,
    response_target_minutes integer,
    restore_target_minutes integer,
    fulfillment_target_minutes integer,
    warning_before_minutes integer,
    calendar_version_id text NOT NULL,
    created_by_id text DEFAULT ''::text NOT NULL,
    created_by_username text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ticket_sla_policy_versions_check CHECK (((COALESCE(response_target_minutes, 0) > 0) OR (COALESCE(restore_target_minutes, 0) > 0) OR (COALESCE(fulfillment_target_minutes, 0) > 0))),
    CONSTRAINT ticket_sla_policy_versions_check1 CHECK ((((source_type = 'incident'::text) AND (fulfillment_target_minutes IS NULL)) OR ((source_type = 'service_request'::text) AND (restore_target_minutes IS NULL)))),
    CONSTRAINT ticket_sla_policy_versions_fulfillment_target_minutes_check CHECK (((fulfillment_target_minutes IS NULL) OR (fulfillment_target_minutes > 0))),
    CONSTRAINT ticket_sla_policy_versions_priority_check CHECK ((priority = ANY (ARRAY['P1'::text, 'P2'::text, 'P3'::text, 'P4'::text]))),
    CONSTRAINT ticket_sla_policy_versions_response_target_minutes_check CHECK (((response_target_minutes IS NULL) OR (response_target_minutes > 0))),
    CONSTRAINT ticket_sla_policy_versions_restore_target_minutes_check CHECK (((restore_target_minutes IS NULL) OR (restore_target_minutes > 0))),
    CONSTRAINT ticket_sla_policy_versions_source_type_check CHECK ((source_type = ANY (ARRAY['incident'::text, 'service_request'::text]))),
    CONSTRAINT ticket_sla_policy_versions_warning_before_minutes_check CHECK (((warning_before_minutes IS NULL) OR (warning_before_minutes > 0)))
);


--
-- Name: ticket_work_calendar_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_work_calendar_versions (
    id text NOT NULL,
    calendar_id text NOT NULL,
    version integer NOT NULL,
    timezone text NOT NULL,
    schedule_json jsonb NOT NULL,
    holidays_json jsonb DEFAULT '[]'::jsonb NOT NULL,
    created_by_id text DEFAULT ''::text NOT NULL,
    created_by_username text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: ticket_work_calendars; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_work_calendars (
    id text NOT NULL,
    tenant_id text NOT NULL,
    name text NOT NULL,
    current_version integer DEFAULT 0 NOT NULL,
    created_by_id text DEFAULT ''::text NOT NULL,
    created_by_username text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: topology_change_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_change_events (
    id text NOT NULL,
    tenant_id text NOT NULL,
    entity_type text NOT NULL,
    entity_id text NOT NULL,
    event_type text NOT NULL,
    before_json text,
    after_json text,
    source text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: topology_device_icon_defaults; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_device_icon_defaults (
    device_type text NOT NULL,
    icon_id text NOT NULL,
    updated_by text DEFAULT ''::text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT topology_device_icon_defaults_device_type_check CHECK ((device_type = ANY (ARRAY['switch'::text, 'firewall'::text, 'router'::text, 'load_balancer'::text, 'waf'::text, 'vpn_gateway'::text, 'server'::text, 'wireless_ap'::text, 'wireless_controller'::text, 'wireless'::text, 'generic'::text])))
);


--
-- Name: topology_device_icon_overrides; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_device_icon_overrides (
    device_id text NOT NULL,
    device_type text NOT NULL,
    icon_id text NOT NULL,
    updated_by text DEFAULT ''::text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT topology_device_icon_overrides_device_type_check CHECK ((device_type = ANY (ARRAY['switch'::text, 'firewall'::text, 'router'::text, 'load_balancer'::text, 'waf'::text, 'vpn_gateway'::text, 'server'::text, 'wireless_ap'::text, 'wireless_controller'::text, 'wireless'::text, 'generic'::text])))
);


--
-- Name: topology_device_icons; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_device_icons (
    id text NOT NULL,
    device_type text NOT NULL,
    name text NOT NULL,
    content_type text NOT NULL,
    storage_backend text NOT NULL,
    storage_config_id text,
    storage_bucket text DEFAULT ''::text NOT NULL,
    object_key text NOT NULL,
    object_size integer NOT NULL,
    object_sha256 text NOT NULL,
    created_by text DEFAULT ''::text NOT NULL,
    created_at text NOT NULL,
    CONSTRAINT topology_device_icons_content_type_check CHECK ((content_type = ANY (ARRAY['image/svg+xml'::text, 'image/png'::text]))),
    CONSTRAINT topology_device_icons_device_type_check CHECK ((device_type = ANY (ARRAY['switch'::text, 'firewall'::text, 'router'::text, 'load_balancer'::text, 'waf'::text, 'vpn_gateway'::text, 'server'::text, 'wireless_ap'::text, 'wireless_controller'::text, 'wireless'::text, 'generic'::text]))),
    CONSTRAINT topology_device_icons_name_check CHECK (((btrim(name) <> ''::text) AND (length(name) <= 80))),
    CONSTRAINT topology_device_icons_object_sha256_check CHECK ((length(object_sha256) = 64)),
    CONSTRAINT topology_device_icons_object_size_check CHECK (((object_size > 0) AND (object_size <= 4194304))),
    CONSTRAINT topology_device_icons_storage_backend_check CHECK ((storage_backend = ANY (ARRAY['local'::text, 's3'::text])))
);


--
-- Name: topology_device_lldp_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_device_lldp_snapshots (
    device_id text NOT NULL,
    generation bigint DEFAULT 0 NOT NULL,
    state text DEFAULT 'unknown'::text NOT NULL,
    snapshot_complete boolean DEFAULT false NOT NULL,
    observation_count integer DEFAULT 0 NOT NULL,
    started_at timestamp with time zone,
    completed_at timestamp with time zone,
    action_version text DEFAULT ''::text NOT NULL,
    parser_version text DEFAULT ''::text NOT NULL,
    schema_version text DEFAULT ''::text NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT topology_device_lldp_snapshots_generation_check CHECK ((generation >= 0)),
    CONSTRAINT topology_device_lldp_snapshots_observation_count_check CHECK ((observation_count >= 0)),
    CONSTRAINT topology_device_lldp_snapshots_state_check CHECK ((state = ANY (ARRAY['unknown'::text, 'collecting'::text, 'complete'::text, 'failed'::text])))
);


--
-- Name: topology_discovery_run_devices; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_discovery_run_devices (
    id text NOT NULL,
    run_id text NOT NULL,
    device_id text NOT NULL,
    hostname text DEFAULT ''::text,
    status text DEFAULT 'pending'::text NOT NULL,
    discovery_method text DEFAULT ''::text,
    started_at text,
    completed_at text,
    observations_count integer DEFAULT 0,
    matched_links_count integer DEFAULT 0,
    error_message text DEFAULT ''::text,
    error_code text DEFAULT ''::text,
    attempt_count integer DEFAULT 0,
    last_attempt_at text
);


--
-- Name: topology_discovery_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_discovery_runs (
    id text NOT NULL,
    scope text DEFAULT 'full'::text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    requested_by text DEFAULT 'system'::text,
    protocol_scope text DEFAULT 'lldp'::text,
    started_at text NOT NULL,
    completed_at text,
    total_devices integer DEFAULT 0,
    success_devices integer DEFAULT 0,
    failed_devices integer DEFAULT 0,
    total_observations integer DEFAULT 0,
    total_links integer DEFAULT 0,
    summary_json text DEFAULT '{}'::text,
    site_id text DEFAULT ''::text,
    scope_json text DEFAULT '{}'::text,
    cancel_requested integer DEFAULT 0,
    idempotency_key text DEFAULT ''::text,
    lease_owner text DEFAULT ''::text,
    lease_expires_at text,
    heartbeat_at text,
    attempt_count integer DEFAULT 0,
    max_attempts integer DEFAULT 2,
    timeout_seconds integer DEFAULT 300,
    last_error_code text DEFAULT ''::text
);


--
-- Name: topology_edge_evidence; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_edge_evidence (
    id text NOT NULL,
    edge_id text NOT NULL,
    source_type text NOT NULL,
    source_id text,
    protocol text,
    observation_json text DEFAULT '{}'::text NOT NULL,
    priority integer DEFAULT 0 NOT NULL,
    confidence real DEFAULT 0 NOT NULL,
    observed_at text NOT NULL,
    evidence_type text DEFAULT ''::text,
    source_device_id text DEFAULT ''::text,
    source_interface text DEFAULT ''::text,
    first_seen text,
    last_seen text,
    collector text DEFAULT ''::text
);


--
-- Name: topology_edge_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_edge_history (
    id text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    edge_id text NOT NULL,
    event_type text NOT NULL,
    before_json text,
    after_json text,
    source text DEFAULT 'system'::text NOT NULL,
    actor text DEFAULT 'system'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: topology_edges; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_edges (
    id text NOT NULL,
    tenant_id text NOT NULL,
    source_node_id text NOT NULL,
    target_node_id text NOT NULL,
    source_interface text,
    target_interface text,
    relation_type text NOT NULL,
    direction text DEFAULT 'undirected'::text NOT NULL,
    existence text DEFAULT 'observed'::text NOT NULL,
    existence_confidence real DEFAULT 0 NOT NULL,
    semantic_confidence real DEFAULT 0 NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    is_manual integer DEFAULT 0 NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    first_seen text,
    last_seen text,
    stale_at text,
    created_at text NOT NULL,
    updated_at text NOT NULL,
    manual_confirmed integer DEFAULT 0 NOT NULL,
    semantic_relation text DEFAULT ''::text
);


--
-- Name: topology_group_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_group_members (
    id text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    group_id text NOT NULL,
    node_id text NOT NULL,
    member_role text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    first_seen text,
    last_seen text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: topology_groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_groups (
    id text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    node_id text NOT NULL,
    group_type text NOT NULL,
    display_name text DEFAULT ''::text NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    first_seen text,
    last_seen text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: topology_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_history (
    id text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    entity_type text NOT NULL,
    entity_id text NOT NULL,
    event_type text NOT NULL,
    before_json text,
    after_json text,
    source text DEFAULT 'system'::text NOT NULL,
    actor text DEFAULT 'system'::text NOT NULL,
    created_at text NOT NULL
);


--
-- Name: topology_layouts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_layouts (
    user_id text NOT NULL,
    layout_json text DEFAULT '{}'::text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: topology_links; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_links (
    id text NOT NULL,
    link_key text,
    source_device_id text,
    source_interface_id text,
    source_hostname text,
    source_port text,
    source_port_normalized text,
    target_device_id text,
    target_interface_id text,
    target_hostname text,
    target_port text,
    target_port_normalized text,
    discovery_source text DEFAULT 'lldp'::text,
    confidence real DEFAULT 0.0,
    status text DEFAULT 'up'::text,
    is_inferred integer DEFAULT 0,
    evidence_count integer DEFAULT 1,
    metadata_json text DEFAULT '{}'::text,
    created_at text,
    updated_at text,
    last_seen text,
    source_site_id text DEFAULT ''::text,
    target_site_id text DEFAULT ''::text,
    link_kind text DEFAULT 'physical'::text NOT NULL,
    source_aggregation_name text DEFAULT ''::text NOT NULL,
    target_aggregation_name text DEFAULT ''::text NOT NULL,
    aggregation_protocol text DEFAULT ''::text NOT NULL,
    member_count integer DEFAULT 0 NOT NULL,
    active_member_count integer DEFAULT 0 NOT NULL,
    aggregation_bandwidth_mbps real DEFAULT 0 NOT NULL,
    members_json text DEFAULT '[]'::text NOT NULL
);


--
-- Name: topology_nodes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_nodes (
    id text NOT NULL,
    tenant_id text NOT NULL,
    node_type text NOT NULL,
    canonical_key text NOT NULL,
    display_name text,
    device_id text,
    site_id text,
    role_identity text,
    function text,
    zone text,
    status text DEFAULT 'active'::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    layout_override_json text,
    first_seen text,
    last_seen text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: topology_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_observations (
    id text NOT NULL,
    source_device_id text NOT NULL,
    source_hostname text DEFAULT ''::text,
    source_port_raw text DEFAULT ''::text,
    source_port_normalized text DEFAULT ''::text,
    neighbor_name_raw text DEFAULT ''::text,
    neighbor_name_normalized text DEFAULT ''::text,
    neighbor_ip_address text DEFAULT ''::text,
    target_device_id text,
    target_hostname text DEFAULT ''::text,
    target_port_raw text DEFAULT ''::text,
    target_port_normalized text DEFAULT ''::text,
    protocol text DEFAULT 'lldp'::text NOT NULL,
    confidence real DEFAULT 0.5,
    status text DEFAULT 'active'::text,
    discovery_run_id text,
    raw_payload_json text DEFAULT '{}'::text,
    collected_at text NOT NULL,
    updated_at text NOT NULL,
    source_site_id text DEFAULT ''::text,
    match_method text DEFAULT ''::text,
    match_status text DEFAULT 'unmatched'::text,
    match_candidates_json text DEFAULT '[]'::text,
    first_seen_at text,
    last_seen_at text,
    miss_count integer DEFAULT 0,
    is_active integer DEFAULT 1
);


--
-- Name: topology_protocol_observations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_protocol_observations (
    id text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    discovery_run_id text,
    source_device_id text NOT NULL,
    target_device_id text,
    target_identity text DEFAULT ''::text,
    target_ip text DEFAULT ''::text,
    source_interface text DEFAULT ''::text,
    target_interface text DEFAULT ''::text,
    protocol text NOT NULL,
    relation_type text DEFAULT 'UNKNOWN'::text NOT NULL,
    direction text DEFAULT 'undirected'::text NOT NULL,
    observation_json text DEFAULT '{}'::text NOT NULL,
    confidence real DEFAULT 0 NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    first_seen text NOT NULL,
    last_seen text NOT NULL,
    is_active integer DEFAULT 1 NOT NULL,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: topology_relations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.topology_relations (
    id text NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    edge_id text NOT NULL,
    relation_type text NOT NULL,
    semantic_relation text DEFAULT ''::text NOT NULL,
    direction text DEFAULT 'undirected'::text NOT NULL,
    existence_confidence real DEFAULT 0 NOT NULL,
    semantic_confidence real DEFAULT 0 NOT NULL,
    is_manual integer DEFAULT 0 NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    metadata_json text DEFAULT '{}'::text NOT NULL,
    first_seen text,
    last_seen text,
    created_at text NOT NULL,
    updated_at text NOT NULL
);


--
-- Name: user_resource_scopes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_resource_scopes (
    id text NOT NULL,
    user_id text NOT NULL,
    resource_type text NOT NULL,
    scope_type text NOT NULL,
    scope_id text DEFAULT ''::text NOT NULL,
    actions_json text DEFAULT '[]'::text,
    created_at text NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id text NOT NULL,
    username text,
    password text,
    role text,
    status text,
    last_login text,
    avatar_url text,
    created_at text,
    group_name text DEFAULT ''::text,
    change_groups_json text DEFAULT '[]'::text,
    notification_channels text DEFAULT '{}'::text,
    preferred_language text DEFAULT 'zh'::text,
    role_profile text DEFAULT ''::text,
    fixed_pin text DEFAULT ''::text,
    display_name text DEFAULT ''::text,
    phone text DEFAULT ''::text,
    email text DEFAULT ''::text,
    role_id text DEFAULT ''::text,
    tenant_id text DEFAULT ''::text,
    scope_type text DEFAULT 'global'::text,
    scope_ids_json text DEFAULT '[]'::text,
    mfa_secret text DEFAULT ''::text,
    mfa_enabled integer DEFAULT 0,
    scope_mode text DEFAULT 'legacy'::text NOT NULL
);


--
-- Name: vlan_business_bindings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vlan_business_bindings (
    id text NOT NULL,
    site_id text DEFAULT ''::text NOT NULL,
    vrf_id text DEFAULT ''::text NOT NULL,
    vlan_id integer NOT NULL,
    business_system text NOT NULL,
    department text DEFAULT ''::text NOT NULL,
    owner text DEFAULT ''::text NOT NULL,
    business_level text DEFAULT 'P3'::text NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    description text DEFAULT ''::text NOT NULL,
    created_at text DEFAULT ''::text NOT NULL,
    updated_at text DEFAULT ''::text NOT NULL
);


--
-- Name: vlans; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vlans (
    id text NOT NULL,
    vlan_id integer NOT NULL,
    name text NOT NULL,
    site_id text,
    status text DEFAULT 'active'::text,
    tenant_id text,
    discovery_source text DEFAULT 'manual'::text,
    first_discovered_at text,
    last_discovered_at text,
    discovery_run_id text DEFAULT ''::text,
    vlan_group_id text
);


--
-- Name: vrfs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.vrfs (
    id text NOT NULL,
    vrf_name text NOT NULL,
    rd text DEFAULT ''::text,
    description text DEFAULT ''::text,
    tenant_id text
);


--
-- Name: wan_alert_event_audit; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_alert_event_audit (
    id text NOT NULL,
    event_id text NOT NULL,
    action text NOT NULL,
    actor_id text DEFAULT ''::text,
    actor_name text DEFAULT ''::text,
    before_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    after_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: wan_alert_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_alert_events (
    id text NOT NULL,
    event_key text NOT NULL,
    link_id text NOT NULL,
    metric text NOT NULL,
    severity text NOT NULL,
    status text DEFAULT 'firing'::text NOT NULL,
    title text NOT NULL,
    message text DEFAULT ''::text NOT NULL,
    metric_value numeric(16,3),
    threshold_value numeric(16,3),
    started_at timestamp with time zone NOT NULL,
    last_seen_at timestamp with time zone NOT NULL,
    recovered_at timestamp with time zone,
    details jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone NOT NULL,
    direction text DEFAULT ''::text,
    acknowledged_at text,
    acknowledged_by text DEFAULT ''::text,
    closed_at text,
    closed_by text DEFAULT ''::text,
    updated_at text
);


--
-- Name: wan_alert_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_alert_rules (
    id text NOT NULL,
    link_id text NOT NULL,
    metric text NOT NULL,
    severity text NOT NULL,
    threshold_value numeric(12,3),
    duration_sec integer NOT NULL,
    recovery_threshold numeric(12,3),
    recovery_duration_sec integer NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: wan_baselines; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_baselines (
    id text NOT NULL,
    link_id text NOT NULL,
    direction text DEFAULT 'download'::text NOT NULL,
    weekday integer NOT NULL,
    hour integer NOT NULL,
    sample_count integer DEFAULT 0 NOT NULL,
    median_bps bigint,
    p95_bps bigint,
    stddev_bps numeric,
    median_util_pct numeric(7,3),
    p95_util_pct numeric(7,3),
    window_days integer DEFAULT 30 NOT NULL,
    status text DEFAULT 'ready'::text NOT NULL,
    calculated_at timestamp with time zone NOT NULL
);


--
-- Name: wan_capacity_recommendations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_capacity_recommendations (
    id text NOT NULL,
    link_id text NOT NULL,
    status text DEFAULT 'observing'::text NOT NULL,
    recommendation text NOT NULL,
    confidence numeric(5,3),
    evidence_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    period_start timestamp with time zone NOT NULL,
    period_end timestamp with time zone NOT NULL,
    reviewed_by text DEFAULT ''::text,
    reviewed_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: wan_correlation_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_correlation_events (
    id text NOT NULL,
    correlation_group text NOT NULL,
    root_cause_code text NOT NULL,
    severity text DEFAULT 'info'::text NOT NULL,
    status text DEFAULT 'open'::text NOT NULL,
    confidence numeric(5,3),
    title text NOT NULL,
    summary text DEFAULT ''::text,
    scope_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    rule_version text DEFAULT 'wan-correlation-v1'::text NOT NULL,
    starts_at timestamp with time zone NOT NULL,
    last_seen_at timestamp with time zone NOT NULL,
    resolved_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: wan_correlation_evidence; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_correlation_evidence (
    id text NOT NULL,
    event_id text NOT NULL,
    source_type text NOT NULL,
    source_id text DEFAULT ''::text,
    observed_at timestamp with time zone NOT NULL,
    metric text DEFAULT ''::text,
    metric_value numeric,
    details_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: wan_line_probe_samples; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_line_probe_samples (
    id text NOT NULL,
    tenant_id text NOT NULL,
    link_id text NOT NULL,
    target_id text NOT NULL,
    context_id text NOT NULL,
    context_version text NOT NULL,
    configuration_version integer DEFAULT 1 NOT NULL,
    policy_version integer DEFAULT 0 NOT NULL,
    executor_id text DEFAULT ''::text NOT NULL,
    protocol text NOT NULL,
    route_mode text DEFAULT 'default'::text NOT NULL,
    source_ip text DEFAULT ''::text NOT NULL,
    path_status text DEFAULT 'unverified'::text NOT NULL,
    evidence_version text DEFAULT ''::text NOT NULL,
    path_evidence jsonb DEFAULT '{}'::jsonb NOT NULL,
    target_name text DEFAULT ''::text NOT NULL,
    target_host text DEFAULT ''::text NOT NULL,
    scheduled_at timestamp with time zone NOT NULL,
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    execution_status text DEFAULT 'completed'::text NOT NULL,
    success boolean,
    sla_eligible boolean DEFAULT false NOT NULL,
    latency_ms numeric,
    sent_count integer,
    received_count integer,
    packet_loss_percent numeric,
    rtt_jitter_ms numeric,
    error_type text DEFAULT ''::text NOT NULL,
    error_message text DEFAULT ''::text NOT NULL,
    resolved_ip text DEFAULT ''::text NOT NULL,
    result_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    purpose text DEFAULT 'availability'::text NOT NULL,
    CONSTRAINT wan_line_probe_samples_execution_status_check CHECK ((execution_status = ANY (ARRAY['completed'::text, 'failed'::text, 'skipped'::text, 'unsupported'::text, 'internal_error'::text]))),
    CONSTRAINT wan_line_probe_samples_path_status_check CHECK ((path_status = ANY (ARRAY['verified'::text, 'unverified'::text, 'invalid'::text, 'unsupported'::text])))
);


--
-- Name: wan_line_quality_slots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_line_quality_slots (
    id text NOT NULL,
    tenant_id text NOT NULL,
    link_id text NOT NULL,
    slot_start timestamp with time zone NOT NULL,
    slot_end timestamp with time zone NOT NULL,
    configuration_version integer DEFAULT 1 NOT NULL,
    policy_version integer DEFAULT 0 NOT NULL,
    context_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    context_versions jsonb DEFAULT '[]'::jsonb NOT NULL,
    status text NOT NULL,
    reason_code text DEFAULT ''::text NOT NULL,
    reason text DEFAULT ''::text NOT NULL,
    evidence_refs jsonb DEFAULT '[]'::jsonb NOT NULL,
    sample_count integer DEFAULT 0 NOT NULL,
    eligible_sample_count integer DEFAULT 0 NOT NULL,
    sent_count integer DEFAULT 0 NOT NULL,
    received_count integer DEFAULT 0 NOT NULL,
    coverage_percent numeric,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    updated_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    algorithm_version text DEFAULT 'wan-sla-v1'::text NOT NULL,
    CONSTRAINT wan_line_quality_slots_status_check CHECK ((status = ANY (ARRAY['up'::text, 'down'::text, 'unknown'::text])))
);


--
-- Name: wan_line_sla_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_line_sla_snapshots (
    id text NOT NULL,
    tenant_id text NOT NULL,
    link_id text NOT NULL,
    window_key text NOT NULL,
    window_start timestamp with time zone NOT NULL,
    window_end timestamp with time zone NOT NULL,
    configuration_version integer DEFAULT 1 NOT NULL,
    policy_version integer DEFAULT 0 NOT NULL,
    algorithm_version text DEFAULT 'wan-sla-v1'::text NOT NULL,
    status text NOT NULL,
    reason_code text DEFAULT ''::text NOT NULL,
    reason text DEFAULT ''::text NOT NULL,
    observed_availability numeric,
    lower_bound numeric,
    upper_bound numeric,
    coverage_percent numeric,
    eligible_seconds bigint DEFAULT 0 NOT NULL,
    up_seconds bigint DEFAULT 0 NOT NULL,
    down_seconds bigint DEFAULT 0 NOT NULL,
    unknown_seconds bigint DEFAULT 0 NOT NULL,
    slot_count integer DEFAULT 0 NOT NULL,
    up_slot_count integer DEFAULT 0 NOT NULL,
    down_slot_count integer DEFAULT 0 NOT NULL,
    unknown_slot_count integer DEFAULT 0 NOT NULL,
    slot_stats jsonb DEFAULT '{}'::jsonb NOT NULL,
    evidence jsonb DEFAULT '{}'::jsonb NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    updated_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL
);


--
-- Name: wan_link_contract_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_contract_history (
    id text NOT NULL,
    link_id text NOT NULL,
    tenant_id text NOT NULL,
    configuration_version integer NOT NULL,
    contracted_download_bps bigint NOT NULL,
    contracted_upload_bps bigint NOT NULL,
    provider text DEFAULT ''::text NOT NULL,
    circuit_number text DEFAULT ''::text NOT NULL,
    effective_at timestamp with time zone NOT NULL,
    changed_by text DEFAULT ''::text NOT NULL,
    snapshot jsonb DEFAULT '{}'::jsonb NOT NULL
);


--
-- Name: wan_link_current_status; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_current_status (
    link_id text NOT NULL,
    sampled_at timestamp with time zone,
    download_bps bigint,
    upload_bps bigint,
    download_util_pct numeric(7,3),
    upload_util_pct numeric(7,3),
    admin_status text DEFAULT 'unknown'::text,
    oper_status text DEFAULT 'unknown'::text,
    collection_status text DEFAULT 'unknown'::text,
    health_status text DEFAULT 'unknown'::text NOT NULL,
    active_alert_count integer DEFAULT 0 NOT NULL,
    last_success_at timestamp with time zone,
    consecutive_down_count integer DEFAULT 0 NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: wan_link_endpoint_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_endpoint_history (
    id text NOT NULL,
    link_id text NOT NULL,
    tenant_id text NOT NULL,
    side text NOT NULL,
    endpoint_version integer NOT NULL,
    endpoint_type text NOT NULL,
    site_id text DEFAULT ''::text NOT NULL,
    device_id text,
    interface_id text,
    if_index integer,
    site_name text DEFAULT ''::text NOT NULL,
    endpoint_name text DEFAULT ''::text NOT NULL,
    counter_orientation text DEFAULT 'normal'::text NOT NULL,
    measurement_scope text DEFAULT 'shared_interface'::text NOT NULL,
    valid_from timestamp with time zone NOT NULL,
    valid_to timestamp with time zone,
    changed_by text DEFAULT ''::text NOT NULL,
    snapshot jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    CONSTRAINT ck_wan_endpoint_history_validity CHECK (((valid_to IS NULL) OR (valid_to >= valid_from))),
    CONSTRAINT wan_link_endpoint_history_endpoint_type_check CHECK ((endpoint_type = ANY (ARRAY['managed'::text, 'unmanaged'::text]))),
    CONSTRAINT wan_link_endpoint_history_side_check CHECK ((side = ANY (ARRAY['A'::text, 'Z'::text])))
);


--
-- Name: wan_link_endpoints; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_endpoints (
    id text NOT NULL,
    link_id text NOT NULL,
    side text NOT NULL,
    endpoint_type text NOT NULL,
    tenant_id text NOT NULL,
    site_id text DEFAULT ''::text NOT NULL,
    device_id text,
    interface_id text,
    if_index integer,
    site_name text DEFAULT ''::text NOT NULL,
    endpoint_name text DEFAULT ''::text NOT NULL,
    counter_orientation text DEFAULT 'normal'::text NOT NULL,
    measurement_scope text DEFAULT 'shared_interface'::text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    binding_version integer DEFAULT 1 NOT NULL,
    CONSTRAINT ck_wan_link_endpoint_managed_identity CHECK (((endpoint_type = 'unmanaged'::text) OR ((device_id IS NOT NULL) AND (interface_id IS NOT NULL) AND (if_index IS NOT NULL)))),
    CONSTRAINT ck_wan_link_endpoint_orientation CHECK ((counter_orientation = ANY (ARRAY['normal'::text, 'reversed'::text]))),
    CONSTRAINT ck_wan_link_endpoint_scope CHECK ((measurement_scope = ANY (ARRAY['dedicated'::text, 'shared_interface'::text]))),
    CONSTRAINT ck_wan_link_endpoint_side CHECK ((side = ANY (ARRAY['A'::text, 'Z'::text]))),
    CONSTRAINT ck_wan_link_endpoint_type CHECK ((endpoint_type = ANY (ARRAY['managed'::text, 'unmanaged'::text])))
);


--
-- Name: wan_link_group_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_group_members (
    group_id text NOT NULL,
    link_id text NOT NULL,
    role text DEFAULT 'primary'::text NOT NULL,
    priority integer DEFAULT 100 NOT NULL,
    weight integer DEFAULT 1 NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: wan_link_groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_groups (
    id text NOT NULL,
    group_name text NOT NULL,
    mode text DEFAULT 'primary_backup'::text NOT NULL,
    site_id text DEFAULT ''::text,
    provider text DEFAULT ''::text,
    enabled boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: wan_link_samples_1h; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_samples_1h (
    link_id text NOT NULL,
    bucket_start timestamp with time zone NOT NULL,
    sample_count integer DEFAULT 0 NOT NULL,
    coverage_pct numeric(6,2),
    avg_download_bps bigint,
    avg_upload_bps bigint,
    max_download_bps bigint,
    max_upload_bps bigint,
    p95_download_bps bigint,
    p95_upload_bps bigint,
    avg_download_util_pct numeric(7,3),
    avg_upload_util_pct numeric(7,3),
    max_download_util_pct numeric(7,3),
    max_upload_util_pct numeric(7,3),
    in_error_total bigint,
    out_error_total bigint,
    in_discard_total bigint,
    out_discard_total bigint,
    quality_flags jsonb DEFAULT '{}'::jsonb NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    p95_download_util_pct numeric(7,3),
    p95_upload_util_pct numeric(7,3),
    valid_sample_count bigint DEFAULT 0 NOT NULL,
    high_70_minutes bigint DEFAULT 0 NOT NULL,
    high_85_minutes bigint DEFAULT 0 NOT NULL,
    high_95_minutes bigint DEFAULT 0 NOT NULL,
    avg_in_error_rate numeric(20,6),
    avg_out_error_rate numeric(20,6),
    avg_in_discard_rate numeric(20,6),
    avg_out_discard_rate numeric(20,6)
);


--
-- Name: wan_link_samples_1m; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_samples_1m (
    id text NOT NULL,
    link_id text NOT NULL,
    sampled_at timestamp with time zone NOT NULL,
    in_octets numeric(20,0),
    out_octets numeric(20,0),
    download_bps bigint,
    upload_bps bigint,
    download_util_pct numeric(7,3),
    upload_util_pct numeric(7,3),
    in_error_delta bigint,
    out_error_delta bigint,
    in_discard_delta bigint,
    out_discard_delta bigint,
    admin_status text DEFAULT 'unknown'::text,
    oper_status text DEFAULT 'unknown'::text,
    collection_status text DEFAULT 'success'::text NOT NULL,
    quality_flags jsonb DEFAULT '{}'::jsonb NOT NULL,
    collection_latency_ms integer,
    created_at timestamp with time zone NOT NULL,
    in_octets_hc numeric(20,0),
    out_octets_hc numeric(20,0),
    in_octets_32 bigint,
    out_octets_32 bigint,
    counter_width integer,
    counter_source text DEFAULT 'unknown'::text,
    counter_quality text DEFAULT 'unknown'::text,
    device_uptime_cs bigint,
    in_errors bigint,
    out_errors bigint,
    in_discards bigint,
    out_discards bigint,
    in_error_rate numeric(20,6),
    out_error_rate numeric(20,6),
    in_discard_rate numeric(20,6),
    out_discard_rate numeric(20,6)
);


--
-- Name: wan_link_samples_1m_partitioned; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_samples_1m_partitioned (
    id text NOT NULL,
    link_id text NOT NULL,
    sampled_at timestamp with time zone NOT NULL,
    in_octets numeric(20,0),
    out_octets numeric(20,0),
    download_bps bigint,
    upload_bps bigint,
    download_util_pct numeric(7,3),
    upload_util_pct numeric(7,3),
    in_error_delta bigint,
    out_error_delta bigint,
    in_discard_delta bigint,
    out_discard_delta bigint,
    admin_status text,
    oper_status text,
    collection_status text NOT NULL,
    quality_flags jsonb DEFAULT '{}'::jsonb NOT NULL,
    collection_latency_ms integer,
    created_at timestamp with time zone NOT NULL,
    in_octets_hc numeric(20,0),
    out_octets_hc numeric(20,0),
    in_octets_32 bigint,
    out_octets_32 bigint,
    counter_width integer,
    counter_source text,
    counter_quality text,
    device_uptime_cs bigint,
    in_errors bigint,
    out_errors bigint,
    in_discards bigint,
    out_discards bigint,
    in_error_rate numeric(20,6),
    out_error_rate numeric(20,6),
    in_discard_rate numeric(20,6),
    out_discard_rate numeric(20,6)
)
PARTITION BY RANGE (sampled_at);


--
-- Name: wan_link_samples_1m_202610; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_samples_1m_202610 (
    id text CONSTRAINT wan_link_samples_1m_partitioned_id_not_null NOT NULL,
    link_id text CONSTRAINT wan_link_samples_1m_partitioned_link_id_not_null NOT NULL,
    sampled_at timestamp with time zone CONSTRAINT wan_link_samples_1m_partitioned_sampled_at_not_null NOT NULL,
    in_octets numeric(20,0),
    out_octets numeric(20,0),
    download_bps bigint,
    upload_bps bigint,
    download_util_pct numeric(7,3),
    upload_util_pct numeric(7,3),
    in_error_delta bigint,
    out_error_delta bigint,
    in_discard_delta bigint,
    out_discard_delta bigint,
    admin_status text,
    oper_status text,
    collection_status text CONSTRAINT wan_link_samples_1m_partitioned_collection_status_not_null NOT NULL,
    quality_flags jsonb DEFAULT '{}'::jsonb CONSTRAINT wan_link_samples_1m_partitioned_quality_flags_not_null NOT NULL,
    collection_latency_ms integer,
    created_at timestamp with time zone CONSTRAINT wan_link_samples_1m_partitioned_created_at_not_null NOT NULL,
    in_octets_hc numeric(20,0),
    out_octets_hc numeric(20,0),
    in_octets_32 bigint,
    out_octets_32 bigint,
    counter_width integer,
    counter_source text,
    counter_quality text,
    device_uptime_cs bigint,
    in_errors bigint,
    out_errors bigint,
    in_discards bigint,
    out_discards bigint,
    in_error_rate numeric(20,6),
    out_error_rate numeric(20,6),
    in_discard_rate numeric(20,6),
    out_discard_rate numeric(20,6)
);


--
-- Name: wan_link_samples_1m_202611; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_samples_1m_202611 (
    id text CONSTRAINT wan_link_samples_1m_partitioned_id_not_null NOT NULL,
    link_id text CONSTRAINT wan_link_samples_1m_partitioned_link_id_not_null NOT NULL,
    sampled_at timestamp with time zone CONSTRAINT wan_link_samples_1m_partitioned_sampled_at_not_null NOT NULL,
    in_octets numeric(20,0),
    out_octets numeric(20,0),
    download_bps bigint,
    upload_bps bigint,
    download_util_pct numeric(7,3),
    upload_util_pct numeric(7,3),
    in_error_delta bigint,
    out_error_delta bigint,
    in_discard_delta bigint,
    out_discard_delta bigint,
    admin_status text,
    oper_status text,
    collection_status text CONSTRAINT wan_link_samples_1m_partitioned_collection_status_not_null NOT NULL,
    quality_flags jsonb DEFAULT '{}'::jsonb CONSTRAINT wan_link_samples_1m_partitioned_quality_flags_not_null NOT NULL,
    collection_latency_ms integer,
    created_at timestamp with time zone CONSTRAINT wan_link_samples_1m_partitioned_created_at_not_null NOT NULL,
    in_octets_hc numeric(20,0),
    out_octets_hc numeric(20,0),
    in_octets_32 bigint,
    out_octets_32 bigint,
    counter_width integer,
    counter_source text,
    counter_quality text,
    device_uptime_cs bigint,
    in_errors bigint,
    out_errors bigint,
    in_discards bigint,
    out_discards bigint,
    in_error_rate numeric(20,6),
    out_error_rate numeric(20,6),
    in_discard_rate numeric(20,6),
    out_discard_rate numeric(20,6)
);


--
-- Name: wan_link_samples_1m_202612; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_samples_1m_202612 (
    id text CONSTRAINT wan_link_samples_1m_partitioned_id_not_null NOT NULL,
    link_id text CONSTRAINT wan_link_samples_1m_partitioned_link_id_not_null NOT NULL,
    sampled_at timestamp with time zone CONSTRAINT wan_link_samples_1m_partitioned_sampled_at_not_null NOT NULL,
    in_octets numeric(20,0),
    out_octets numeric(20,0),
    download_bps bigint,
    upload_bps bigint,
    download_util_pct numeric(7,3),
    upload_util_pct numeric(7,3),
    in_error_delta bigint,
    out_error_delta bigint,
    in_discard_delta bigint,
    out_discard_delta bigint,
    admin_status text,
    oper_status text,
    collection_status text CONSTRAINT wan_link_samples_1m_partitioned_collection_status_not_null NOT NULL,
    quality_flags jsonb DEFAULT '{}'::jsonb CONSTRAINT wan_link_samples_1m_partitioned_quality_flags_not_null NOT NULL,
    collection_latency_ms integer,
    created_at timestamp with time zone CONSTRAINT wan_link_samples_1m_partitioned_created_at_not_null NOT NULL,
    in_octets_hc numeric(20,0),
    out_octets_hc numeric(20,0),
    in_octets_32 bigint,
    out_octets_32 bigint,
    counter_width integer,
    counter_source text,
    counter_quality text,
    device_uptime_cs bigint,
    in_errors bigint,
    out_errors bigint,
    in_discards bigint,
    out_discards bigint,
    in_error_rate numeric(20,6),
    out_error_rate numeric(20,6),
    in_discard_rate numeric(20,6),
    out_discard_rate numeric(20,6)
);


--
-- Name: wan_link_samples_1m_202701; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_samples_1m_202701 (
    id text CONSTRAINT wan_link_samples_1m_partitioned_id_not_null NOT NULL,
    link_id text CONSTRAINT wan_link_samples_1m_partitioned_link_id_not_null NOT NULL,
    sampled_at timestamp with time zone CONSTRAINT wan_link_samples_1m_partitioned_sampled_at_not_null NOT NULL,
    in_octets numeric(20,0),
    out_octets numeric(20,0),
    download_bps bigint,
    upload_bps bigint,
    download_util_pct numeric(7,3),
    upload_util_pct numeric(7,3),
    in_error_delta bigint,
    out_error_delta bigint,
    in_discard_delta bigint,
    out_discard_delta bigint,
    admin_status text,
    oper_status text,
    collection_status text CONSTRAINT wan_link_samples_1m_partitioned_collection_status_not_null NOT NULL,
    quality_flags jsonb DEFAULT '{}'::jsonb CONSTRAINT wan_link_samples_1m_partitioned_quality_flags_not_null NOT NULL,
    collection_latency_ms integer,
    created_at timestamp with time zone CONSTRAINT wan_link_samples_1m_partitioned_created_at_not_null NOT NULL,
    in_octets_hc numeric(20,0),
    out_octets_hc numeric(20,0),
    in_octets_32 bigint,
    out_octets_32 bigint,
    counter_width integer,
    counter_source text,
    counter_quality text,
    device_uptime_cs bigint,
    in_errors bigint,
    out_errors bigint,
    in_discards bigint,
    out_discards bigint,
    in_error_rate numeric(20,6),
    out_error_rate numeric(20,6),
    in_discard_rate numeric(20,6),
    out_discard_rate numeric(20,6)
);


--
-- Name: wan_link_samples_1m_202702; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_samples_1m_202702 (
    id text CONSTRAINT wan_link_samples_1m_partitioned_id_not_null NOT NULL,
    link_id text CONSTRAINT wan_link_samples_1m_partitioned_link_id_not_null NOT NULL,
    sampled_at timestamp with time zone CONSTRAINT wan_link_samples_1m_partitioned_sampled_at_not_null NOT NULL,
    in_octets numeric(20,0),
    out_octets numeric(20,0),
    download_bps bigint,
    upload_bps bigint,
    download_util_pct numeric(7,3),
    upload_util_pct numeric(7,3),
    in_error_delta bigint,
    out_error_delta bigint,
    in_discard_delta bigint,
    out_discard_delta bigint,
    admin_status text,
    oper_status text,
    collection_status text CONSTRAINT wan_link_samples_1m_partitioned_collection_status_not_null NOT NULL,
    quality_flags jsonb DEFAULT '{}'::jsonb CONSTRAINT wan_link_samples_1m_partitioned_quality_flags_not_null NOT NULL,
    collection_latency_ms integer,
    created_at timestamp with time zone CONSTRAINT wan_link_samples_1m_partitioned_created_at_not_null NOT NULL,
    in_octets_hc numeric(20,0),
    out_octets_hc numeric(20,0),
    in_octets_32 bigint,
    out_octets_32 bigint,
    counter_width integer,
    counter_source text,
    counter_quality text,
    device_uptime_cs bigint,
    in_errors bigint,
    out_errors bigint,
    in_discards bigint,
    out_discards bigint,
    in_error_rate numeric(20,6),
    out_error_rate numeric(20,6),
    in_discard_rate numeric(20,6),
    out_discard_rate numeric(20,6)
);


--
-- Name: wan_link_samples_5m; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_samples_5m (
    link_id text NOT NULL,
    bucket_start timestamp with time zone NOT NULL,
    sample_count integer DEFAULT 0 NOT NULL,
    coverage_pct numeric(6,2),
    avg_download_bps bigint,
    avg_upload_bps bigint,
    max_download_bps bigint,
    max_upload_bps bigint,
    p95_download_bps bigint,
    p95_upload_bps bigint,
    avg_download_util_pct numeric(7,3),
    avg_upload_util_pct numeric(7,3),
    max_download_util_pct numeric(7,3),
    max_upload_util_pct numeric(7,3),
    in_error_total bigint,
    out_error_total bigint,
    in_discard_total bigint,
    out_discard_total bigint,
    quality_flags jsonb DEFAULT '{}'::jsonb NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    p95_download_util_pct numeric(7,3),
    p95_upload_util_pct numeric(7,3),
    valid_sample_count bigint DEFAULT 0 NOT NULL,
    high_70_minutes bigint DEFAULT 0 NOT NULL,
    high_85_minutes bigint DEFAULT 0 NOT NULL,
    high_95_minutes bigint DEFAULT 0 NOT NULL,
    avg_in_error_rate numeric(20,6),
    avg_out_error_rate numeric(20,6),
    avg_in_discard_rate numeric(20,6),
    avg_out_discard_rate numeric(20,6)
);


--
-- Name: wan_link_samples_daily; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_samples_daily (
    link_id text NOT NULL,
    bucket_start timestamp with time zone NOT NULL,
    sample_count integer DEFAULT 0 NOT NULL,
    coverage_pct numeric(6,2),
    avg_download_bps bigint,
    avg_upload_bps bigint,
    max_download_bps bigint,
    max_upload_bps bigint,
    p95_download_bps bigint,
    p95_upload_bps bigint,
    avg_download_util_pct numeric(7,3),
    avg_upload_util_pct numeric(7,3),
    max_download_util_pct numeric(7,3),
    max_upload_util_pct numeric(7,3),
    in_error_total bigint,
    out_error_total bigint,
    in_discard_total bigint,
    out_discard_total bigint,
    quality_flags jsonb DEFAULT '{}'::jsonb NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    p95_download_util_pct numeric(7,3),
    p95_upload_util_pct numeric(7,3),
    valid_sample_count bigint DEFAULT 0 NOT NULL,
    high_70_minutes bigint DEFAULT 0 NOT NULL,
    high_85_minutes bigint DEFAULT 0 NOT NULL,
    high_95_minutes bigint DEFAULT 0 NOT NULL,
    avg_in_error_rate numeric(20,6),
    avg_out_error_rate numeric(20,6),
    avg_in_discard_rate numeric(20,6),
    avg_out_discard_rate numeric(20,6)
);


--
-- Name: wan_link_sla_policies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_sla_policies (
    link_id text NOT NULL,
    tenant_id text NOT NULL,
    policy_version integer DEFAULT 1 NOT NULL,
    policy_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    updated_by text DEFAULT ''::text NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: wan_link_sla_policy_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_link_sla_policy_history (
    id text NOT NULL,
    link_id text NOT NULL,
    tenant_id text NOT NULL,
    policy_version integer NOT NULL,
    policy_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    changed_by text DEFAULT ''::text NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: wan_links; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_links (
    id text NOT NULL,
    link_name text NOT NULL,
    site_id text DEFAULT ''::text,
    site_name text DEFAULT ''::text,
    device_id text NOT NULL,
    interface_id text NOT NULL,
    interface_name text NOT NULL,
    if_index integer NOT NULL,
    provider text DEFAULT ''::text,
    circuit_number text DEFAULT ''::text,
    public_ip text DEFAULT ''::text,
    link_type text DEFAULT 'Internet'::text NOT NULL,
    link_role text DEFAULT 'primary'::text NOT NULL,
    direction_mode text DEFAULT 'normal'::text NOT NULL,
    contracted_download_bps bigint NOT NULL,
    contracted_upload_bps bigint NOT NULL,
    collection_interval_sec integer DEFAULT 60 NOT NULL,
    timezone text DEFAULT 'Asia/Shanghai'::text NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    maintenance_window text DEFAULT ''::text,
    notes text DEFAULT ''::text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    tenant_id text DEFAULT 'tenant-default'::text NOT NULL,
    configuration_version integer DEFAULT 1 NOT NULL
);


--
-- Name: wan_maintenance_windows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_maintenance_windows (
    id text NOT NULL,
    site_id text DEFAULT ''::text,
    link_id text DEFAULT ''::text,
    name text NOT NULL,
    starts_at timestamp with time zone NOT NULL,
    ends_at timestamp with time zone NOT NULL,
    timezone text DEFAULT 'Asia/Shanghai'::text NOT NULL,
    reason text DEFAULT ''::text,
    enabled boolean DEFAULT true NOT NULL,
    created_by text DEFAULT ''::text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    device_id text DEFAULT ''::text,
    link_group_id text DEFAULT ''::text,
    recurrence text DEFAULT 'once'::text,
    deleted_at timestamp with time zone
);


--
-- Name: wan_probe_binding_audit; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_probe_binding_audit (
    id text NOT NULL,
    binding_id text NOT NULL,
    action text NOT NULL,
    actor_id text DEFAULT ''::text,
    actor_name text DEFAULT ''::text,
    before_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    after_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: wan_probe_bindings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_probe_bindings (
    id text NOT NULL,
    link_id text NOT NULL,
    target_id text NOT NULL,
    route_mode text DEFAULT 'default'::text NOT NULL,
    source_ip text DEFAULT ''::text,
    priority integer DEFAULT 100 NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    created_by text DEFAULT ''::text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    route_evidence_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    updated_by text DEFAULT ''::text,
    purpose text DEFAULT 'availability'::text NOT NULL
);


--
-- Name: wan_report_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_report_runs (
    id text NOT NULL,
    report_type text NOT NULL,
    period_start timestamp with time zone NOT NULL,
    period_end timestamp with time zone NOT NULL,
    status text DEFAULT 'queued'::text NOT NULL,
    scope_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    result_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    generated_by text DEFAULT ''::text,
    created_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    report_version text DEFAULT 'wan-report-v1'::text,
    data_cutoff_at timestamp with time zone,
    exported_at timestamp with time zone,
    exported_by text DEFAULT ''::text
);


--
-- Name: wan_retention_policies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_retention_policies (
    id text NOT NULL,
    raw_days integer DEFAULT 30 NOT NULL,
    five_min_days integer DEFAULT 180 NOT NULL,
    hourly_days integer DEFAULT 730 NOT NULL,
    daily_days integer DEFAULT 3650 NOT NULL,
    alert_days integer DEFAULT 1095 NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: wan_retention_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.wan_retention_runs (
    id text NOT NULL,
    started_at timestamp with time zone NOT NULL,
    completed_at timestamp with time zone,
    status text NOT NULL,
    policy_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    deleted_json jsonb DEFAULT '{}'::jsonb NOT NULL,
    error_message text DEFAULT ''::text
);


--
-- Name: wan_link_samples_1m_202610; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m_partitioned ATTACH PARTITION public.wan_link_samples_1m_202610 FOR VALUES FROM ('2026-10-01 00:00:00+00') TO ('2026-11-01 00:00:00+00');


--
-- Name: wan_link_samples_1m_202611; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m_partitioned ATTACH PARTITION public.wan_link_samples_1m_202611 FOR VALUES FROM ('2026-11-01 00:00:00+00') TO ('2026-12-01 00:00:00+00');


--
-- Name: wan_link_samples_1m_202612; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m_partitioned ATTACH PARTITION public.wan_link_samples_1m_202612 FOR VALUES FROM ('2026-12-01 00:00:00+00') TO ('2027-01-01 00:00:00+00');


--
-- Name: wan_link_samples_1m_202701; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m_partitioned ATTACH PARTITION public.wan_link_samples_1m_202701 FOR VALUES FROM ('2027-01-01 00:00:00+00') TO ('2027-02-01 00:00:00+00');


--
-- Name: wan_link_samples_1m_202702; Type: TABLE ATTACH; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m_partitioned ATTACH PARTITION public.wan_link_samples_1m_202702 FOR VALUES FROM ('2027-02-01 00:00:00+00') TO ('2027-03-01 00:00:00+00');


--
-- Name: ai_retrieval_shadow_comparison id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_retrieval_shadow_comparison ALTER COLUMN id SET DEFAULT nextval('public.ai_retrieval_shadow_comparison_id_seq'::regclass);


--
-- Name: interface_telemetry_raw id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.interface_telemetry_raw ALTER COLUMN id SET DEFAULT nextval('public.interface_telemetry_raw_id_seq'::regclass);


--
-- Name: mac_change_log id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mac_change_log ALTER COLUMN id SET DEFAULT nextval('public.mac_change_log_id_seq'::regclass);


--
-- Name: password_reset_codes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.password_reset_codes ALTER COLUMN id SET DEFAULT nextval('public.password_reset_codes_id_seq'::regclass);


--
-- Name: path_measurements id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.path_measurements ALTER COLUMN id SET DEFAULT nextval('public.path_measurements_id_seq'::regclass);


--
-- Name: action_definitions action_definitions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.action_definitions
    ADD CONSTRAINT action_definitions_pkey PRIMARY KEY (action_code);


--
-- Name: ai_agent ai_agent_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_agent
    ADD CONSTRAINT ai_agent_code_key UNIQUE (code);


--
-- Name: ai_agent ai_agent_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_agent
    ADD CONSTRAINT ai_agent_pkey PRIMARY KEY (id);


--
-- Name: ai_agent_run ai_agent_run_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_agent_run
    ADD CONSTRAINT ai_agent_run_pkey PRIMARY KEY (id);


--
-- Name: ai_agent_step ai_agent_step_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_agent_step
    ADD CONSTRAINT ai_agent_step_pkey PRIMARY KEY (id);


--
-- Name: ai_attachment_security_events ai_attachment_security_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_attachment_security_events
    ADD CONSTRAINT ai_attachment_security_events_pkey PRIMARY KEY (id);


--
-- Name: ai_conversation_feedback ai_conversation_feedback_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_conversation_feedback
    ADD CONSTRAINT ai_conversation_feedback_pkey PRIMARY KEY (id);


--
-- Name: ai_conversation_feedback ai_conversation_feedback_tenant_id_conversation_id_message__key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_conversation_feedback
    ADD CONSTRAINT ai_conversation_feedback_tenant_id_conversation_id_message__key UNIQUE (tenant_id, conversation_id, message_id, user_id_opaque);


--
-- Name: ai_conversations ai_conversations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_conversations
    ADD CONSTRAINT ai_conversations_pkey PRIMARY KEY (id);


--
-- Name: ai_diagnostic_cases ai_diagnostic_cases_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_diagnostic_cases
    ADD CONSTRAINT ai_diagnostic_cases_pkey PRIMARY KEY (id);


--
-- Name: ai_diagnostic_runs ai_diagnostic_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_diagnostic_runs
    ADD CONSTRAINT ai_diagnostic_runs_pkey PRIMARY KEY (id);


--
-- Name: ai_diagnostic_runs ai_diagnostic_runs_tenant_id_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_diagnostic_runs
    ADD CONSTRAINT ai_diagnostic_runs_tenant_id_id_key UNIQUE (tenant_id, id);


--
-- Name: ai_diagnostic_steps ai_diagnostic_steps_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_diagnostic_steps
    ADD CONSTRAINT ai_diagnostic_steps_pkey PRIMARY KEY (id);


--
-- Name: ai_diagnostic_steps ai_diagnostic_steps_run_id_step_no_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_diagnostic_steps
    ADD CONSTRAINT ai_diagnostic_steps_run_id_step_no_key UNIQUE (run_id, step_no);


--
-- Name: ai_document_chunk ai_document_chunk_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_document_chunk
    ADD CONSTRAINT ai_document_chunk_pkey PRIMARY KEY (id);


--
-- Name: ai_document ai_document_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_document
    ADD CONSTRAINT ai_document_pkey PRIMARY KEY (id);


--
-- Name: ai_document_revision ai_document_revision_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_document_revision
    ADD CONSTRAINT ai_document_revision_pkey PRIMARY KEY (id);


--
-- Name: ai_document_revision ai_document_revision_tenant_id_document_id_revision_no_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_document_revision
    ADD CONSTRAINT ai_document_revision_tenant_id_document_id_revision_no_key UNIQUE (tenant_id, document_id, revision_no);


--
-- Name: ai_document_revision ai_document_revision_tenant_id_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_document_revision
    ADD CONSTRAINT ai_document_revision_tenant_id_id_key UNIQUE (tenant_id, id);


--
-- Name: ai_evidence ai_evidence_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_evidence
    ADD CONSTRAINT ai_evidence_pkey PRIMARY KEY (id);


--
-- Name: ai_experiment_case_result ai_experiment_case_result_experiment_run_id_case_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_experiment_case_result
    ADD CONSTRAINT ai_experiment_case_result_experiment_run_id_case_id_key UNIQUE (experiment_run_id, case_id);


--
-- Name: ai_experiment_case_result ai_experiment_case_result_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_experiment_case_result
    ADD CONSTRAINT ai_experiment_case_result_pkey PRIMARY KEY (id);


--
-- Name: ai_experiment_run ai_experiment_run_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_experiment_run
    ADD CONSTRAINT ai_experiment_run_pkey PRIMARY KEY (id);


--
-- Name: ai_kill_switch ai_kill_switch_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_kill_switch
    ADD CONSTRAINT ai_kill_switch_pkey PRIMARY KEY (id);


--
-- Name: ai_knowledge_base ai_knowledge_base_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_knowledge_base
    ADD CONSTRAINT ai_knowledge_base_pkey PRIMARY KEY (id);


--
-- Name: ai_knowledge_directory ai_knowledge_directory_knowledge_base_id_tenant_id_path_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_knowledge_directory
    ADD CONSTRAINT ai_knowledge_directory_knowledge_base_id_tenant_id_path_key UNIQUE (knowledge_base_id, tenant_id, path);


--
-- Name: ai_knowledge_directory ai_knowledge_directory_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_knowledge_directory
    ADD CONSTRAINT ai_knowledge_directory_pkey PRIMARY KEY (id);


--
-- Name: ai_knowledge_directory_state ai_knowledge_directory_state_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_knowledge_directory_state
    ADD CONSTRAINT ai_knowledge_directory_state_pkey PRIMARY KEY (knowledge_base_id, tenant_id);


--
-- Name: ai_knowledge_document_action ai_knowledge_document_action_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_knowledge_document_action
    ADD CONSTRAINT ai_knowledge_document_action_pkey PRIMARY KEY (id);


--
-- Name: ai_knowledge_reindex_job ai_knowledge_reindex_job_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_knowledge_reindex_job
    ADD CONSTRAINT ai_knowledge_reindex_job_pkey PRIMARY KEY (id);


--
-- Name: ai_messages ai_messages_conversation_id_sequence_no_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_messages
    ADD CONSTRAINT ai_messages_conversation_id_sequence_no_key UNIQUE (conversation_id, sequence_no);


--
-- Name: ai_messages ai_messages_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_messages
    ADD CONSTRAINT ai_messages_pkey PRIMARY KEY (id);


--
-- Name: ai_model_acl ai_model_acl_model_id_tenant_id_subject_type_subject_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_model_acl
    ADD CONSTRAINT ai_model_acl_model_id_tenant_id_subject_type_subject_id_key UNIQUE (model_id, tenant_id, subject_type, subject_id);


--
-- Name: ai_model_acl ai_model_acl_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_model_acl
    ADD CONSTRAINT ai_model_acl_pkey PRIMARY KEY (id);


--
-- Name: ai_model_capabilities ai_model_capabilities_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_model_capabilities
    ADD CONSTRAINT ai_model_capabilities_pkey PRIMARY KEY (model_code);


--
-- Name: ai_model_health_check ai_model_health_check_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_model_health_check
    ADD CONSTRAINT ai_model_health_check_pkey PRIMARY KEY (id);


--
-- Name: ai_model ai_model_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_model
    ADD CONSTRAINT ai_model_pkey PRIMARY KEY (id);


--
-- Name: ai_model_route ai_model_route_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_model_route
    ADD CONSTRAINT ai_model_route_pkey PRIMARY KEY (id);


--
-- Name: ai_model_route ai_model_route_scene_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_model_route
    ADD CONSTRAINT ai_model_route_scene_key UNIQUE (scene);


--
-- Name: ai_outbound_audits ai_outbound_audits_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_outbound_audits
    ADD CONSTRAINT ai_outbound_audits_pkey PRIMARY KEY (id);


--
-- Name: ai_prompt ai_prompt_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_prompt
    ADD CONSTRAINT ai_prompt_code_key UNIQUE (code);


--
-- Name: ai_prompt ai_prompt_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_prompt
    ADD CONSTRAINT ai_prompt_pkey PRIMARY KEY (id);


--
-- Name: ai_prompt_version ai_prompt_version_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_prompt_version
    ADD CONSTRAINT ai_prompt_version_pkey PRIMARY KEY (id);


--
-- Name: ai_provider_key_audit ai_provider_key_audit_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_provider_key_audit
    ADD CONSTRAINT ai_provider_key_audit_pkey PRIMARY KEY (id);


--
-- Name: ai_provider_key_rotation ai_provider_key_rotation_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_provider_key_rotation
    ADD CONSTRAINT ai_provider_key_rotation_pkey PRIMARY KEY (id);


--
-- Name: ai_provider_key_rotation ai_provider_key_rotation_provider_id_key_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_provider_key_rotation
    ADD CONSTRAINT ai_provider_key_rotation_provider_id_key_version_key UNIQUE (provider_id, key_version);


--
-- Name: ai_provider ai_provider_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_provider
    ADD CONSTRAINT ai_provider_pkey PRIMARY KEY (id);


--
-- Name: ai_provider_security_controls ai_provider_security_controls_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_provider_security_controls
    ADD CONSTRAINT ai_provider_security_controls_pkey PRIMARY KEY (id);


--
-- Name: ai_provider_security_controls ai_provider_security_controls_tenant_id_provider_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_provider_security_controls
    ADD CONSTRAINT ai_provider_security_controls_tenant_id_provider_id_key UNIQUE (tenant_id, provider_id);


--
-- Name: ai_request_log ai_request_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_request_log
    ADD CONSTRAINT ai_request_log_pkey PRIMARY KEY (id);


--
-- Name: ai_retrieval_shadow_comparison ai_retrieval_shadow_comparison_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_retrieval_shadow_comparison
    ADD CONSTRAINT ai_retrieval_shadow_comparison_pkey PRIMARY KEY (id);


--
-- Name: ai_runtime_rollout ai_runtime_rollout_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_runtime_rollout
    ADD CONSTRAINT ai_runtime_rollout_pkey PRIMARY KEY (id);


--
-- Name: ai_runtime_rollout ai_runtime_rollout_tenant_id_component_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_runtime_rollout
    ADD CONSTRAINT ai_runtime_rollout_tenant_id_component_key UNIQUE (tenant_id, component);


--
-- Name: ai_security_events ai_security_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_security_events
    ADD CONSTRAINT ai_security_events_pkey PRIMARY KEY (id);


--
-- Name: ai_security_incidents ai_security_incidents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_security_incidents
    ADD CONSTRAINT ai_security_incidents_pkey PRIMARY KEY (id);


--
-- Name: ai_security_policies ai_security_policies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_security_policies
    ADD CONSTRAINT ai_security_policies_pkey PRIMARY KEY (id);


--
-- Name: ai_security_policies ai_security_policies_tenant_id_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_security_policies
    ADD CONSTRAINT ai_security_policies_tenant_id_version_key UNIQUE (tenant_id, version);


--
-- Name: ai_security_scope_policies ai_security_scope_policies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_security_scope_policies
    ADD CONSTRAINT ai_security_scope_policies_pkey PRIMARY KEY (id);


--
-- Name: ai_security_scope_policies ai_security_scope_policies_tenant_id_scope_type_scope_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_security_scope_policies
    ADD CONSTRAINT ai_security_scope_policies_tenant_id_scope_type_scope_id_key UNIQUE (tenant_id, scope_type, scope_id);


--
-- Name: ai_shadow_observation ai_shadow_observation_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_shadow_observation
    ADD CONSTRAINT ai_shadow_observation_pkey PRIMARY KEY (id);


--
-- Name: ai_tasks ai_tasks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_tasks
    ADD CONSTRAINT ai_tasks_pkey PRIMARY KEY (id);


--
-- Name: ai_tenant_security_controls ai_tenant_security_controls_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_tenant_security_controls
    ADD CONSTRAINT ai_tenant_security_controls_pkey PRIMARY KEY (id);


--
-- Name: ai_tenant_security_controls ai_tenant_security_controls_tenant_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_tenant_security_controls
    ADD CONSTRAINT ai_tenant_security_controls_tenant_id_key UNIQUE (tenant_id);


--
-- Name: ai_tool_calls ai_tool_calls_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_tool_calls
    ADD CONSTRAINT ai_tool_calls_pkey PRIMARY KEY (id);


--
-- Name: ai_tool ai_tool_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_tool
    ADD CONSTRAINT ai_tool_name_key UNIQUE (name);


--
-- Name: ai_tool ai_tool_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_tool
    ADD CONSTRAINT ai_tool_pkey PRIMARY KEY (id);


--
-- Name: ai_uat_case_signoff_events ai_uat_case_signoff_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_uat_case_signoff_events
    ADD CONSTRAINT ai_uat_case_signoff_events_pkey PRIMARY KEY (id);


--
-- Name: ai_uat_case_signoffs ai_uat_case_signoffs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_uat_case_signoffs
    ADD CONSTRAINT ai_uat_case_signoffs_pkey PRIMARY KEY (id);


--
-- Name: ai_uat_case_signoffs ai_uat_case_signoffs_tenant_id_campaign_id_case_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_uat_case_signoffs
    ADD CONSTRAINT ai_uat_case_signoffs_tenant_id_campaign_id_case_id_key UNIQUE (tenant_id, campaign_id, case_id);


--
-- Name: ai_usage_daily ai_usage_daily_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_usage_daily
    ADD CONSTRAINT ai_usage_daily_pkey PRIMARY KEY (id);


--
-- Name: ai_user_model_preference ai_user_model_preference_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_user_model_preference
    ADD CONSTRAINT ai_user_model_preference_pkey PRIMARY KEY (id);


--
-- Name: ai_user_model_preference ai_user_model_preference_tenant_id_user_id_opaque_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_user_model_preference
    ADD CONSTRAINT ai_user_model_preference_tenant_id_user_id_opaque_key UNIQUE (tenant_id, user_id_opaque);


--
-- Name: alarms alarms_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alarms
    ADD CONSTRAINT alarms_pkey PRIMARY KEY (id);


--
-- Name: alert_activity alert_activity_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_activity
    ADD CONSTRAINT alert_activity_pkey PRIMARY KEY (id);


--
-- Name: alert_correlations alert_correlations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_correlations
    ADD CONSTRAINT alert_correlations_pkey PRIMARY KEY (id);


--
-- Name: alert_delivery_attempts alert_delivery_attempts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_delivery_attempts
    ADD CONSTRAINT alert_delivery_attempts_pkey PRIMARY KEY (id);


--
-- Name: alert_delivery_outbox alert_delivery_outbox_delivery_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_delivery_outbox
    ADD CONSTRAINT alert_delivery_outbox_delivery_key_key UNIQUE (delivery_key);


--
-- Name: alert_delivery_outbox alert_delivery_outbox_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_delivery_outbox
    ADD CONSTRAINT alert_delivery_outbox_pkey PRIMARY KEY (id);


--
-- Name: alert_dry_runs alert_dry_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_dry_runs
    ADD CONSTRAINT alert_dry_runs_pkey PRIMARY KEY (id);


--
-- Name: alert_events alert_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_events
    ADD CONSTRAINT alert_events_pkey PRIMARY KEY (id);


--
-- Name: alert_maintenance_windows alert_maintenance_windows_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_maintenance_windows
    ADD CONSTRAINT alert_maintenance_windows_pkey PRIMARY KEY (id);


--
-- Name: alert_rule_history alert_rule_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_rule_history
    ADD CONSTRAINT alert_rule_history_pkey PRIMARY KEY (id);


--
-- Name: alert_rule_settings alert_rule_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_rule_settings
    ADD CONSTRAINT alert_rule_settings_pkey PRIMARY KEY (id);


--
-- Name: alert_rule_states alert_rule_states_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_rule_states
    ADD CONSTRAINT alert_rule_states_pkey PRIMARY KEY (id);


--
-- Name: alert_rule_states alert_rule_states_rule_id_target_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_rule_states
    ADD CONSTRAINT alert_rule_states_rule_id_target_key_key UNIQUE (rule_id, target_key);


--
-- Name: alert_rule_versions alert_rule_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_rule_versions
    ADD CONSTRAINT alert_rule_versions_pkey PRIMARY KEY (id);


--
-- Name: alert_rule_versions alert_rule_versions_rule_id_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_rule_versions
    ADD CONSTRAINT alert_rule_versions_rule_id_version_key UNIQUE (rule_id, version);


--
-- Name: alert_rules alert_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_rules
    ADD CONSTRAINT alert_rules_pkey PRIMARY KEY (id);


--
-- Name: alert_silences alert_silences_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_silences
    ADD CONSTRAINT alert_silences_pkey PRIMARY KEY (id);


--
-- Name: alert_storms alert_storms_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_storms
    ADD CONSTRAINT alert_storms_pkey PRIMARY KEY (id);


--
-- Name: arp_cache arp_cache_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.arp_cache
    ADD CONSTRAINT arp_cache_pkey PRIMARY KEY (target_ip);


--
-- Name: arp_table arp_table_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.arp_table
    ADD CONSTRAINT arp_table_pkey PRIMARY KEY (id);


--
-- Name: asset_chassis_members asset_chassis_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_chassis_members
    ADD CONSTRAINT asset_chassis_members_pkey PRIMARY KEY (asset_id, entity_index);


--
-- Name: asset_remote_desktop_profiles asset_remote_desktop_profiles_asset_protocol_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_remote_desktop_profiles
    ADD CONSTRAINT asset_remote_desktop_profiles_asset_protocol_key UNIQUE (asset_id, protocol);


--
-- Name: asset_remote_desktop_profiles asset_remote_desktop_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_remote_desktop_profiles
    ADD CONSTRAINT asset_remote_desktop_profiles_pkey PRIMARY KEY (id);


--
-- Name: asset_stack_members asset_stack_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_stack_members
    ADD CONSTRAINT asset_stack_members_pkey PRIMARY KEY (id);


--
-- Name: asset_web_access_profiles asset_web_access_profiles_asset_id_scheme_port_path_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_web_access_profiles
    ADD CONSTRAINT asset_web_access_profiles_asset_id_scheme_port_path_key UNIQUE (asset_id, scheme, port, path);


--
-- Name: asset_web_access_profiles asset_web_access_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_web_access_profiles
    ADD CONSTRAINT asset_web_access_profiles_pkey PRIMARY KEY (id);


--
-- Name: audit_events audit_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_events
    ADD CONSTRAINT audit_events_pkey PRIMARY KEY (id);


--
-- Name: bgp_route_table bgp_route_table_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.bgp_route_table
    ADD CONSTRAINT bgp_route_table_pkey PRIMARY KEY (id);


--
-- Name: capacity_snapshots capacity_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.capacity_snapshots
    ADD CONSTRAINT capacity_snapshots_pkey PRIMARY KEY (id);


--
-- Name: change_order_bookmarks change_order_bookmarks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.change_order_bookmarks
    ADD CONSTRAINT change_order_bookmarks_pkey PRIMARY KEY (id);


--
-- Name: change_order_bookmarks change_order_bookmarks_user_id_order_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.change_order_bookmarks
    ADD CONSTRAINT change_order_bookmarks_user_id_order_id_key UNIQUE (user_id, order_id);


--
-- Name: change_order_control_sheet_attachments change_order_control_sheet_attachments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.change_order_control_sheet_attachments
    ADD CONSTRAINT change_order_control_sheet_attachments_pkey PRIMARY KEY (id);


--
-- Name: change_order_templates change_order_templates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.change_order_templates
    ADD CONSTRAINT change_order_templates_pkey PRIMARY KEY (id);


--
-- Name: change_orders change_orders_order_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.change_orders
    ADD CONSTRAINT change_orders_order_number_key UNIQUE (order_number);


--
-- Name: change_orders change_orders_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.change_orders
    ADD CONSTRAINT change_orders_pkey PRIMARY KEY (id);


--
-- Name: platform_releases ck_platform_releases_status; Type: CHECK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE public.platform_releases
    ADD CONSTRAINT ck_platform_releases_status CHECK ((status = ANY (ARRAY['DRAFT'::text, 'IN_REVIEW'::text, 'APPROVED'::text, 'PUBLISHED'::text, 'DEPRECATED'::text]))) NOT VALID;


--
-- Name: cmdb_collection_snapshots cmdb_collection_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cmdb_collection_snapshots
    ADD CONSTRAINT cmdb_collection_snapshots_pkey PRIMARY KEY (device_id, domain);


--
-- Name: cmdb_device_interface_observations cmdb_device_interface_observations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cmdb_device_interface_observations
    ADD CONSTRAINT cmdb_device_interface_observations_pkey PRIMARY KEY (device_id, normalized_interface_name);


--
-- Name: cmdb_device_vlan_observations cmdb_device_vlan_observations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cmdb_device_vlan_observations
    ADD CONSTRAINT cmdb_device_vlan_observations_pkey PRIMARY KEY (device_id, vlan_id);


--
-- Name: cmdb_device_vlan_port_observations cmdb_device_vlan_port_observations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cmdb_device_vlan_port_observations
    ADD CONSTRAINT cmdb_device_vlan_port_observations_pkey PRIMARY KEY (device_id, vlan_id, normalized_interface_name);


--
-- Name: cmdb_read_versions cmdb_read_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cmdb_read_versions
    ADD CONSTRAINT cmdb_read_versions_pkey PRIMARY KEY (domain, scope_key);


--
-- Name: collector_sweep_state collector_sweep_state_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collector_sweep_state
    ADD CONSTRAINT collector_sweep_state_pkey PRIMARY KEY (collector);


--
-- Name: collector_task_queue collector_task_queue_collector_device_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collector_task_queue
    ADD CONSTRAINT collector_task_queue_collector_device_id_key UNIQUE (collector, device_id);


--
-- Name: collector_task_queue collector_task_queue_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collector_task_queue
    ADD CONSTRAINT collector_task_queue_pkey PRIMARY KEY (id);


--
-- Name: collector_worker_slots collector_worker_slots_collector_task_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collector_worker_slots
    ADD CONSTRAINT collector_worker_slots_collector_task_id_key UNIQUE (collector, task_id);


--
-- Name: collector_worker_slots collector_worker_slots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collector_worker_slots
    ADD CONSTRAINT collector_worker_slots_pkey PRIMARY KEY (collector, slot_id);


--
-- Name: compliance_findings compliance_findings_fingerprint_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compliance_findings
    ADD CONSTRAINT compliance_findings_fingerprint_key UNIQUE (fingerprint);


--
-- Name: compliance_findings compliance_findings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compliance_findings
    ADD CONSTRAINT compliance_findings_pkey PRIMARY KEY (id);


--
-- Name: compliance_rules compliance_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compliance_rules
    ADD CONSTRAINT compliance_rules_pkey PRIMARY KEY (id);


--
-- Name: compliance_runs compliance_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compliance_runs
    ADD CONSTRAINT compliance_runs_pkey PRIMARY KEY (id);


--
-- Name: config_approval_mfa_limits config_approval_mfa_limits_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_approval_mfa_limits
    ADD CONSTRAINT config_approval_mfa_limits_pkey PRIMARY KEY (approver_id);


--
-- Name: config_approval_mfa_steps config_approval_mfa_steps_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_approval_mfa_steps
    ADD CONSTRAINT config_approval_mfa_steps_pkey PRIMARY KEY (approver_id, time_step);


--
-- Name: config_approval_requests config_approval_requests_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_approval_requests
    ADD CONSTRAINT config_approval_requests_pkey PRIMARY KEY (token_hash);


--
-- Name: config_backup_policies config_backup_policies_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_backup_policies
    ADD CONSTRAINT config_backup_policies_name_key UNIQUE (name);


--
-- Name: config_backup_policies config_backup_policies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_backup_policies
    ADD CONSTRAINT config_backup_policies_pkey PRIMARY KEY (id);


--
-- Name: config_backup_run_devices config_backup_run_devices_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_backup_run_devices
    ADD CONSTRAINT config_backup_run_devices_pkey PRIMARY KEY (id);


--
-- Name: config_backup_runs config_backup_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_backup_runs
    ADD CONSTRAINT config_backup_runs_pkey PRIMARY KEY (id);


--
-- Name: config_backups config_backups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_backups
    ADD CONSTRAINT config_backups_pkey PRIMARY KEY (id);


--
-- Name: config_baselines config_baselines_device_id_config_type_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_baselines
    ADD CONSTRAINT config_baselines_device_id_config_type_key UNIQUE (device_id, config_type);


--
-- Name: config_baselines config_baselines_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_baselines
    ADD CONSTRAINT config_baselines_pkey PRIMARY KEY (id);


--
-- Name: config_change_validation_workflows config_change_validation_workflows_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_change_validation_workflows
    ADD CONSTRAINT config_change_validation_workflows_pkey PRIMARY KEY (id);


--
-- Name: config_compliance_rules config_compliance_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_compliance_rules
    ADD CONSTRAINT config_compliance_rules_pkey PRIMARY KEY (id);


--
-- Name: config_compliance_scan_results config_compliance_scan_results_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_compliance_scan_results
    ADD CONSTRAINT config_compliance_scan_results_pkey PRIMARY KEY (id);


--
-- Name: config_diff_cache config_diff_cache_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_diff_cache
    ADD CONSTRAINT config_diff_cache_pkey PRIMARY KEY (cache_key);


--
-- Name: config_diff_confirmations config_diff_confirmations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_diff_confirmations
    ADD CONSTRAINT config_diff_confirmations_pkey PRIMARY KEY (id);


--
-- Name: config_diff_reports config_diff_reports_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_diff_reports
    ADD CONSTRAINT config_diff_reports_pkey PRIMARY KEY (id);


--
-- Name: config_diff_risk_rules config_diff_risk_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_diff_risk_rules
    ADD CONSTRAINT config_diff_risk_rules_pkey PRIMARY KEY (id);


--
-- Name: config_diff_source_links config_diff_source_links_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_diff_source_links
    ADD CONSTRAINT config_diff_source_links_pkey PRIMARY KEY (id);


--
-- Name: config_drift_results config_drift_results_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_drift_results
    ADD CONSTRAINT config_drift_results_pkey PRIMARY KEY (id);


--
-- Name: config_golden_baselines config_golden_baselines_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_golden_baselines
    ADD CONSTRAINT config_golden_baselines_pkey PRIMARY KEY (id);


--
-- Name: config_search_audit config_search_audit_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_search_audit
    ADD CONSTRAINT config_search_audit_pkey PRIMARY KEY (id);


--
-- Name: config_search_documents config_search_documents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_search_documents
    ADD CONSTRAINT config_search_documents_pkey PRIMARY KEY (snapshot_id);


--
-- Name: config_search_index_jobs config_search_index_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_search_index_jobs
    ADD CONSTRAINT config_search_index_jobs_pkey PRIMARY KEY (id);


--
-- Name: config_search_objects config_search_objects_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_search_objects
    ADD CONSTRAINT config_search_objects_pkey PRIMARY KEY (id);


--
-- Name: config_snapshots config_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_snapshots
    ADD CONSTRAINT config_snapshots_pkey PRIMARY KEY (id);


--
-- Name: config_template_compatibility config_template_compatibility_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_template_compatibility
    ADD CONSTRAINT config_template_compatibility_pkey PRIMARY KEY (id);


--
-- Name: config_template_favorites config_template_favorites_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_template_favorites
    ADD CONSTRAINT config_template_favorites_pkey PRIMARY KEY (template_id, username);


--
-- Name: config_template_import_audit config_template_import_audit_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_template_import_audit
    ADD CONSTRAINT config_template_import_audit_pkey PRIMARY KEY (id);


--
-- Name: config_template_parameter_profiles config_template_parameter_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_template_parameter_profiles
    ADD CONSTRAINT config_template_parameter_profiles_pkey PRIMARY KEY (id);


--
-- Name: config_template_render_history config_template_render_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_template_render_history
    ADD CONSTRAINT config_template_render_history_pkey PRIMARY KEY (id);


--
-- Name: config_template_reviews config_template_reviews_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_template_reviews
    ADD CONSTRAINT config_template_reviews_pkey PRIMARY KEY (id);


--
-- Name: config_template_task_drafts config_template_task_drafts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_template_task_drafts
    ADD CONSTRAINT config_template_task_drafts_pkey PRIMARY KEY (id);


--
-- Name: config_template_tests config_template_tests_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_template_tests
    ADD CONSTRAINT config_template_tests_pkey PRIMARY KEY (id);


--
-- Name: config_template_versions config_template_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_template_versions
    ADD CONSTRAINT config_template_versions_pkey PRIMARY KEY (id);


--
-- Name: config_template_versions config_template_versions_template_id_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_template_versions
    ADD CONSTRAINT config_template_versions_template_id_version_key UNIQUE (template_id, version);


--
-- Name: credential_password_sync_jobs credential_password_sync_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.credential_password_sync_jobs
    ADD CONSTRAINT credential_password_sync_jobs_pkey PRIMARY KEY (job_id);


--
-- Name: credential_password_sync_locks credential_password_sync_locks_job_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.credential_password_sync_locks
    ADD CONSTRAINT credential_password_sync_locks_job_id_key UNIQUE (job_id);


--
-- Name: credential_password_sync_locks credential_password_sync_locks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.credential_password_sync_locks
    ADD CONSTRAINT credential_password_sync_locks_pkey PRIMARY KEY (credential_id);


--
-- Name: credential_password_sync_targets credential_password_sync_targets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.credential_password_sync_targets
    ADD CONSTRAINT credential_password_sync_targets_pkey PRIMARY KEY (job_target_id);


--
-- Name: credentials credentials_credential_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.credentials
    ADD CONSTRAINT credentials_credential_name_key UNIQUE (credential_name);


--
-- Name: credentials credentials_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.credentials
    ADD CONSTRAINT credentials_pkey PRIMARY KEY (id);


--
-- Name: custom_scenarios custom_scenarios_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.custom_scenarios
    ADD CONSTRAINT custom_scenarios_pkey PRIMARY KEY (id);


--
-- Name: device_collection_status device_collection_status_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.device_collection_status
    ADD CONSTRAINT device_collection_status_pkey PRIMARY KEY (device_id, collector);


--
-- Name: device_health_samples device_health_samples_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.device_health_samples
    ADD CONSTRAINT device_health_samples_pkey PRIMARY KEY (ts, device_id);


--
-- Name: device_telemetry_hourly device_telemetry_hourly_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.device_telemetry_hourly
    ADD CONSTRAINT device_telemetry_hourly_pkey PRIMARY KEY (ts_hour, device_id);


--
-- Name: device_telemetry_samples device_telemetry_samples_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.device_telemetry_samples
    ADD CONSTRAINT device_telemetry_samples_pkey PRIMARY KEY (ts, device_id);


--
-- Name: device_types device_types_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.device_types
    ADD CONSTRAINT device_types_pkey PRIMARY KEY (id);


--
-- Name: device_types device_types_vendor_model_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.device_types
    ADD CONSTRAINT device_types_vendor_model_key UNIQUE (vendor, model);


--
-- Name: devices devices_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.devices
    ADD CONSTRAINT devices_pkey PRIMARY KEY (id);


--
-- Name: discovery_jobs discovery_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.discovery_jobs
    ADD CONSTRAINT discovery_jobs_pkey PRIMARY KEY (id);


--
-- Name: discovery_observations discovery_observations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.discovery_observations
    ADD CONSTRAINT discovery_observations_pkey PRIMARY KEY (id);


--
-- Name: discovery_runs discovery_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.discovery_runs
    ADD CONSTRAINT discovery_runs_pkey PRIMARY KEY (id);


--
-- Name: endpoint_history endpoint_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.endpoint_history
    ADD CONSTRAINT endpoint_history_pkey PRIMARY KEY (id);


--
-- Name: events events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT events_pkey PRIMARY KEY (event_id);


--
-- Name: execution_device_results execution_device_results_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_device_results
    ADD CONSTRAINT execution_device_results_pkey PRIMARY KEY (id);


--
-- Name: global_notification_channels global_notification_channels_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.global_notification_channels
    ADD CONSTRAINT global_notification_channels_pkey PRIMARY KEY (platform);


--
-- Name: global_vars global_vars_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.global_vars
    ADD CONSTRAINT global_vars_key_key UNIQUE (key);


--
-- Name: global_vars global_vars_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.global_vars
    ADD CONSTRAINT global_vars_pkey PRIMARY KEY (id);


--
-- Name: host_resource_samples host_resource_samples_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.host_resource_samples
    ADD CONSTRAINT host_resource_samples_pkey PRIMARY KEY (ts);


--
-- Name: incident_ticket_events incident_ticket_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_ticket_events
    ADD CONSTRAINT incident_ticket_events_pkey PRIMARY KEY (id);


--
-- Name: incident_ticket_links incident_ticket_links_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_ticket_links
    ADD CONSTRAINT incident_ticket_links_pkey PRIMARY KEY (id);


--
-- Name: incident_ticket_links incident_ticket_links_ticket_id_change_order_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_ticket_links
    ADD CONSTRAINT incident_ticket_links_ticket_id_change_order_id_key UNIQUE (ticket_id, change_order_id);


--
-- Name: incident_tickets incident_tickets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_tickets
    ADD CONSTRAINT incident_tickets_pkey PRIMARY KEY (id);


--
-- Name: incident_tickets incident_tickets_source_incident_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_tickets
    ADD CONSTRAINT incident_tickets_source_incident_id_key UNIQUE (source_incident_id);


--
-- Name: inspection_correlation_rules inspection_correlation_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inspection_correlation_rules
    ADD CONSTRAINT inspection_correlation_rules_pkey PRIMARY KEY (id);


--
-- Name: inspection_items inspection_items_check_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inspection_items
    ADD CONSTRAINT inspection_items_check_key_key UNIQUE (check_key);


--
-- Name: inspection_items inspection_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inspection_items
    ADD CONSTRAINT inspection_items_pkey PRIMARY KEY (id);


--
-- Name: inspection_results inspection_results_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inspection_results
    ADD CONSTRAINT inspection_results_pkey PRIMARY KEY (id);


--
-- Name: inspection_runs inspection_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inspection_runs
    ADD CONSTRAINT inspection_runs_pkey PRIMARY KEY (id);


--
-- Name: inspection_schedules inspection_schedules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inspection_schedules
    ADD CONSTRAINT inspection_schedules_pkey PRIMARY KEY (id);


--
-- Name: interface_telemetry_1m interface_telemetry_1m_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.interface_telemetry_1m
    ADD CONSTRAINT interface_telemetry_1m_pkey PRIMARY KEY (ts_minute, device_id, interface_name);


--
-- Name: interface_telemetry_raw interface_telemetry_raw_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.interface_telemetry_raw
    ADD CONSTRAINT interface_telemetry_raw_pkey PRIMARY KEY (id);


--
-- Name: interfaces interfaces_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.interfaces
    ADD CONSTRAINT interfaces_pkey PRIMARY KEY (id);


--
-- Name: ip_addresses ip_addresses_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ip_addresses
    ADD CONSTRAINT ip_addresses_pkey PRIMARY KEY (id);


--
-- Name: ip_inventory ip_inventory_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ip_inventory
    ADD CONSTRAINT ip_inventory_pkey PRIMARY KEY (device_id, interface, vrf_name, ip);


--
-- Name: ip_subnets ip_subnets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ip_subnets
    ADD CONSTRAINT ip_subnets_pkey PRIMARY KEY (id);


--
-- Name: ipam_address_spaces ipam_address_spaces_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_address_spaces
    ADD CONSTRAINT ipam_address_spaces_pkey PRIMARY KEY (id);


--
-- Name: ipam_aggregates ipam_aggregates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_aggregates
    ADD CONSTRAINT ipam_aggregates_pkey PRIMARY KEY (id);


--
-- Name: ipam_asns ipam_asns_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_asns
    ADD CONSTRAINT ipam_asns_pkey PRIMARY KEY (id);


--
-- Name: ipam_device_routing_contexts ipam_device_routing_contexts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_device_routing_contexts
    ADD CONSTRAINT ipam_device_routing_contexts_pkey PRIMARY KEY (id);


--
-- Name: ipam_dhcp_leases ipam_dhcp_leases_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_dhcp_leases
    ADD CONSTRAINT ipam_dhcp_leases_pkey PRIMARY KEY (id);


--
-- Name: ipam_discovery_observations ipam_discovery_observations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_discovery_observations
    ADD CONSTRAINT ipam_discovery_observations_pkey PRIMARY KEY (id);


--
-- Name: ipam_discovery_observations ipam_discovery_observations_snapshot_id_source_identity_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_discovery_observations
    ADD CONSTRAINT ipam_discovery_observations_snapshot_id_source_identity_key_key UNIQUE (snapshot_id, source_identity_key);


--
-- Name: ipam_discovery_scope_assertions ipam_discovery_scope_assertions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_discovery_scope_assertions
    ADD CONSTRAINT ipam_discovery_scope_assertions_pkey PRIMARY KEY (id);


--
-- Name: ipam_discovery_snapshots ipam_discovery_snapshots_collector_device_id_source_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_discovery_snapshots
    ADD CONSTRAINT ipam_discovery_snapshots_collector_device_id_source_version_key UNIQUE (collector, device_id, source_version);


--
-- Name: ipam_discovery_snapshots ipam_discovery_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_discovery_snapshots
    ADD CONSTRAINT ipam_discovery_snapshots_pkey PRIMARY KEY (id);


--
-- Name: ipam_fhrp_group_members ipam_fhrp_group_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_group_members
    ADD CONSTRAINT ipam_fhrp_group_members_pkey PRIMARY KEY (id);


--
-- Name: ipam_fhrp_group_vips ipam_fhrp_group_vips_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_group_vips
    ADD CONSTRAINT ipam_fhrp_group_vips_pkey PRIMARY KEY (id);


--
-- Name: ipam_fhrp_groups ipam_fhrp_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_groups
    ADD CONSTRAINT ipam_fhrp_groups_pkey PRIMARY KEY (id);


--
-- Name: ipam_pools ipam_pools_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_pools
    ADD CONSTRAINT ipam_pools_pkey PRIMARY KEY (id);


--
-- Name: ipam_rirs ipam_rirs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_rirs
    ADD CONSTRAINT ipam_rirs_pkey PRIMARY KEY (id);


--
-- Name: ipam_route_targets ipam_route_targets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_route_targets
    ADD CONSTRAINT ipam_route_targets_pkey PRIMARY KEY (id);


--
-- Name: ipam_vips ipam_vips_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_vips
    ADD CONSTRAINT ipam_vips_pkey PRIMARY KEY (id);


--
-- Name: ipam_vlan_groups ipam_vlan_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_vlan_groups
    ADD CONSTRAINT ipam_vlan_groups_pkey PRIMARY KEY (id);


--
-- Name: ipam_vrf_route_targets ipam_vrf_route_targets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_vrf_route_targets
    ADD CONSTRAINT ipam_vrf_route_targets_pkey PRIMARY KEY (vrf_id, route_target_id, direction);


--
-- Name: job_artifacts job_artifacts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_artifacts
    ADD CONSTRAINT job_artifacts_pkey PRIMARY KEY (id);


--
-- Name: job_events job_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_events
    ADD CONSTRAINT job_events_pkey PRIMARY KEY (id);


--
-- Name: job_steps job_steps_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_steps
    ADD CONSTRAINT job_steps_pkey PRIMARY KEY (id);


--
-- Name: job_targets job_targets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_targets
    ADD CONSTRAINT job_targets_pkey PRIMARY KEY (id);


--
-- Name: jobs jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.jobs
    ADD CONSTRAINT jobs_pkey PRIMARY KEY (id);


--
-- Name: kb_product_alias kb_product_alias_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_alias
    ADD CONSTRAINT kb_product_alias_pkey PRIMARY KEY (id);


--
-- Name: kb_product_alias kb_product_alias_tenant_id_normalized_alias_alias_kind_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_alias
    ADD CONSTRAINT kb_product_alias_tenant_id_normalized_alias_alias_kind_key UNIQUE (tenant_id, normalized_alias, alias_kind);


--
-- Name: kb_product_family kb_product_family_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_family
    ADD CONSTRAINT kb_product_family_pkey PRIMARY KEY (id);


--
-- Name: kb_product_family kb_product_family_tenant_id_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_family
    ADD CONSTRAINT kb_product_family_tenant_id_id_key UNIQUE (tenant_id, id);


--
-- Name: kb_product_family kb_product_family_tenant_id_vendor_id_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_family
    ADD CONSTRAINT kb_product_family_tenant_id_vendor_id_code_key UNIQUE (tenant_id, vendor_id, code);


--
-- Name: kb_product_model kb_product_model_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_model
    ADD CONSTRAINT kb_product_model_pkey PRIMARY KEY (id);


--
-- Name: kb_product_model kb_product_model_tenant_id_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_model
    ADD CONSTRAINT kb_product_model_tenant_id_id_key UNIQUE (tenant_id, id);


--
-- Name: kb_product_model kb_product_model_tenant_id_series_id_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_model
    ADD CONSTRAINT kb_product_model_tenant_id_series_id_code_key UNIQUE (tenant_id, series_id, code);


--
-- Name: kb_product_series kb_product_series_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_series
    ADD CONSTRAINT kb_product_series_pkey PRIMARY KEY (id);


--
-- Name: kb_product_series kb_product_series_tenant_id_family_id_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_series
    ADD CONSTRAINT kb_product_series_tenant_id_family_id_code_key UNIQUE (tenant_id, family_id, code);


--
-- Name: kb_product_series kb_product_series_tenant_id_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_series
    ADD CONSTRAINT kb_product_series_tenant_id_id_key UNIQUE (tenant_id, id);


--
-- Name: kb_vendor kb_vendor_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_vendor
    ADD CONSTRAINT kb_vendor_pkey PRIMARY KEY (id);


--
-- Name: kb_vendor kb_vendor_tenant_id_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_vendor
    ADD CONSTRAINT kb_vendor_tenant_id_code_key UNIQUE (tenant_id, code);


--
-- Name: kb_vendor kb_vendor_tenant_id_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_vendor
    ADD CONSTRAINT kb_vendor_tenant_id_id_key UNIQUE (tenant_id, id);


--
-- Name: legacy_user_rbac_assignments legacy_user_rbac_assignments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.legacy_user_rbac_assignments
    ADD CONSTRAINT legacy_user_rbac_assignments_pkey PRIMARY KEY (user_id);


--
-- Name: librenms_device_bindings librenms_device_bindings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.librenms_device_bindings
    ADD CONSTRAINT librenms_device_bindings_pkey PRIMARY KEY (id);


--
-- Name: librenms_instances librenms_instances_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.librenms_instances
    ADD CONSTRAINT librenms_instances_pkey PRIMARY KEY (id);


--
-- Name: links links_link_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.links
    ADD CONSTRAINT links_link_key_key UNIQUE (link_key);


--
-- Name: links links_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.links
    ADD CONSTRAINT links_pkey PRIMARY KEY (id);


--
-- Name: locator_dependency_generations locator_dependency_generations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_dependency_generations
    ADD CONSTRAINT locator_dependency_generations_pkey PRIMARY KEY (dependency_key);


--
-- Name: locator_global_access_slots locator_global_access_slots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_global_access_slots
    ADD CONSTRAINT locator_global_access_slots_pkey PRIMARY KEY (purpose, slot_id);


--
-- Name: locator_history locator_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_history
    ADD CONSTRAINT locator_history_pkey PRIMARY KEY (id);


--
-- Name: locator_invalidation_outbox locator_invalidation_outbox_event_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_invalidation_outbox
    ADD CONSTRAINT locator_invalidation_outbox_event_key_key UNIQUE (event_key);


--
-- Name: locator_invalidation_outbox locator_invalidation_outbox_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_invalidation_outbox
    ADD CONSTRAINT locator_invalidation_outbox_pkey PRIMARY KEY (id);


--
-- Name: locator_observations locator_observations_observation_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_observations
    ADD CONSTRAINT locator_observations_observation_key_key UNIQUE (observation_key);


--
-- Name: locator_observations locator_observations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_observations
    ADD CONSTRAINT locator_observations_pkey PRIMARY KEY (id);


--
-- Name: locator_query_tasks locator_query_tasks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_query_tasks
    ADD CONSTRAINT locator_query_tasks_pkey PRIMARY KEY (id);


--
-- Name: locator_query_tasks locator_query_tasks_query_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_query_tasks
    ADD CONSTRAINT locator_query_tasks_query_key_key UNIQUE (query_key);


--
-- Name: locator_run_tasks locator_run_tasks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_run_tasks
    ADD CONSTRAINT locator_run_tasks_pkey PRIMARY KEY (run_id, task_id);


--
-- Name: locator_runs locator_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_runs
    ADD CONSTRAINT locator_runs_pkey PRIMARY KEY (id);


--
-- Name: login_failures login_failures_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.login_failures
    ADD CONSTRAINT login_failures_pkey PRIMARY KEY (username);


--
-- Name: mac_change_log mac_change_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mac_change_log
    ADD CONSTRAINT mac_change_log_pkey PRIMARY KEY (id);


--
-- Name: mac_table mac_table_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mac_table
    ADD CONSTRAINT mac_table_pkey PRIMARY KEY (id);


--
-- Name: monitoring_collection_assignments monitoring_collection_assignments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_collection_assignments
    ADD CONSTRAINT monitoring_collection_assignments_pkey PRIMARY KEY (id);


--
-- Name: monitoring_collection_plans monitoring_collection_plans_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_collection_plans
    ADD CONSTRAINT monitoring_collection_plans_name_key UNIQUE (name);


--
-- Name: monitoring_collection_plans monitoring_collection_plans_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_collection_plans
    ADD CONSTRAINT monitoring_collection_plans_pkey PRIMARY KEY (id);


--
-- Name: monitoring_collectors monitoring_collectors_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_collectors
    ADD CONSTRAINT monitoring_collectors_code_key UNIQUE (code);


--
-- Name: monitoring_collectors monitoring_collectors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_collectors
    ADD CONSTRAINT monitoring_collectors_pkey PRIMARY KEY (id);


--
-- Name: monitoring_config_versions monitoring_config_versions_collector_id_config_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_config_versions
    ADD CONSTRAINT monitoring_config_versions_collector_id_config_version_key UNIQUE (collector_id, config_version);


--
-- Name: monitoring_config_versions monitoring_config_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_config_versions
    ADD CONSTRAINT monitoring_config_versions_pkey PRIMARY KEY (id);


--
-- Name: monitoring_incident_alerts monitoring_incident_alerts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_incident_alerts
    ADD CONSTRAINT monitoring_incident_alerts_pkey PRIMARY KEY (incident_id, alert_id);


--
-- Name: monitoring_incident_timeline monitoring_incident_timeline_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_incident_timeline
    ADD CONSTRAINT monitoring_incident_timeline_pkey PRIMARY KEY (id);


--
-- Name: monitoring_incidents monitoring_incidents_incident_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_incidents
    ADD CONSTRAINT monitoring_incidents_incident_key_key UNIQUE (incident_key);


--
-- Name: monitoring_incidents monitoring_incidents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_incidents
    ADD CONSTRAINT monitoring_incidents_pkey PRIMARY KEY (id);


--
-- Name: monitoring_metric_definitions monitoring_metric_definitions_metric_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_metric_definitions
    ADD CONSTRAINT monitoring_metric_definitions_metric_key_key UNIQUE (metric_key);


--
-- Name: monitoring_metric_definitions monitoring_metric_definitions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_metric_definitions
    ADD CONSTRAINT monitoring_metric_definitions_pkey PRIMARY KEY (id);


--
-- Name: monitoring_shadow_comparisons monitoring_shadow_comparisons_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_shadow_comparisons
    ADD CONSTRAINT monitoring_shadow_comparisons_pkey PRIMARY KEY (id);


--
-- Name: monitoring_target_snapshots monitoring_target_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_target_snapshots
    ADD CONSTRAINT monitoring_target_snapshots_pkey PRIMARY KEY (id);


--
-- Name: neighbor_table neighbor_table_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.neighbor_table
    ADD CONSTRAINT neighbor_table_pkey PRIMARY KEY (id);


--
-- Name: network_device_access_slots network_device_access_slots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.network_device_access_slots
    ADD CONSTRAINT network_device_access_slots_pkey PRIMARY KEY (canonical_device_id, purpose, slot_id);


--
-- Name: network_endpoints network_endpoints_ip_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.network_endpoints
    ADD CONSTRAINT network_endpoints_ip_key UNIQUE (ip);


--
-- Name: network_endpoints network_endpoints_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.network_endpoints
    ADD CONSTRAINT network_endpoints_pkey PRIMARY KEY (id);


--
-- Name: network_global_access_slots network_global_access_slots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.network_global_access_slots
    ADD CONSTRAINT network_global_access_slots_pkey PRIMARY KEY (purpose, slot_id);


--
-- Name: notification_reads notification_reads_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_reads
    ADD CONSTRAINT notification_reads_pkey PRIMARY KEY (user_id, notification_id);


--
-- Name: notification_smtp_configs notification_smtp_configs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_smtp_configs
    ADD CONSTRAINT notification_smtp_configs_pkey PRIMARY KEY (id);


--
-- Name: notification_smtp_configs notification_smtp_configs_tenant_id_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_smtp_configs
    ADD CONSTRAINT notification_smtp_configs_tenant_id_name_key UNIQUE (tenant_id, name);


--
-- Name: nsot_collection_templates nsot_collection_templates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.nsot_collection_templates
    ADD CONSTRAINT nsot_collection_templates_pkey PRIMARY KEY (id);


--
-- Name: odf_frames odf_frames_frame_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.odf_frames
    ADD CONSTRAINT odf_frames_frame_code_key UNIQUE (frame_code);


--
-- Name: odf_frames odf_frames_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.odf_frames
    ADD CONSTRAINT odf_frames_pkey PRIMARY KEY (id);


--
-- Name: odf_ports odf_ports_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.odf_ports
    ADD CONSTRAINT odf_ports_pkey PRIMARY KEY (id);


--
-- Name: odf_ports odf_ports_tray_id_port_no_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.odf_ports
    ADD CONSTRAINT odf_ports_tray_id_port_no_key UNIQUE (tray_id, port_no);


--
-- Name: odf_trays odf_trays_frame_id_tray_no_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.odf_trays
    ADD CONSTRAINT odf_trays_frame_id_tray_no_key UNIQUE (frame_id, tray_no);


--
-- Name: odf_trays odf_trays_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.odf_trays
    ADD CONSTRAINT odf_trays_pkey PRIMARY KEY (id);


--
-- Name: official_source_suggestion official_source_suggestion_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.official_source_suggestion
    ADD CONSTRAINT official_source_suggestion_pkey PRIMARY KEY (id);


--
-- Name: official_source_suggestion official_source_suggestion_tenant_id_trace_id_suggested_url_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.official_source_suggestion
    ADD CONSTRAINT official_source_suggestion_tenant_id_trace_id_suggested_url_key UNIQUE (tenant_id, trace_id, suggested_url);


--
-- Name: outbound_egress_ip_events outbound_egress_ip_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbound_egress_ip_events
    ADD CONSTRAINT outbound_egress_ip_events_pkey PRIMARY KEY (id);


--
-- Name: outbound_probe_nodes outbound_probe_nodes_node_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbound_probe_nodes
    ADD CONSTRAINT outbound_probe_nodes_node_name_key UNIQUE (node_name);


--
-- Name: outbound_probe_nodes outbound_probe_nodes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbound_probe_nodes
    ADD CONSTRAINT outbound_probe_nodes_pkey PRIMARY KEY (id);


--
-- Name: outbound_probe_results outbound_probe_results_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbound_probe_results
    ADD CONSTRAINT outbound_probe_results_pkey PRIMARY KEY (id);


--
-- Name: outbound_probe_runs outbound_probe_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbound_probe_runs
    ADD CONSTRAINT outbound_probe_runs_pkey PRIMARY KEY (id);


--
-- Name: outbound_probe_samples outbound_probe_samples_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbound_probe_samples
    ADD CONSTRAINT outbound_probe_samples_pkey PRIMARY KEY (id);


--
-- Name: outbound_probe_targets outbound_probe_targets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbound_probe_targets
    ADD CONSTRAINT outbound_probe_targets_pkey PRIMARY KEY (id);


--
-- Name: outbound_probe_targets outbound_probe_targets_target_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbound_probe_targets
    ADD CONSTRAINT outbound_probe_targets_target_name_key UNIQUE (target_name);


--
-- Name: pam_access_requests pam_access_requests_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_access_requests
    ADD CONSTRAINT pam_access_requests_pkey PRIMARY KEY (id);


--
-- Name: pam_approval_requests pam_approval_requests_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_approval_requests
    ADD CONSTRAINT pam_approval_requests_pkey PRIMARY KEY (id);


--
-- Name: pam_batch_operations pam_batch_operations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_batch_operations
    ADD CONSTRAINT pam_batch_operations_pkey PRIMARY KEY (id);


--
-- Name: pam_behavior_flags pam_behavior_flags_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_behavior_flags
    ADD CONSTRAINT pam_behavior_flags_pkey PRIMARY KEY (id);


--
-- Name: pam_break_glass_events pam_break_glass_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_break_glass_events
    ADD CONSTRAINT pam_break_glass_events_pkey PRIMARY KEY (id);


--
-- Name: pam_change_transactions pam_change_transactions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_change_transactions
    ADD CONSTRAINT pam_change_transactions_pkey PRIMARY KEY (id);


--
-- Name: pam_command_events pam_command_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_command_events
    ADD CONSTRAINT pam_command_events_pkey PRIMARY KEY (id);


--
-- Name: pam_command_outputs pam_command_outputs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_command_outputs
    ADD CONSTRAINT pam_command_outputs_pkey PRIMARY KEY (id);


--
-- Name: pam_deferred_actions pam_deferred_actions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_deferred_actions
    ADD CONSTRAINT pam_deferred_actions_pkey PRIMARY KEY (id);


--
-- Name: pam_external_events pam_external_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_external_events
    ADD CONSTRAINT pam_external_events_pkey PRIMARY KEY (id);


--
-- Name: pam_file_transfer_events pam_file_transfer_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_file_transfer_events
    ADD CONSTRAINT pam_file_transfer_events_pkey PRIMARY KEY (id);


--
-- Name: pam_jit_grants pam_jit_grants_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_jit_grants
    ADD CONSTRAINT pam_jit_grants_pkey PRIMARY KEY (id);


--
-- Name: pam_operation_events pam_operation_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_operation_events
    ADD CONSTRAINT pam_operation_events_pkey PRIMARY KEY (id);


--
-- Name: pam_policy_events pam_policy_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_policy_events
    ADD CONSTRAINT pam_policy_events_pkey PRIMARY KEY (id);


--
-- Name: pam_privilege_events pam_privilege_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_privilege_events
    ADD CONSTRAINT pam_privilege_events_pkey PRIMARY KEY (id);


--
-- Name: pam_recordings pam_recordings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_recordings
    ADD CONSTRAINT pam_recordings_pkey PRIMARY KEY (id);


--
-- Name: pam_rollback_checkpoints pam_rollback_checkpoints_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_rollback_checkpoints
    ADD CONSTRAINT pam_rollback_checkpoints_pkey PRIMARY KEY (id);


--
-- Name: pam_session_interventions pam_session_interventions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_session_interventions
    ADD CONSTRAINT pam_session_interventions_pkey PRIMARY KEY (id);


--
-- Name: pam_session_summaries pam_session_summaries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_session_summaries
    ADD CONSTRAINT pam_session_summaries_pkey PRIMARY KEY (id);


--
-- Name: pam_session_summaries pam_session_summaries_tenant_id_session_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_session_summaries
    ADD CONSTRAINT pam_session_summaries_tenant_id_session_id_key UNIQUE (tenant_id, session_id);


--
-- Name: pam_session_tokens pam_session_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_session_tokens
    ADD CONSTRAINT pam_session_tokens_pkey PRIMARY KEY (token);


--
-- Name: pam_sessions pam_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_sessions
    ADD CONSTRAINT pam_sessions_pkey PRIMARY KEY (id);


--
-- Name: pam_sessions pam_sessions_session_token_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_sessions
    ADD CONSTRAINT pam_sessions_session_token_key UNIQUE (session_token);


--
-- Name: pam_tacacs_reconciliations pam_tacacs_reconciliations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_tacacs_reconciliations
    ADD CONSTRAINT pam_tacacs_reconciliations_pkey PRIMARY KEY (id);


--
-- Name: parser_template_audit_logs parser_template_audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parser_template_audit_logs
    ADD CONSTRAINT parser_template_audit_logs_pkey PRIMARY KEY (id);


--
-- Name: parser_template_versions parser_template_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parser_template_versions
    ADD CONSTRAINT parser_template_versions_pkey PRIMARY KEY (id);


--
-- Name: parser_template_versions parser_template_versions_template_id_version_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parser_template_versions
    ADD CONSTRAINT parser_template_versions_template_id_version_number_key UNIQUE (template_id, version_number);


--
-- Name: parser_templates parser_templates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parser_templates
    ADD CONSTRAINT parser_templates_pkey PRIMARY KEY (id);


--
-- Name: parser_test_samples parser_test_samples_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parser_test_samples
    ADD CONSTRAINT parser_test_samples_pkey PRIMARY KEY (id);


--
-- Name: password_reset_codes password_reset_codes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.password_reset_codes
    ADD CONSTRAINT password_reset_codes_pkey PRIMARY KEY (id);


--
-- Name: password_rotation_notification_log password_rotation_notification_log_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.password_rotation_notification_log
    ADD CONSTRAINT password_rotation_notification_log_pkey PRIMARY KEY (dedup_key);


--
-- Name: password_rotation_policy password_rotation_policy_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.password_rotation_policy
    ADD CONSTRAINT password_rotation_policy_pkey PRIMARY KEY (id);


--
-- Name: path_measurements path_measurements_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.path_measurements
    ADD CONSTRAINT path_measurements_pkey PRIMARY KEY (id);


--
-- Name: performance_metrics performance_metrics_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performance_metrics
    ADD CONSTRAINT performance_metrics_pkey PRIMARY KEY (id);


--
-- Name: physical_assets physical_assets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.physical_assets
    ADD CONSTRAINT physical_assets_pkey PRIMARY KEY (id);


--
-- Name: ipam_current_endpoint_observations pk_ipam_current_endpoint_observations; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_current_endpoint_observations
    ADD CONSTRAINT pk_ipam_current_endpoint_observations PRIMARY KEY (source_device_id, observation_source, context_source, context_type, local_context_key, ip_address, mac_address, normalized_interface_name, vlan_key);


--
-- Name: ipam_current_fdb_observations pk_ipam_current_fdb_observations; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_current_fdb_observations
    ADD CONSTRAINT pk_ipam_current_fdb_observations PRIMARY KEY (source_device_id, observation_source, context_source, context_type, local_context_key, mac_address, normalized_interface_name, vlan_key);


--
-- Name: ipam_current_fhrp_collection_states pk_ipam_current_fhrp_collection_states; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_current_fhrp_collection_states
    ADD CONSTRAINT pk_ipam_current_fhrp_collection_states PRIMARY KEY (device_id, protocol);


--
-- Name: ipam_current_fhrp_observations pk_ipam_current_fhrp_observations; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_current_fhrp_observations
    ADD CONSTRAINT pk_ipam_current_fhrp_observations PRIMARY KEY (device_id, protocol, address_family, group_id, normalized_interface_name, virtual_ip_key);


--
-- Name: ipam_endpoint_collection_states pk_ipam_endpoint_collection_states; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_endpoint_collection_states
    ADD CONSTRAINT pk_ipam_endpoint_collection_states PRIMARY KEY (device_id, observation_source, context_source, context_type, local_context_key);


--
-- Name: platform_action_runs platform_action_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_action_runs
    ADD CONSTRAINT platform_action_runs_pkey PRIMARY KEY (id);


--
-- Name: platform_identification_conflicts platform_identification_conflicts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_identification_conflicts
    ADD CONSTRAINT platform_identification_conflicts_pkey PRIMARY KEY (id);


--
-- Name: platform_identification_rules platform_identification_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_identification_rules
    ADD CONSTRAINT platform_identification_rules_pkey PRIMARY KEY (id);


--
-- Name: platform_profiles platform_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_profiles
    ADD CONSTRAINT platform_profiles_pkey PRIMARY KEY (id);


--
-- Name: platform_release_actions platform_release_actions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_release_actions
    ADD CONSTRAINT platform_release_actions_pkey PRIMARY KEY (id);


--
-- Name: platform_release_actions platform_release_actions_release_id_action_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_release_actions
    ADD CONSTRAINT platform_release_actions_release_id_action_code_key UNIQUE (release_id, action_code);


--
-- Name: platform_release_audit_logs platform_release_audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_release_audit_logs
    ADD CONSTRAINT platform_release_audit_logs_pkey PRIMARY KEY (id);


--
-- Name: platform_releases platform_releases_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_releases
    ADD CONSTRAINT platform_releases_pkey PRIMARY KEY (id);


--
-- Name: platform_releases platform_releases_profile_id_release_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_releases
    ADD CONSTRAINT platform_releases_profile_id_release_number_key UNIQUE (profile_id, release_number);


--
-- Name: playbook_execution_approvals playbook_execution_approvals_execution_id_step_path_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.playbook_execution_approvals
    ADD CONSTRAINT playbook_execution_approvals_execution_id_step_path_key UNIQUE (execution_id, step_path);


--
-- Name: playbook_execution_approvals playbook_execution_approvals_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.playbook_execution_approvals
    ADD CONSTRAINT playbook_execution_approvals_pkey PRIMARY KEY (id);


--
-- Name: playbook_executions playbook_executions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.playbook_executions
    ADD CONSTRAINT playbook_executions_pkey PRIMARY KEY (id);


--
-- Name: playbook_release_audit_logs playbook_release_audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.playbook_release_audit_logs
    ADD CONSTRAINT playbook_release_audit_logs_pkey PRIMARY KEY (id);


--
-- Name: playbook_versions playbook_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.playbook_versions
    ADD CONSTRAINT playbook_versions_pkey PRIMARY KEY (id);


--
-- Name: playbook_versions playbook_versions_playbook_id_version_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.playbook_versions
    ADD CONSTRAINT playbook_versions_playbook_id_version_number_key UNIQUE (playbook_id, version_number);


--
-- Name: prefix_classification_history prefix_classification_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prefix_classification_history
    ADD CONSTRAINT prefix_classification_history_pkey PRIMARY KEY (id);


--
-- Name: prefix_observations prefix_observations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prefix_observations
    ADD CONSTRAINT prefix_observations_pkey PRIMARY KEY (id);


--
-- Name: prefixes prefixes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prefixes
    ADD CONSTRAINT prefixes_pkey PRIMARY KEY (id);


--
-- Name: protocol_peer_state protocol_peer_state_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.protocol_peer_state
    ADD CONSTRAINT protocol_peer_state_pkey PRIMARY KEY (metric_type, device_id, peer);


--
-- Name: rack_data_quality_issues rack_data_quality_issues_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rack_data_quality_issues
    ADD CONSTRAINT rack_data_quality_issues_pkey PRIMARY KEY (id);


--
-- Name: rack_devices rack_devices_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rack_devices
    ADD CONSTRAINT rack_devices_pkey PRIMARY KEY (id);


--
-- Name: rack_types rack_types_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rack_types
    ADD CONSTRAINT rack_types_name_key UNIQUE (name);


--
-- Name: rack_types rack_types_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rack_types
    ADD CONSTRAINT rack_types_pkey PRIMARY KEY (id);


--
-- Name: racks racks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.racks
    ADD CONSTRAINT racks_pkey PRIMARY KEY (id);


--
-- Name: racks racks_rack_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.racks
    ADD CONSTRAINT racks_rack_code_key UNIQUE (rack_code);


--
-- Name: racks racks_site_id_rack_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.racks
    ADD CONSTRAINT racks_site_id_rack_code_key UNIQUE (site_id, rack_code);


--
-- Name: reconciliation_actions reconciliation_actions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reconciliation_actions
    ADD CONSTRAINT reconciliation_actions_pkey PRIMARY KEY (id);


--
-- Name: reconciliation_findings reconciliation_findings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reconciliation_findings
    ADD CONSTRAINT reconciliation_findings_pkey PRIMARY KEY (id);


--
-- Name: reconciliation_runs reconciliation_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reconciliation_runs
    ADD CONSTRAINT reconciliation_runs_pkey PRIMARY KEY (id);


--
-- Name: roles roles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_pkey PRIMARY KEY (id);


--
-- Name: roles roles_role_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_role_name_key UNIQUE (role_name);


--
-- Name: route_cache route_cache_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.route_cache
    ADD CONSTRAINT route_cache_pkey PRIMARY KEY (id);


--
-- Name: route_table route_table_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.route_table
    ADD CONSTRAINT route_table_pkey PRIMARY KEY (id);


--
-- Name: routing_neighbors routing_neighbors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.routing_neighbors
    ADD CONSTRAINT routing_neighbors_pkey PRIMARY KEY (id);


--
-- Name: saved_config_searches saved_config_searches_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_config_searches
    ADD CONSTRAINT saved_config_searches_pkey PRIMARY KEY (id);


--
-- Name: scheduled_job_authorization_grants scheduled_job_authorization_grants_job_id_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduled_job_authorization_grants
    ADD CONSTRAINT scheduled_job_authorization_grants_job_id_version_key UNIQUE (job_id, version);


--
-- Name: scheduled_job_authorization_grants scheduled_job_authorization_grants_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduled_job_authorization_grants
    ADD CONSTRAINT scheduled_job_authorization_grants_pkey PRIMARY KEY (grant_id);


--
-- Name: scheduled_job_runs scheduled_job_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduled_job_runs
    ADD CONSTRAINT scheduled_job_runs_pkey PRIMARY KEY (run_id);


--
-- Name: scheduled_job_runs scheduled_job_runs_run_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduled_job_runs
    ADD CONSTRAINT scheduled_job_runs_run_key_key UNIQUE (run_key);


--
-- Name: scheduled_jobs scheduled_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduled_jobs
    ADD CONSTRAINT scheduled_jobs_pkey PRIMARY KEY (id);


--
-- Name: scheduler_locks scheduler_locks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduler_locks
    ADD CONSTRAINT scheduler_locks_pkey PRIMARY KEY (lock_name);


--
-- Name: scripts scripts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scripts
    ADD CONSTRAINT scripts_pkey PRIMARY KEY (id);


--
-- Name: service_catalog_items service_catalog_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_catalog_items
    ADD CONSTRAINT service_catalog_items_pkey PRIMARY KEY (id);


--
-- Name: service_catalog_items service_catalog_items_tenant_id_item_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_catalog_items
    ADD CONSTRAINT service_catalog_items_tenant_id_item_key_key UNIQUE (tenant_id, item_key);


--
-- Name: service_catalog_versions service_catalog_versions_catalog_item_id_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_catalog_versions
    ADD CONSTRAINT service_catalog_versions_catalog_item_id_version_key UNIQUE (catalog_item_id, version);


--
-- Name: service_catalog_versions service_catalog_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_catalog_versions
    ADD CONSTRAINT service_catalog_versions_pkey PRIMARY KEY (id);


--
-- Name: service_request_change_order_links service_request_change_order__service_request_id_change_ord_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_request_change_order_links
    ADD CONSTRAINT service_request_change_order__service_request_id_change_ord_key UNIQUE (service_request_id, change_order_id);


--
-- Name: service_request_change_order_links service_request_change_order_links_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_request_change_order_links
    ADD CONSTRAINT service_request_change_order_links_pkey PRIMARY KEY (id);


--
-- Name: service_request_events service_request_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_request_events
    ADD CONSTRAINT service_request_events_pkey PRIMARY KEY (id);


--
-- Name: service_requests service_requests_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_requests
    ADD CONSTRAINT service_requests_pkey PRIMARY KEY (id);


--
-- Name: service_requests service_requests_request_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_requests
    ADD CONSTRAINT service_requests_request_number_key UNIQUE (request_number);


--
-- Name: sessions sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sessions
    ADD CONSTRAINT sessions_pkey PRIMARY KEY (token);


--
-- Name: sites sites_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sites
    ADD CONSTRAINT sites_pkey PRIMARY KEY (id);


--
-- Name: sites sites_site_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sites
    ADD CONSTRAINT sites_site_code_key UNIQUE (site_code);


--
-- Name: snmp_device_discoveries snmp_device_discoveries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_device_discoveries
    ADD CONSTRAINT snmp_device_discoveries_pkey PRIMARY KEY (device_id);


--
-- Name: snmp_hardware_capabilities snmp_hardware_capabilities_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_hardware_capabilities
    ADD CONSTRAINT snmp_hardware_capabilities_pkey PRIMARY KEY (device_id, source_type, component_class);


--
-- Name: snmp_hardware_discovery_runs snmp_hardware_discovery_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_hardware_discovery_runs
    ADD CONSTRAINT snmp_hardware_discovery_runs_pkey PRIMARY KEY (attempt_id);


--
-- Name: snmp_hardware_discovery_runs snmp_hardware_discovery_runs_run_id_device_id_source_type_c_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_hardware_discovery_runs
    ADD CONSTRAINT snmp_hardware_discovery_runs_run_id_device_id_source_type_c_key UNIQUE (run_id, device_id, source_type, component_class);


--
-- Name: snmp_hardware_sensors snmp_hardware_sensors_device_id_sensor_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_hardware_sensors
    ADD CONSTRAINT snmp_hardware_sensors_device_id_sensor_key_key UNIQUE (device_id, sensor_key);


--
-- Name: snmp_hardware_sensors snmp_hardware_sensors_device_id_source_type_component_class_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_hardware_sensors
    ADD CONSTRAINT snmp_hardware_sensors_device_id_source_type_component_class_key UNIQUE (device_id, source_type, component_class, measurement_type, index_json, series_variant);


--
-- Name: snmp_hardware_sensors snmp_hardware_sensors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_hardware_sensors
    ADD CONSTRAINT snmp_hardware_sensors_pkey PRIMARY KEY (sensor_id);


--
-- Name: snmp_interface_counter_samples snmp_interface_counter_samples_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_interface_counter_samples
    ADD CONSTRAINT snmp_interface_counter_samples_pkey PRIMARY KEY (device_id, profile_id);


--
-- Name: snmp_librenms_rules snmp_librenms_rules_os_key_source_commit_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_librenms_rules
    ADD CONSTRAINT snmp_librenms_rules_os_key_source_commit_key UNIQUE (os_key, source_commit);


--
-- Name: snmp_librenms_rules snmp_librenms_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_librenms_rules
    ADD CONSTRAINT snmp_librenms_rules_pkey PRIMARY KEY (id);


--
-- Name: snmp_metric_counter_samples snmp_metric_counter_samples_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_metric_counter_samples
    ADD CONSTRAINT snmp_metric_counter_samples_pkey PRIMARY KEY (device_id, profile_id, metric_name);


--
-- Name: snmp_metric_profiles snmp_metric_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_metric_profiles
    ADD CONSTRAINT snmp_metric_profiles_pkey PRIMARY KEY (id);


--
-- Name: snmp_mib_import_items snmp_mib_import_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_mib_import_items
    ADD CONSTRAINT snmp_mib_import_items_pkey PRIMARY KEY (id);


--
-- Name: snmp_mib_import_runs snmp_mib_import_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_mib_import_runs
    ADD CONSTRAINT snmp_mib_import_runs_pkey PRIMARY KEY (id);


--
-- Name: snmp_mib_nodes snmp_mib_nodes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_mib_nodes
    ADD CONSTRAINT snmp_mib_nodes_pkey PRIMARY KEY (id);


--
-- Name: snmp_mib_sources snmp_mib_sources_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_mib_sources
    ADD CONSTRAINT snmp_mib_sources_pkey PRIMARY KEY (id);


--
-- Name: snmp_mibs snmp_mibs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_mibs
    ADD CONSTRAINT snmp_mibs_pkey PRIMARY KEY (id);


--
-- Name: snmp_module_variants snmp_module_variants_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_module_variants
    ADD CONSTRAINT snmp_module_variants_pkey PRIMARY KEY (id);


--
-- Name: snmp_module_variants snmp_module_variants_variant_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_module_variants
    ADD CONSTRAINT snmp_module_variants_variant_key_key UNIQUE (variant_key);


--
-- Name: snmp_modules snmp_modules_module_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_modules
    ADD CONSTRAINT snmp_modules_module_key_key UNIQUE (module_key);


--
-- Name: snmp_modules snmp_modules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_modules
    ADD CONSTRAINT snmp_modules_pkey PRIMARY KEY (id);


--
-- Name: storage_provider_configs storage_provider_configs_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.storage_provider_configs
    ADD CONSTRAINT storage_provider_configs_name_key UNIQUE (name);


--
-- Name: storage_provider_configs storage_provider_configs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.storage_provider_configs
    ADD CONSTRAINT storage_provider_configs_pkey PRIMARY KEY (id);


--
-- Name: storage_usage_bindings storage_usage_bindings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.storage_usage_bindings
    ADD CONSTRAINT storage_usage_bindings_pkey PRIMARY KEY (purpose);


--
-- Name: system_settings system_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.system_settings
    ADD CONSTRAINT system_settings_pkey PRIMARY KEY (key);


--
-- Name: tag_assignment_history tag_assignment_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tag_assignment_history
    ADD CONSTRAINT tag_assignment_history_pkey PRIMARY KEY (id);


--
-- Name: tag_assignments tag_assignments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tag_assignments
    ADD CONSTRAINT tag_assignments_pkey PRIMARY KEY (resource_type, resource_id, tag_id);


--
-- Name: tag_categories tag_categories_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tag_categories
    ADD CONSTRAINT tag_categories_pkey PRIMARY KEY (code);


--
-- Name: tag_definitions tag_definitions_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tag_definitions
    ADD CONSTRAINT tag_definitions_code_key UNIQUE (code);


--
-- Name: tag_definitions tag_definitions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tag_definitions
    ADD CONSTRAINT tag_definitions_pkey PRIMARY KEY (id);


--
-- Name: telemetry_collectors telemetry_collectors_code_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_collectors
    ADD CONSTRAINT telemetry_collectors_code_key UNIQUE (code);


--
-- Name: telemetry_collectors telemetry_collectors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_collectors
    ADD CONSTRAINT telemetry_collectors_pkey PRIMARY KEY (id);


--
-- Name: telemetry_config_jobs telemetry_config_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_config_jobs
    ADD CONSTRAINT telemetry_config_jobs_pkey PRIMARY KEY (id);


--
-- Name: telemetry_device_configs telemetry_device_configs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_device_configs
    ADD CONSTRAINT telemetry_device_configs_pkey PRIMARY KEY (id);


--
-- Name: telemetry_protocol_profiles telemetry_protocol_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_protocol_profiles
    ADD CONSTRAINT telemetry_protocol_profiles_pkey PRIMARY KEY (id);


--
-- Name: telemetry_protocol_profiles telemetry_protocol_profiles_profile_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_protocol_profiles
    ADD CONSTRAINT telemetry_protocol_profiles_profile_key_key UNIQUE (profile_key);


--
-- Name: telemetry_subscription_runtime telemetry_subscription_runtime_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscription_runtime
    ADD CONSTRAINT telemetry_subscription_runtime_pkey PRIMARY KEY (subscription_id);


--
-- Name: telemetry_subscription_templates telemetry_subscription_templates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscription_templates
    ADD CONSTRAINT telemetry_subscription_templates_pkey PRIMARY KEY (id);


--
-- Name: telemetry_subscriptions telemetry_subscriptions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscriptions
    ADD CONSTRAINT telemetry_subscriptions_pkey PRIMARY KEY (id);


--
-- Name: telemetry_tls_profiles telemetry_tls_profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_tls_profiles
    ADD CONSTRAINT telemetry_tls_profiles_pkey PRIMARY KEY (id);


--
-- Name: templates templates_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.templates
    ADD CONSTRAINT templates_pkey PRIMARY KEY (id);


--
-- Name: tenants tenants_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenants
    ADD CONSTRAINT tenants_pkey PRIMARY KEY (id);


--
-- Name: ticket_assignment_group_members ticket_assignment_group_members_group_id_user_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_assignment_group_members
    ADD CONSTRAINT ticket_assignment_group_members_group_id_user_id_key UNIQUE (group_id, user_id);


--
-- Name: ticket_assignment_group_members ticket_assignment_group_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_assignment_group_members
    ADD CONSTRAINT ticket_assignment_group_members_pkey PRIMARY KEY (id);


--
-- Name: ticket_assignment_groups ticket_assignment_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_assignment_groups
    ADD CONSTRAINT ticket_assignment_groups_pkey PRIMARY KEY (id);


--
-- Name: ticket_notification_attempts ticket_notification_attempts_outbox_id_attempt_no_phase_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_notification_attempts
    ADD CONSTRAINT ticket_notification_attempts_outbox_id_attempt_no_phase_key UNIQUE (outbox_id, attempt_no, phase);


--
-- Name: ticket_notification_attempts ticket_notification_attempts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_notification_attempts
    ADD CONSTRAINT ticket_notification_attempts_pkey PRIMARY KEY (id);


--
-- Name: ticket_notification_outbox ticket_notification_outbox_event_key_recipient_user_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_notification_outbox
    ADD CONSTRAINT ticket_notification_outbox_event_key_recipient_user_id_key UNIQUE (event_key, recipient_user_id);


--
-- Name: ticket_notification_outbox ticket_notification_outbox_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_notification_outbox
    ADD CONSTRAINT ticket_notification_outbox_pkey PRIMARY KEY (id);


--
-- Name: ticket_sla_clocks ticket_sla_clocks_incident_ticket_id_kind_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_clocks
    ADD CONSTRAINT ticket_sla_clocks_incident_ticket_id_kind_key UNIQUE (incident_ticket_id, kind);


--
-- Name: ticket_sla_clocks ticket_sla_clocks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_clocks
    ADD CONSTRAINT ticket_sla_clocks_pkey PRIMARY KEY (id);


--
-- Name: ticket_sla_clocks ticket_sla_clocks_service_request_id_kind_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_clocks
    ADD CONSTRAINT ticket_sla_clocks_service_request_id_kind_key UNIQUE (service_request_id, kind);


--
-- Name: ticket_sla_events ticket_sla_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_events
    ADD CONSTRAINT ticket_sla_events_pkey PRIMARY KEY (id);


--
-- Name: ticket_sla_policies ticket_sla_policies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_policies
    ADD CONSTRAINT ticket_sla_policies_pkey PRIMARY KEY (id);


--
-- Name: ticket_sla_policies ticket_sla_policies_tenant_id_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_policies
    ADD CONSTRAINT ticket_sla_policies_tenant_id_name_key UNIQUE (tenant_id, name);


--
-- Name: ticket_sla_policy_assignments ticket_sla_policy_assignments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_policy_assignments
    ADD CONSTRAINT ticket_sla_policy_assignments_pkey PRIMARY KEY (tenant_id, source_type, priority);


--
-- Name: ticket_sla_policy_versions ticket_sla_policy_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_policy_versions
    ADD CONSTRAINT ticket_sla_policy_versions_pkey PRIMARY KEY (id);


--
-- Name: ticket_sla_policy_versions ticket_sla_policy_versions_policy_id_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_policy_versions
    ADD CONSTRAINT ticket_sla_policy_versions_policy_id_version_key UNIQUE (policy_id, version);


--
-- Name: ticket_work_calendar_versions ticket_work_calendar_versions_calendar_id_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_work_calendar_versions
    ADD CONSTRAINT ticket_work_calendar_versions_calendar_id_version_key UNIQUE (calendar_id, version);


--
-- Name: ticket_work_calendar_versions ticket_work_calendar_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_work_calendar_versions
    ADD CONSTRAINT ticket_work_calendar_versions_pkey PRIMARY KEY (id);


--
-- Name: ticket_work_calendars ticket_work_calendars_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_work_calendars
    ADD CONSTRAINT ticket_work_calendars_pkey PRIMARY KEY (id);


--
-- Name: ticket_work_calendars ticket_work_calendars_tenant_id_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_work_calendars
    ADD CONSTRAINT ticket_work_calendars_tenant_id_name_key UNIQUE (tenant_id, name);


--
-- Name: topology_change_events topology_change_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_change_events
    ADD CONSTRAINT topology_change_events_pkey PRIMARY KEY (id);


--
-- Name: topology_device_icon_defaults topology_device_icon_defaults_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_device_icon_defaults
    ADD CONSTRAINT topology_device_icon_defaults_pkey PRIMARY KEY (device_type);


--
-- Name: topology_device_icon_overrides topology_device_icon_overrides_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_device_icon_overrides
    ADD CONSTRAINT topology_device_icon_overrides_pkey PRIMARY KEY (device_id);


--
-- Name: topology_device_icons topology_device_icons_object_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_device_icons
    ADD CONSTRAINT topology_device_icons_object_key_key UNIQUE (object_key);


--
-- Name: topology_device_icons topology_device_icons_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_device_icons
    ADD CONSTRAINT topology_device_icons_pkey PRIMARY KEY (id);


--
-- Name: topology_device_lldp_snapshots topology_device_lldp_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_device_lldp_snapshots
    ADD CONSTRAINT topology_device_lldp_snapshots_pkey PRIMARY KEY (device_id);


--
-- Name: topology_discovery_run_devices topology_discovery_run_devices_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_discovery_run_devices
    ADD CONSTRAINT topology_discovery_run_devices_pkey PRIMARY KEY (id);


--
-- Name: topology_discovery_runs topology_discovery_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_discovery_runs
    ADD CONSTRAINT topology_discovery_runs_pkey PRIMARY KEY (id);


--
-- Name: topology_edge_evidence topology_edge_evidence_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_edge_evidence
    ADD CONSTRAINT topology_edge_evidence_pkey PRIMARY KEY (id);


--
-- Name: topology_edge_history topology_edge_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_edge_history
    ADD CONSTRAINT topology_edge_history_pkey PRIMARY KEY (id);


--
-- Name: topology_edges topology_edges_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_edges
    ADD CONSTRAINT topology_edges_pkey PRIMARY KEY (id);


--
-- Name: topology_edges topology_edges_tenant_id_source_node_id_target_node_id_sour_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_edges
    ADD CONSTRAINT topology_edges_tenant_id_source_node_id_target_node_id_sour_key UNIQUE (tenant_id, source_node_id, target_node_id, source_interface, target_interface, relation_type);


--
-- Name: topology_group_members topology_group_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_group_members
    ADD CONSTRAINT topology_group_members_pkey PRIMARY KEY (id);


--
-- Name: topology_group_members topology_group_members_tenant_id_group_id_node_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_group_members
    ADD CONSTRAINT topology_group_members_tenant_id_group_id_node_id_key UNIQUE (tenant_id, group_id, node_id);


--
-- Name: topology_groups topology_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_groups
    ADD CONSTRAINT topology_groups_pkey PRIMARY KEY (id);


--
-- Name: topology_groups topology_groups_tenant_id_node_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_groups
    ADD CONSTRAINT topology_groups_tenant_id_node_id_key UNIQUE (tenant_id, node_id);


--
-- Name: topology_history topology_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_history
    ADD CONSTRAINT topology_history_pkey PRIMARY KEY (id);


--
-- Name: topology_layouts topology_layouts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_layouts
    ADD CONSTRAINT topology_layouts_pkey PRIMARY KEY (user_id);


--
-- Name: topology_links topology_links_link_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_links
    ADD CONSTRAINT topology_links_link_key_key UNIQUE (link_key);


--
-- Name: topology_links topology_links_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_links
    ADD CONSTRAINT topology_links_pkey PRIMARY KEY (id);


--
-- Name: topology_nodes topology_nodes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_nodes
    ADD CONSTRAINT topology_nodes_pkey PRIMARY KEY (id);


--
-- Name: topology_nodes topology_nodes_tenant_id_canonical_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_nodes
    ADD CONSTRAINT topology_nodes_tenant_id_canonical_key_key UNIQUE (tenant_id, canonical_key);


--
-- Name: topology_observations topology_observations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_observations
    ADD CONSTRAINT topology_observations_pkey PRIMARY KEY (id);


--
-- Name: topology_protocol_observations topology_protocol_observations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_protocol_observations
    ADD CONSTRAINT topology_protocol_observations_pkey PRIMARY KEY (id);


--
-- Name: topology_relations topology_relations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_relations
    ADD CONSTRAINT topology_relations_pkey PRIMARY KEY (id);


--
-- Name: topology_relations topology_relations_tenant_id_edge_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_relations
    ADD CONSTRAINT topology_relations_tenant_id_edge_id_key UNIQUE (tenant_id, edge_id);


--
-- Name: cmdb_device_interface_address_observations uq_cmdb_interface_address_observation_identity; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cmdb_device_interface_address_observations
    ADD CONSTRAINT uq_cmdb_interface_address_observation_identity PRIMARY KEY (device_id, normalized_interface_name, context_source, context_type, local_context_key, ip_address, ip_prefix_length);


--
-- Name: ipam_device_routing_contexts uq_ipam_device_routing_context_identity; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_device_routing_contexts
    ADD CONSTRAINT uq_ipam_device_routing_context_identity UNIQUE (device_id, context_source, context_type, local_context_key);


--
-- Name: ipam_fhrp_group_members uq_ipam_fhrp_group_member_interface; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_group_members
    ADD CONSTRAINT uq_ipam_fhrp_group_member_interface UNIQUE (group_id, device_id, normalized_interface_name);


--
-- Name: ipam_fhrp_group_vips uq_ipam_fhrp_group_vip_identity; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_group_vips
    ADD CONSTRAINT uq_ipam_fhrp_group_vip_identity UNIQUE (vip_id);


--
-- Name: ipam_idempotency_records uq_ipam_idempotency_records_tenant_operation_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_idempotency_records
    ADD CONSTRAINT uq_ipam_idempotency_records_tenant_operation_key UNIQUE (tenant_id, operation, idempotency_key);


--
-- Name: librenms_device_bindings uq_librenms_bindings_device; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.librenms_device_bindings
    ADD CONSTRAINT uq_librenms_bindings_device UNIQUE (device_id);


--
-- Name: telemetry_config_jobs uq_telemetry_config_jobs_tenant_idempotency; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_config_jobs
    ADD CONSTRAINT uq_telemetry_config_jobs_tenant_idempotency UNIQUE (tenant_id, idempotency_key);


--
-- Name: telemetry_device_configs uq_telemetry_device_configs_id_tenant; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_device_configs
    ADD CONSTRAINT uq_telemetry_device_configs_id_tenant UNIQUE (id, tenant_id);


--
-- Name: telemetry_device_configs uq_telemetry_device_configs_tenant_device; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_device_configs
    ADD CONSTRAINT uq_telemetry_device_configs_tenant_device UNIQUE (tenant_id, device_id);


--
-- Name: telemetry_subscription_runtime uq_telemetry_subscription_runtime_subscription_tenant; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscription_runtime
    ADD CONSTRAINT uq_telemetry_subscription_runtime_subscription_tenant UNIQUE (subscription_id, tenant_id);


--
-- Name: telemetry_subscriptions uq_telemetry_subscriptions_id_tenant; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscriptions
    ADD CONSTRAINT uq_telemetry_subscriptions_id_tenant UNIQUE (id, tenant_id);


--
-- Name: telemetry_subscription_templates uq_telemetry_templates_id_tenant; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscription_templates
    ADD CONSTRAINT uq_telemetry_templates_id_tenant UNIQUE (id, tenant_id);


--
-- Name: telemetry_subscription_templates uq_telemetry_templates_id_tenant_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscription_templates
    ADD CONSTRAINT uq_telemetry_templates_id_tenant_version UNIQUE (id, tenant_id, version);


--
-- Name: telemetry_subscription_templates uq_telemetry_templates_tenant_key_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscription_templates
    ADD CONSTRAINT uq_telemetry_templates_tenant_key_version UNIQUE (tenant_id, template_key, version);


--
-- Name: telemetry_tls_profiles uq_telemetry_tls_profiles_id_tenant; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_tls_profiles
    ADD CONSTRAINT uq_telemetry_tls_profiles_id_tenant UNIQUE (id, tenant_id);


--
-- Name: wan_link_endpoint_history uq_wan_endpoint_history_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_endpoint_history
    ADD CONSTRAINT uq_wan_endpoint_history_version UNIQUE (link_id, side, endpoint_version);


--
-- Name: wan_line_probe_samples uq_wan_line_probe_sample_context_slot; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_line_probe_samples
    ADD CONSTRAINT uq_wan_line_probe_sample_context_slot UNIQUE (context_id, scheduled_at);


--
-- Name: wan_line_quality_slots uq_wan_line_quality_slot_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_line_quality_slots
    ADD CONSTRAINT uq_wan_line_quality_slot_version UNIQUE (link_id, slot_start, configuration_version, policy_version, algorithm_version);


--
-- Name: wan_line_sla_snapshots uq_wan_line_sla_snapshot_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_line_sla_snapshots
    ADD CONSTRAINT uq_wan_line_sla_snapshot_version UNIQUE (link_id, window_key, window_start, window_end, configuration_version, policy_version, algorithm_version);


--
-- Name: wan_link_endpoints uq_wan_link_endpoint_side; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_endpoints
    ADD CONSTRAINT uq_wan_link_endpoint_side UNIQUE (link_id, side);


--
-- Name: wan_alert_rules uq_wan_rule_link_metric; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_alert_rules
    ADD CONSTRAINT uq_wan_rule_link_metric UNIQUE (link_id, metric);


--
-- Name: wan_link_samples_1m uq_wan_sample_link_time; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m
    ADD CONSTRAINT uq_wan_sample_link_time UNIQUE (link_id, sampled_at);


--
-- Name: user_resource_scopes user_resource_scopes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_resource_scopes
    ADD CONSTRAINT user_resource_scopes_pkey PRIMARY KEY (id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: users users_username_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- Name: vlan_business_bindings vlan_business_bindings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vlan_business_bindings
    ADD CONSTRAINT vlan_business_bindings_pkey PRIMARY KEY (id);


--
-- Name: vlans vlans_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vlans
    ADD CONSTRAINT vlans_pkey PRIMARY KEY (id);


--
-- Name: vrfs vrfs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vrfs
    ADD CONSTRAINT vrfs_pkey PRIMARY KEY (id);


--
-- Name: wan_alert_event_audit wan_alert_event_audit_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_alert_event_audit
    ADD CONSTRAINT wan_alert_event_audit_pkey PRIMARY KEY (id);


--
-- Name: wan_alert_events wan_alert_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_alert_events
    ADD CONSTRAINT wan_alert_events_pkey PRIMARY KEY (id);


--
-- Name: wan_alert_rules wan_alert_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_alert_rules
    ADD CONSTRAINT wan_alert_rules_pkey PRIMARY KEY (id);


--
-- Name: wan_baselines wan_baselines_link_id_direction_weekday_hour_window_days_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_baselines
    ADD CONSTRAINT wan_baselines_link_id_direction_weekday_hour_window_days_key UNIQUE (link_id, direction, weekday, hour, window_days);


--
-- Name: wan_baselines wan_baselines_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_baselines
    ADD CONSTRAINT wan_baselines_pkey PRIMARY KEY (id);


--
-- Name: wan_capacity_recommendations wan_capacity_recommendations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_capacity_recommendations
    ADD CONSTRAINT wan_capacity_recommendations_pkey PRIMARY KEY (id);


--
-- Name: wan_correlation_events wan_correlation_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_correlation_events
    ADD CONSTRAINT wan_correlation_events_pkey PRIMARY KEY (id);


--
-- Name: wan_correlation_evidence wan_correlation_evidence_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_correlation_evidence
    ADD CONSTRAINT wan_correlation_evidence_pkey PRIMARY KEY (id);


--
-- Name: wan_line_probe_samples wan_line_probe_samples_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_line_probe_samples
    ADD CONSTRAINT wan_line_probe_samples_pkey PRIMARY KEY (id);


--
-- Name: wan_line_quality_slots wan_line_quality_slots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_line_quality_slots
    ADD CONSTRAINT wan_line_quality_slots_pkey PRIMARY KEY (id);


--
-- Name: wan_line_sla_snapshots wan_line_sla_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_line_sla_snapshots
    ADD CONSTRAINT wan_line_sla_snapshots_pkey PRIMARY KEY (id);


--
-- Name: wan_link_contract_history wan_link_contract_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_contract_history
    ADD CONSTRAINT wan_link_contract_history_pkey PRIMARY KEY (id);


--
-- Name: wan_link_current_status wan_link_current_status_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_current_status
    ADD CONSTRAINT wan_link_current_status_pkey PRIMARY KEY (link_id);


--
-- Name: wan_link_endpoint_history wan_link_endpoint_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_endpoint_history
    ADD CONSTRAINT wan_link_endpoint_history_pkey PRIMARY KEY (id);


--
-- Name: wan_link_endpoints wan_link_endpoints_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_endpoints
    ADD CONSTRAINT wan_link_endpoints_pkey PRIMARY KEY (id);


--
-- Name: wan_link_group_members wan_link_group_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_group_members
    ADD CONSTRAINT wan_link_group_members_pkey PRIMARY KEY (group_id, link_id);


--
-- Name: wan_link_groups wan_link_groups_group_name_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_groups
    ADD CONSTRAINT wan_link_groups_group_name_key UNIQUE (group_name);


--
-- Name: wan_link_groups wan_link_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_groups
    ADD CONSTRAINT wan_link_groups_pkey PRIMARY KEY (id);


--
-- Name: wan_link_samples_1h wan_link_samples_1h_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1h
    ADD CONSTRAINT wan_link_samples_1h_pkey PRIMARY KEY (link_id, bucket_start);


--
-- Name: wan_link_samples_1m_partitioned wan_link_samples_1m_partitioned_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m_partitioned
    ADD CONSTRAINT wan_link_samples_1m_partitioned_pkey PRIMARY KEY (link_id, sampled_at);


--
-- Name: wan_link_samples_1m_202610 wan_link_samples_1m_202610_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m_202610
    ADD CONSTRAINT wan_link_samples_1m_202610_pkey PRIMARY KEY (link_id, sampled_at);


--
-- Name: wan_link_samples_1m_202611 wan_link_samples_1m_202611_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m_202611
    ADD CONSTRAINT wan_link_samples_1m_202611_pkey PRIMARY KEY (link_id, sampled_at);


--
-- Name: wan_link_samples_1m_202612 wan_link_samples_1m_202612_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m_202612
    ADD CONSTRAINT wan_link_samples_1m_202612_pkey PRIMARY KEY (link_id, sampled_at);


--
-- Name: wan_link_samples_1m_202701 wan_link_samples_1m_202701_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m_202701
    ADD CONSTRAINT wan_link_samples_1m_202701_pkey PRIMARY KEY (link_id, sampled_at);


--
-- Name: wan_link_samples_1m_202702 wan_link_samples_1m_202702_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m_202702
    ADD CONSTRAINT wan_link_samples_1m_202702_pkey PRIMARY KEY (link_id, sampled_at);


--
-- Name: wan_link_samples_1m wan_link_samples_1m_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_1m
    ADD CONSTRAINT wan_link_samples_1m_pkey PRIMARY KEY (id);


--
-- Name: wan_link_samples_5m wan_link_samples_5m_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_5m
    ADD CONSTRAINT wan_link_samples_5m_pkey PRIMARY KEY (link_id, bucket_start);


--
-- Name: wan_link_samples_daily wan_link_samples_daily_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_samples_daily
    ADD CONSTRAINT wan_link_samples_daily_pkey PRIMARY KEY (link_id, bucket_start);


--
-- Name: wan_link_sla_policies wan_link_sla_policies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_sla_policies
    ADD CONSTRAINT wan_link_sla_policies_pkey PRIMARY KEY (link_id);


--
-- Name: wan_link_sla_policy_history wan_link_sla_policy_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_link_sla_policy_history
    ADD CONSTRAINT wan_link_sla_policy_history_pkey PRIMARY KEY (id);


--
-- Name: wan_links wan_links_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_links
    ADD CONSTRAINT wan_links_pkey PRIMARY KEY (id);


--
-- Name: wan_maintenance_windows wan_maintenance_windows_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_maintenance_windows
    ADD CONSTRAINT wan_maintenance_windows_pkey PRIMARY KEY (id);


--
-- Name: wan_probe_binding_audit wan_probe_binding_audit_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_probe_binding_audit
    ADD CONSTRAINT wan_probe_binding_audit_pkey PRIMARY KEY (id);


--
-- Name: wan_probe_bindings wan_probe_bindings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_probe_bindings
    ADD CONSTRAINT wan_probe_bindings_pkey PRIMARY KEY (id);


--
-- Name: wan_report_runs wan_report_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_report_runs
    ADD CONSTRAINT wan_report_runs_pkey PRIMARY KEY (id);


--
-- Name: wan_retention_policies wan_retention_policies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_retention_policies
    ADD CONSTRAINT wan_retention_policies_pkey PRIMARY KEY (id);


--
-- Name: wan_retention_runs wan_retention_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.wan_retention_runs
    ADD CONSTRAINT wan_retention_runs_pkey PRIMARY KEY (id);


--
-- Name: brin_wan_samples_1m_partitioned_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX brin_wan_samples_1m_partitioned_time ON ONLY public.wan_link_samples_1m_partitioned USING brin (sampled_at);


--
-- Name: idx_alarms_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alarms_device ON public.alarms USING btree (device_id);


--
-- Name: idx_alarms_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alarms_status ON public.alarms USING btree (status);


--
-- Name: idx_alert_delivery_attempts_alert; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_delivery_attempts_alert ON public.alert_delivery_attempts USING btree (alert_id, created_at DESC);


--
-- Name: idx_alert_delivery_attempts_delivery; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_delivery_attempts_delivery ON public.alert_delivery_attempts USING btree (delivery_id, attempt_no DESC);


--
-- Name: idx_alert_delivery_attempts_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_delivery_attempts_status ON public.alert_delivery_attempts USING btree (status, created_at DESC);


--
-- Name: idx_alert_delivery_outbox_alert; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_delivery_outbox_alert ON public.alert_delivery_outbox USING btree (alert_id, created_at DESC);


--
-- Name: idx_alert_delivery_outbox_claim; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_delivery_outbox_claim ON public.alert_delivery_outbox USING btree (available_at, created_at, id) WHERE (status = ANY (ARRAY['pending'::text, 'processing'::text]));


--
-- Name: idx_alert_delivery_outbox_expired_lease; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_delivery_outbox_expired_lease ON public.alert_delivery_outbox USING btree (lease_until, id) WHERE (status = 'processing'::text);


--
-- Name: idx_alert_delivery_outbox_publish_ready; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_delivery_outbox_publish_ready ON public.alert_delivery_outbox USING btree (publish_available_at, available_at, created_at, id) WHERE (status = 'pending'::text);


--
-- Name: idx_alert_delivery_outbox_status_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_delivery_outbox_status_created ON public.alert_delivery_outbox USING btree (status, created_at DESC);


--
-- Name: idx_alert_delivery_outbox_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_delivery_outbox_tenant ON public.alert_delivery_outbox USING btree (tenant_id, status, created_at DESC);


--
-- Name: idx_alert_events_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_events_created_at ON public.alert_events USING btree (created_at);


--
-- Name: idx_alert_events_dedupe_key; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_events_dedupe_key ON public.alert_events USING btree (dedupe_key);


--
-- Name: idx_alert_events_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_events_device_id ON public.alert_events USING btree (device_id);


--
-- Name: idx_alert_events_resolved_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_events_resolved_at ON public.alert_events USING btree (resolved_at);


--
-- Name: idx_alert_mw_ends_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_mw_ends_at ON public.alert_maintenance_windows USING btree (ends_at);


--
-- Name: idx_alert_mw_starts_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_mw_starts_at ON public.alert_maintenance_windows USING btree (starts_at);


--
-- Name: idx_alert_mw_target_ip; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_mw_target_ip ON public.alert_maintenance_windows USING btree (target_ip);


--
-- Name: idx_alert_rule_history_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_rule_history_created_at ON public.alert_rule_history USING btree (created_at);


--
-- Name: idx_alert_rule_history_rule_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_rule_history_rule_id ON public.alert_rule_history USING btree (rule_id, created_at DESC);


--
-- Name: idx_alert_rule_history_settings_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_rule_history_settings_id ON public.alert_rule_history USING btree (settings_id);


--
-- Name: idx_alert_rule_history_tenant_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_rule_history_tenant_created ON public.alert_rule_history USING btree (tenant_id, created_at DESC);


--
-- Name: idx_alert_rules_enabled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_rules_enabled ON public.alert_rules USING btree (enabled);


--
-- Name: idx_alert_rules_metric_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_rules_metric_type ON public.alert_rules USING btree (metric_type);


--
-- Name: idx_alert_rules_tenant_metric; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_alert_rules_tenant_metric ON public.alert_rules USING btree (tenant_id, metric_type, enabled);


--
-- Name: idx_arp_cache_expires; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_arp_cache_expires ON public.arp_cache USING btree (expires_at);


--
-- Name: idx_arp_cache_source_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_arp_cache_source_device ON public.arp_cache USING btree (source_device_id);


--
-- Name: idx_arp_device_ip; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_arp_device_ip ON public.arp_table USING btree (device_id, ip_address);


--
-- Name: idx_arp_mac; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_arp_mac ON public.arp_table USING btree (mac_address);


--
-- Name: idx_asset_remote_desktop_profiles_asset_enabled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_asset_remote_desktop_profiles_asset_enabled ON public.asset_remote_desktop_profiles USING btree (asset_id, enabled, protocol);


--
-- Name: idx_asset_tag; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_asset_tag ON public.physical_assets USING btree (asset_tag) WHERE (asset_tag <> ''::text);


--
-- Name: idx_asset_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_asset_type ON public.physical_assets USING btree (asset_type);


--
-- Name: idx_asset_web_profiles_asset; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_asset_web_profiles_asset ON public.asset_web_access_profiles USING btree (asset_id, enabled);


--
-- Name: idx_audit_events_actor_username; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_events_actor_username ON public.audit_events USING btree (actor_username);


--
-- Name: idx_audit_events_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_events_category ON public.audit_events USING btree (category);


--
-- Name: idx_audit_events_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_events_created_at ON public.audit_events USING btree (created_at);


--
-- Name: idx_audit_events_severity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_events_severity ON public.audit_events USING btree (severity);


--
-- Name: idx_bgp_route_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_bgp_route_device ON public.bgp_route_table USING btree (device_id);


--
-- Name: idx_bgp_route_prefix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_bgp_route_prefix ON public.bgp_route_table USING btree (prefix);


--
-- Name: idx_capacity_snap_device_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_capacity_snap_device_date ON public.capacity_snapshots USING btree (device_id, snapshot_date);


--
-- Name: idx_cfg_backup_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cfg_backup_device ON public.config_backups USING btree (device_id);


--
-- Name: idx_cfg_backup_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cfg_backup_time ON public.config_backups USING btree (backup_time);


--
-- Name: idx_change_orders_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_change_orders_created_at ON public.change_orders USING btree (created_at);


--
-- Name: idx_change_orders_incident_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_change_orders_incident_id ON public.change_orders USING btree (incident_id);


--
-- Name: idx_change_orders_order_number; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_change_orders_order_number ON public.change_orders USING btree (order_number);


--
-- Name: idx_change_orders_requester; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_change_orders_requester ON public.change_orders USING btree (requester_username);


--
-- Name: idx_change_orders_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_change_orders_status ON public.change_orders USING btree (status);


--
-- Name: idx_change_validation_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_change_validation_device ON public.config_change_validation_workflows USING btree (device_id, created_at);


--
-- Name: idx_cmdb_collection_snapshots_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cmdb_collection_snapshots_status ON public.cmdb_collection_snapshots USING btree (domain, attempt_status, last_attempt_at);


--
-- Name: idx_cmdb_device_vlan_observations_site_vlan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cmdb_device_vlan_observations_site_vlan ON public.cmdb_device_vlan_observations USING btree (site_id, vlan_id, device_id);


--
-- Name: idx_cmdb_interface_addresses_device_ip; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cmdb_interface_addresses_device_ip ON public.cmdb_device_interface_address_observations USING btree (device_id, ip_address);


--
-- Name: idx_cmdb_read_versions_updated_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cmdb_read_versions_updated_at ON public.cmdb_read_versions USING btree (updated_at);


--
-- Name: idx_cmdb_vlan_port_observations_vlan_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_cmdb_vlan_port_observations_vlan_device ON public.cmdb_device_vlan_port_observations USING btree (vlan_id, device_id);


--
-- Name: idx_co_attachments_order; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_co_attachments_order ON public.change_order_control_sheet_attachments USING btree (order_id);


--
-- Name: idx_collection_status_collector_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_collection_status_collector_status ON public.device_collection_status USING btree (collector, status);


--
-- Name: idx_collection_status_last_success; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_collection_status_last_success ON public.device_collection_status USING btree (last_success_at);


--
-- Name: idx_collection_status_retry; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_collection_status_retry ON public.device_collection_status USING btree (collector, circuit_state, next_retry_at);


--
-- Name: idx_collector_sweep_completed; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_collector_sweep_completed ON public.collector_sweep_state USING btree (last_completed_at);


--
-- Name: idx_collector_task_claim; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_collector_task_claim ON public.collector_task_queue USING btree (collector, status, available_at, priority);


--
-- Name: idx_collector_task_lease; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_collector_task_lease ON public.collector_task_queue USING btree (collector, lease_until);


--
-- Name: idx_collector_worker_slot_lease; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_collector_worker_slot_lease ON public.collector_worker_slots USING btree (collector, lease_until);


--
-- Name: idx_compliance_findings_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_compliance_findings_device_id ON public.compliance_findings USING btree (device_id);


--
-- Name: idx_compliance_findings_last_seen_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_compliance_findings_last_seen_at ON public.compliance_findings USING btree (last_seen_at);


--
-- Name: idx_compliance_findings_severity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_compliance_findings_severity ON public.compliance_findings USING btree (severity);


--
-- Name: idx_compliance_findings_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_compliance_findings_status ON public.compliance_findings USING btree (status);


--
-- Name: idx_compliance_runs_started_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_compliance_runs_started_at ON public.compliance_runs USING btree (started_at);


--
-- Name: idx_config_backup_policies_enabled_priority; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_backup_policies_enabled_priority ON public.config_backup_policies USING btree (enabled, priority, name);


--
-- Name: idx_config_backup_run_devices_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_backup_run_devices_device_id ON public.config_backup_run_devices USING btree (device_id, started_at DESC);


--
-- Name: idx_config_backup_run_devices_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_backup_run_devices_run_id ON public.config_backup_run_devices USING btree (run_id, status);


--
-- Name: idx_config_backup_runs_policy_started; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_backup_runs_policy_started ON public.config_backup_runs USING btree (policy_id, started_at DESC);


--
-- Name: idx_config_backup_runs_started_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_backup_runs_started_at ON public.config_backup_runs USING btree (started_at DESC);


--
-- Name: idx_config_baselines_snapshot; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_baselines_snapshot ON public.config_baselines USING btree (snapshot_id);


--
-- Name: idx_config_compliance_scan_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_compliance_scan_device ON public.config_compliance_scan_results USING btree (device_id, created_at);


--
-- Name: idx_config_diff_cache_pair; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_diff_cache_pair ON public.config_diff_cache USING btree (device_id, snapshot_a_id, snapshot_b_id);


--
-- Name: idx_config_diff_confirmations_pair; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_diff_confirmations_pair ON public.config_diff_confirmations USING btree (device_id, snapshot_a_id, snapshot_b_id);


--
-- Name: idx_config_diff_source_links_pair; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_diff_source_links_pair ON public.config_diff_source_links USING btree (device_id, snapshot_a_id, snapshot_b_id);


--
-- Name: idx_config_drift_checked; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_drift_checked ON public.config_drift_results USING btree (checked_at);


--
-- Name: idx_config_drift_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_drift_device ON public.config_drift_results USING btree (device_id);


--
-- Name: idx_config_search_audit_actor_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_search_audit_actor_time ON public.config_search_audit USING btree (actor_username, created_at);


--
-- Name: idx_config_search_documents_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_search_documents_device ON public.config_search_documents USING btree (device_id, indexed_at);


--
-- Name: idx_config_search_objects_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_search_objects_device ON public.config_search_objects USING btree (device_id, object_type, object_key);


--
-- Name: idx_config_search_objects_snapshot; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_search_objects_snapshot ON public.config_search_objects USING btree (snapshot_id, object_type);


--
-- Name: idx_config_snapshots_dev_type_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_snapshots_dev_type_ts ON public.config_snapshots USING btree (device_id, config_type, "timestamp" DESC);


--
-- Name: idx_config_snapshots_device_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_snapshots_device_ts ON public.config_snapshots USING btree (device_id, "timestamp" DESC);


--
-- Name: idx_config_snapshots_policy_device_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_snapshots_policy_device_time ON public.config_snapshots USING btree (policy_id, device_id, "timestamp" DESC);


--
-- Name: idx_config_snapshots_storage_config; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_snapshots_storage_config ON public.config_snapshots USING btree (storage_config_id);


--
-- Name: idx_config_snapshots_storage_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_snapshots_storage_status ON public.config_snapshots USING btree (storage_status, storage_updated_at DESC);


--
-- Name: idx_config_snapshots_timestamp; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_config_snapshots_timestamp ON public.config_snapshots USING btree ("timestamp" DESC);


--
-- Name: idx_correlation_rules_enabled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_correlation_rules_enabled ON public.inspection_correlation_rules USING btree (enabled);


--
-- Name: idx_credential_sync_jobs_credential; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_credential_sync_jobs_credential ON public.credential_password_sync_jobs USING btree (credential_id, status);


--
-- Name: idx_credential_sync_targets_job; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_credential_sync_targets_job ON public.credential_password_sync_targets USING btree (job_id, device_id);


--
-- Name: idx_device_health_samples_device_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_device_health_samples_device_ts ON public.device_health_samples USING btree (device_id, ts);


--
-- Name: idx_device_health_samples_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_device_health_samples_ts ON public.device_health_samples USING btree (ts);


--
-- Name: idx_device_telemetry_hourly_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_device_telemetry_hourly_device_id ON public.device_telemetry_hourly USING btree (device_id);


--
-- Name: idx_device_telemetry_hourly_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_device_telemetry_hourly_ts ON public.device_telemetry_hourly USING btree (ts_hour);


--
-- Name: idx_device_telemetry_samples_dev_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_device_telemetry_samples_dev_ts ON public.device_telemetry_samples USING btree (device_id, ts);


--
-- Name: idx_device_telemetry_samples_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_device_telemetry_samples_ts ON public.device_telemetry_samples USING btree (ts);


--
-- Name: idx_device_types_model_vendor; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_device_types_model_vendor ON public.device_types USING btree (model, vendor);


--
-- Name: idx_devices_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_devices_asset_id ON public.devices USING btree (asset_id);


--
-- Name: idx_devices_credential; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_devices_credential ON public.devices USING btree (credential_id);


--
-- Name: idx_devices_device_group_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_devices_device_group_id ON public.devices USING btree (device_group_id);


--
-- Name: idx_devices_ha_cluster; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_devices_ha_cluster ON public.devices USING btree (ha_cluster_id);


--
-- Name: idx_devices_ip_address; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_devices_ip_address ON public.devices USING btree (ip_address);


--
-- Name: idx_devices_site; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_devices_site ON public.devices USING btree (site);


--
-- Name: idx_devices_snmp_metric_profile_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_devices_snmp_metric_profile_id ON public.devices USING btree (snmp_metric_profile_id);


--
-- Name: idx_devices_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_devices_status ON public.devices USING btree (status);


--
-- Name: idx_diff_reports_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_diff_reports_device ON public.config_diff_reports USING btree (device_id, generated_at);


--
-- Name: idx_disc_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_disc_status ON public.discovery_jobs USING btree (status);


--
-- Name: idx_discovery_observations_key; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_discovery_observations_key ON public.discovery_observations USING btree (observed_type, observed_key);


--
-- Name: idx_discovery_observations_run; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_discovery_observations_run ON public.discovery_observations USING btree (run_id);


--
-- Name: idx_discovery_runs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_discovery_runs_status ON public.discovery_runs USING btree (status);


--
-- Name: idx_edr_exec_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_edr_exec_status ON public.execution_device_results USING btree (execution_id, status);


--
-- Name: idx_edr_execution_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_edr_execution_id ON public.execution_device_results USING btree (execution_id);


--
-- Name: idx_endpoint_history_ip; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_endpoint_history_ip ON public.endpoint_history USING btree (ip);


--
-- Name: idx_endpoint_history_mac; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_endpoint_history_mac ON public.endpoint_history USING btree (mac);


--
-- Name: idx_events_type_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_events_type_time ON public.events USING btree (event_type, event_time);


--
-- Name: idx_golden_baselines_enabled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_golden_baselines_enabled ON public.config_golden_baselines USING btree (enabled, updated_at);


--
-- Name: idx_host_resource_samples_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_host_resource_samples_ts ON public.host_resource_samples USING btree (ts);


--
-- Name: idx_inspection_items_cat; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inspection_items_cat ON public.inspection_items USING btree (category);


--
-- Name: idx_inspection_results_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inspection_results_device_id ON public.inspection_results USING btree (device_id);


--
-- Name: idx_inspection_results_health_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inspection_results_health_status ON public.inspection_results USING btree (health_status);


--
-- Name: idx_inspection_results_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inspection_results_run_id ON public.inspection_results USING btree (run_id);


--
-- Name: idx_inspection_runs_schedule_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inspection_runs_schedule_id ON public.inspection_runs USING btree (schedule_id);


--
-- Name: idx_inspection_runs_started_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inspection_runs_started_at ON public.inspection_runs USING btree (started_at);


--
-- Name: idx_inspection_runs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inspection_runs_status ON public.inspection_runs USING btree (status);


--
-- Name: idx_inspection_schedules_enabled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inspection_schedules_enabled ON public.inspection_schedules USING btree (enabled);


--
-- Name: idx_interface_telemetry_1m_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_interface_telemetry_1m_ts ON public.interface_telemetry_1m USING btree (ts_minute);


--
-- Name: idx_interface_telemetry_raw_dev_intf_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_interface_telemetry_raw_dev_intf_ts ON public.interface_telemetry_raw USING btree (device_id, interface_name, ts);


--
-- Name: idx_interface_telemetry_raw_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_interface_telemetry_raw_ts ON public.interface_telemetry_raw USING btree (ts);


--
-- Name: idx_interfaces_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_interfaces_device_id ON public.interfaces USING btree (device_id);


--
-- Name: idx_interfaces_device_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_interfaces_device_name ON public.interfaces USING btree (device_id, interface_name);


--
-- Name: idx_interfaces_mac; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_interfaces_mac ON public.interfaces USING btree (mac_address);


--
-- Name: idx_ip_addr_unique; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_ip_addr_unique ON public.ip_addresses USING btree (subnet_id, address);


--
-- Name: idx_ip_addresses_address_space; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ip_addresses_address_space ON public.ip_addresses USING btree (address_space_id, address_inet);


--
-- Name: idx_ip_addresses_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ip_addresses_device_id ON public.ip_addresses USING btree (device_id);


--
-- Name: idx_ip_addresses_inet; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ip_addresses_inet ON public.ip_addresses USING btree (tenant_id, vrf_id, address_inet);


--
-- Name: idx_ip_addresses_interface_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ip_addresses_interface_id ON public.ip_addresses USING btree (interface_id);


--
-- Name: idx_ip_addresses_subnet_status_address; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ip_addresses_subnet_status_address ON public.ip_addresses USING btree (subnet_id, status, address);


--
-- Name: idx_ip_inventory_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ip_inventory_device_id ON public.ip_inventory USING btree (device_id);


--
-- Name: idx_ip_inventory_device_vrf; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ip_inventory_device_vrf ON public.ip_inventory USING btree (device_id, vrf_name);


--
-- Name: idx_ip_inventory_ip; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ip_inventory_ip ON public.ip_inventory USING btree (ip);


--
-- Name: idx_ip_subnets_network; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_ip_subnets_network ON public.ip_subnets USING btree (network, prefix_len);


--
-- Name: idx_ipam_current_endpoint_observations_ip; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_current_endpoint_observations_ip ON public.ipam_current_endpoint_observations USING btree (ip_address);


--
-- Name: idx_ipam_current_fdb_observations_mac_vlan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_current_fdb_observations_mac_vlan ON public.ipam_current_fdb_observations USING btree (mac_address, vlan_key);


--
-- Name: idx_ipam_current_fhrp_observations_vip; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_current_fhrp_observations_vip ON public.ipam_current_fhrp_observations USING btree (virtual_ip_key) WHERE (virtual_ip_key <> ''::text);


--
-- Name: idx_ipam_device_routing_contexts_space_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_device_routing_contexts_space_status ON public.ipam_device_routing_contexts USING btree (address_space_id, status, device_id);


--
-- Name: idx_ipam_dhcp_mac; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_dhcp_mac ON public.ipam_dhcp_leases USING btree (mac_address);


--
-- Name: idx_ipam_dhcp_tenant_address; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_dhcp_tenant_address ON public.ipam_dhcp_leases USING btree (tenant_id, address);


--
-- Name: idx_ipam_fhrp_group_members_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_fhrp_group_members_device ON public.ipam_fhrp_group_members USING btree (device_id, normalized_interface_name);


--
-- Name: idx_ipam_fhrp_group_members_group; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_fhrp_group_members_group ON public.ipam_fhrp_group_members USING btree (group_id, status);


--
-- Name: idx_ipam_fhrp_group_vips_group; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_fhrp_group_vips_group ON public.ipam_fhrp_group_vips USING btree (group_id, vip_id);


--
-- Name: idx_ipam_fhrp_groups_space_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_fhrp_groups_space_status ON public.ipam_fhrp_groups USING btree (address_space_id, status, protocol);


--
-- Name: idx_ipam_leases_pool_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_leases_pool_state ON public.ipam_dhcp_leases USING btree (pool_id, lease_state);


--
-- Name: idx_ipam_leases_scope_pool_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_leases_scope_pool_state ON public.ipam_dhcp_leases USING btree (address_space_id, pool_id, lease_state);


--
-- Name: idx_ipam_leases_space_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_leases_space_state ON public.ipam_dhcp_leases USING btree (address_space_id, lease_state);


--
-- Name: idx_ipam_pools_prefix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_pools_prefix ON public.ipam_pools USING btree (prefix_id);


--
-- Name: idx_ipam_pools_space_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_pools_space_status ON public.ipam_pools USING btree (address_space_id, status);


--
-- Name: idx_ipam_vips_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_vips_device ON public.ipam_vips USING btree (device_id);


--
-- Name: idx_ipam_vips_space; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_vips_space ON public.ipam_vips USING btree (address_space_id, status);


--
-- Name: idx_ipam_vips_space_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_ipam_vips_space_status ON public.ipam_vips USING btree (address_space_id, status);


--
-- Name: idx_job_events_job_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_job_events_job_time ON public.job_events USING btree (job_id, created_at);


--
-- Name: idx_job_steps_job; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_job_steps_job ON public.job_steps USING btree (job_id, step_order);


--
-- Name: idx_job_targets_device_lock; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_job_targets_device_lock ON public.job_targets USING btree (target_type, target_id, status);


--
-- Name: idx_job_targets_job_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_job_targets_job_status ON public.job_targets USING btree (job_id, status);


--
-- Name: idx_jobs_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_jobs_created_at ON public.jobs USING btree (created_at DESC);


--
-- Name: idx_jobs_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_jobs_device_id ON public.jobs USING btree (device_id);


--
-- Name: idx_jobs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_jobs_status ON public.jobs USING btree (status);


--
-- Name: idx_librenms_bindings_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_librenms_bindings_device ON public.librenms_device_bindings USING btree (device_id);


--
-- Name: idx_librenms_bindings_instance_sync_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_librenms_bindings_instance_sync_state ON public.librenms_device_bindings USING btree (instance_id, desired_state, sync_status);


--
-- Name: idx_librenms_bindings_poller_group; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_librenms_bindings_poller_group ON public.librenms_device_bindings USING btree (instance_id, poller_group, desired_state);


--
-- Name: idx_librenms_bindings_tenant_asset_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_librenms_bindings_tenant_asset_device ON public.librenms_device_bindings USING btree (tenant_id, asset_id, device_id);


--
-- Name: idx_librenms_instances_enabled_health; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_librenms_instances_enabled_health ON public.librenms_instances USING btree (enabled, health_state, updated_at DESC);


--
-- Name: idx_links_last_seen; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_links_last_seen ON public.links USING btree (last_seen);


--
-- Name: idx_links_link_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_links_link_key ON public.links USING btree (link_key);


--
-- Name: idx_links_source_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_links_source_target ON public.links USING btree (source_device_id, target_device_id);


--
-- Name: idx_mac_address; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_mac_address ON public.mac_table USING btree (mac_address);


--
-- Name: idx_mac_change_ip; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_mac_change_ip ON public.mac_change_log USING btree (ip);


--
-- Name: idx_mac_change_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_mac_change_time ON public.mac_change_log USING btree (detected_at DESC);


--
-- Name: idx_mac_device_vlan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_mac_device_vlan ON public.mac_table USING btree (device_id, vlan_id);


--
-- Name: idx_monitoring_assignments_asset; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_monitoring_assignments_asset ON public.monitoring_collection_assignments USING btree (asset_id, enabled);


--
-- Name: idx_monitoring_assignments_collector; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_monitoring_assignments_collector ON public.monitoring_collection_assignments USING btree (collector_id, enabled);


--
-- Name: idx_monitoring_incident_alerts_alert; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_monitoring_incident_alerts_alert ON public.monitoring_incident_alerts USING btree (alert_id);


--
-- Name: idx_monitoring_incident_timeline_incident; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_monitoring_incident_timeline_incident ON public.monitoring_incident_timeline USING btree (incident_id, created_at);


--
-- Name: idx_monitoring_incidents_site; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_monitoring_incidents_site ON public.monitoring_incidents USING btree (site, status);


--
-- Name: idx_monitoring_incidents_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_monitoring_incidents_status ON public.monitoring_incidents USING btree (status, updated_at);


--
-- Name: idx_monitoring_shadow_asset_metric; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_monitoring_shadow_asset_metric ON public.monitoring_shadow_comparisons USING btree (asset_id, metric_key, sampled_at);


--
-- Name: idx_monitoring_snapshots_lkg; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_monitoring_snapshots_lkg ON public.monitoring_target_snapshots USING btree (collector_id, is_last_known_good);


--
-- Name: idx_neighbors_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_neighbors_device ON public.neighbor_table USING btree (device_id);


--
-- Name: idx_neighbors_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_neighbors_name ON public.neighbor_table USING btree (neighbor_hostname);


--
-- Name: idx_network_endpoints_active_seen_ip; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_network_endpoints_active_seen_ip ON public.network_endpoints USING btree (is_active, last_seen, ip);


--
-- Name: idx_notification_smtp_configs_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_notification_smtp_configs_tenant ON public.notification_smtp_configs USING btree (tenant_id, enabled);


--
-- Name: idx_nsot_collection_templates_builtin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_nsot_collection_templates_builtin ON public.nsot_collection_templates USING btree (builtin, updated_at);


--
-- Name: idx_odf_frames_site_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_odf_frames_site_id ON public.odf_frames USING btree (site_id);


--
-- Name: idx_odf_ports_a_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_odf_ports_a_device ON public.odf_ports USING btree (a_device_id);


--
-- Name: idx_odf_ports_frame_tray_port; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_odf_ports_frame_tray_port ON public.odf_ports USING btree (frame_id, tray_no, port_no);


--
-- Name: idx_odf_ports_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_odf_ports_status ON public.odf_ports USING btree (frame_id, status);


--
-- Name: idx_odf_ports_z_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_odf_ports_z_device ON public.odf_ports USING btree (z_device_id);


--
-- Name: idx_odf_trays_frame_no; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_odf_trays_frame_no ON public.odf_trays USING btree (frame_id, tray_no);


--
-- Name: idx_outbound_probe_targets_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_outbound_probe_targets_tenant_id ON public.outbound_probe_targets USING btree (tenant_id);


--
-- Name: idx_pam_req_asset; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pam_req_asset ON public.pam_access_requests USING btree (asset_id);


--
-- Name: idx_pam_req_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pam_req_status ON public.pam_access_requests USING btree (status);


--
-- Name: idx_pam_session_tokens_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pam_session_tokens_asset_id ON public.pam_session_tokens USING btree (asset_id);


--
-- Name: idx_pam_sessions_asset; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pam_sessions_asset ON public.pam_sessions USING btree (asset_id);


--
-- Name: idx_pam_sessions_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pam_sessions_created ON public.pam_sessions USING btree (created_at);


--
-- Name: idx_pam_sessions_remote_desktop_lease; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pam_sessions_remote_desktop_lease ON public.pam_sessions USING btree (status, remote_desktop_lease_until) WHERE (remote_desktop_protocol <> ''::text);


--
-- Name: idx_pam_sessions_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pam_sessions_status ON public.pam_sessions USING btree (status);


--
-- Name: idx_pam_sessions_storage_config; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pam_sessions_storage_config ON public.pam_sessions USING btree (storage_config_id);


--
-- Name: idx_pam_sessions_storage_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pam_sessions_storage_status ON public.pam_sessions USING btree (storage_status, storage_updated_at DESC);


--
-- Name: idx_pam_sessions_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pam_sessions_user ON public.pam_sessions USING btree (requester_username);


--
-- Name: idx_pam_token_exp; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pam_token_exp ON public.pam_session_tokens USING btree (expires_at);


--
-- Name: idx_path_meas_ips; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_path_meas_ips ON public.path_measurements USING btree (src_ip, dst_ip);


--
-- Name: idx_path_meas_trace; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_path_meas_trace ON public.path_measurements USING btree (trace_id);


--
-- Name: idx_perf_device_metric; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_perf_device_metric ON public.performance_metrics USING btree (device_id, metric_name);


--
-- Name: idx_perf_timestamp; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_perf_timestamp ON public.performance_metrics USING btree ("timestamp");


--
-- Name: idx_physical_assets_site_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_physical_assets_site_id ON public.physical_assets USING btree (site_id);


--
-- Name: idx_playbook_executions_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_playbook_executions_created_at ON public.playbook_executions USING btree (created_at DESC);


--
-- Name: idx_playbook_executions_scenario; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_playbook_executions_scenario ON public.playbook_executions USING btree (scenario_id);


--
-- Name: idx_playbook_executions_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_playbook_executions_status ON public.playbook_executions USING btree (status);


--
-- Name: idx_prefix_class_history_prefix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_prefix_class_history_prefix ON public.prefix_classification_history USING btree (prefix_id, created_at);


--
-- Name: idx_prefix_observations_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_prefix_observations_active ON public.prefix_observations USING btree (prefix_id, is_active, last_seen_at);


--
-- Name: idx_prefixes_address_space; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_prefixes_address_space ON public.prefixes USING btree (address_space_id, prefix_cidr);


--
-- Name: idx_prefixes_cidr_gist; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_prefixes_cidr_gist ON public.prefixes USING gist (prefix_cidr inet_ops);


--
-- Name: idx_prefixes_gateway_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_prefixes_gateway_device_id ON public.prefixes USING btree (gateway_device_id);


--
-- Name: idx_prefixes_gateway_interface_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_prefixes_gateway_interface_id ON public.prefixes USING btree (gateway_interface_id);


--
-- Name: idx_prefixes_prefix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_prefixes_prefix ON public.prefixes USING btree (prefix);


--
-- Name: idx_prefixes_site_status_prefix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_prefixes_site_status_prefix ON public.prefixes USING btree (site_id, status, prefix);


--
-- Name: idx_prefixes_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_prefixes_tenant ON public.prefixes USING btree (tenant_id);


--
-- Name: idx_prefixes_vrf_prefix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_prefixes_vrf_prefix ON public.prefixes USING btree (vrf_id, prefix);


--
-- Name: idx_protocol_peer_state_device_metric; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_protocol_peer_state_device_metric ON public.protocol_peer_state USING btree (device_id, metric_type);


--
-- Name: idx_pwd_reset_username; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_pwd_reset_username ON public.password_reset_codes USING btree (username);


--
-- Name: idx_rack_devices_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_rack_devices_asset_id ON public.rack_devices USING btree (asset_id);


--
-- Name: idx_rack_devices_device_type_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_rack_devices_device_type_id ON public.rack_devices USING btree (device_type_id);


--
-- Name: idx_rack_devices_rack_asset; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_rack_devices_rack_asset ON public.rack_devices USING btree (rack_id, asset_id);


--
-- Name: idx_rack_devices_rack_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_rack_devices_rack_id ON public.rack_devices USING btree (rack_id);


--
-- Name: idx_rack_types_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_rack_types_name ON public.rack_types USING btree (name);


--
-- Name: idx_racks_name_dc; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_racks_name_dc ON public.racks USING btree (name, datacenter);


--
-- Name: idx_racks_site_floor; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_racks_site_floor ON public.racks USING btree (site_id, floor);


--
-- Name: idx_racks_site_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_racks_site_id ON public.racks USING btree (site_id);


--
-- Name: idx_racks_summary_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_racks_summary_scope ON public.racks USING btree (site_id, floor, room, "row", status);


--
-- Name: idx_reconciliation_actions_finding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_reconciliation_actions_finding ON public.reconciliation_actions USING btree (finding_id);


--
-- Name: idx_reconciliation_findings_run_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_reconciliation_findings_run_status ON public.reconciliation_findings USING btree (run_id, status);


--
-- Name: idx_reconciliation_findings_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_reconciliation_findings_type ON public.reconciliation_findings USING btree (finding_type);


--
-- Name: idx_route_cache_device_prefix; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_route_cache_device_prefix ON public.route_cache USING btree (device_id, prefix);


--
-- Name: idx_routes_destination; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routes_destination ON public.route_table USING btree (destination);


--
-- Name: idx_routes_device_vrf; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routes_device_vrf ON public.route_table USING btree (device_id, vrf_name);


--
-- Name: idx_routing_neigh_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routing_neigh_device ON public.routing_neighbors USING btree (device_id);


--
-- Name: idx_routing_neigh_proto; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routing_neigh_proto ON public.routing_neighbors USING btree (protocol);


--
-- Name: idx_saved_config_searches_owner; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_saved_config_searches_owner ON public.saved_config_searches USING btree (owner_username, updated_at);


--
-- Name: idx_scheduled_jobs_enabled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_scheduled_jobs_enabled ON public.scheduled_jobs USING btree (enabled);


--
-- Name: idx_scheduled_jobs_job_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_scheduled_jobs_job_type ON public.scheduled_jobs USING btree (job_type);


--
-- Name: idx_scheduled_jobs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_scheduled_jobs_status ON public.scheduled_jobs USING btree (status);


--
-- Name: idx_scheduler_locks_expires; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_scheduler_locks_expires ON public.scheduler_locks USING btree (expires_at);


--
-- Name: idx_scripts_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_scripts_status ON public.scripts USING btree (status);


--
-- Name: idx_scripts_updated_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_scripts_updated_at ON public.scripts USING btree (updated_at DESC);


--
-- Name: idx_search_index_jobs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_search_index_jobs_status ON public.config_search_index_jobs USING btree (status, created_at);


--
-- Name: idx_search_object_history; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_search_object_history ON public.config_search_objects USING btree (object_type, object_key, first_seen_at, last_seen_at);


--
-- Name: idx_sessions_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sessions_created_at ON public.sessions USING btree (created_at);


--
-- Name: idx_sites_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sites_tenant ON public.sites USING btree (tenant_id);


--
-- Name: idx_snmp_counter_samples_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_counter_samples_ts ON public.snmp_metric_counter_samples USING btree (sampled_at);


--
-- Name: idx_snmp_device_discoveries_identity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_device_discoveries_identity ON public.snmp_device_discoveries USING btree (vendor, platform, model);


--
-- Name: idx_snmp_device_discoveries_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_device_discoveries_status ON public.snmp_device_discoveries USING btree (status, updated_at);


--
-- Name: idx_snmp_hw_capabilities_device_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_hw_capabilities_device_status ON public.snmp_hardware_capabilities USING btree (device_id, last_status, component_class);


--
-- Name: idx_snmp_hw_discovery_runs_device_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_hw_discovery_runs_device_time ON public.snmp_hardware_discovery_runs USING btree (device_id, started_at DESC);


--
-- Name: idx_snmp_hw_discovery_runs_scope_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_hw_discovery_runs_scope_time ON public.snmp_hardware_discovery_runs USING btree (device_id, source_type, component_class, started_at DESC);


--
-- Name: idx_snmp_hw_sensors_device_class_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_hw_sensors_device_class_state ON public.snmp_hardware_sensors USING btree (device_id, component_class, lifecycle_status, enabled);


--
-- Name: idx_snmp_hw_sensors_native_poll; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_hw_sensors_native_poll ON public.snmp_hardware_sensors USING btree (device_id, data_origin, last_sample_at DESC);


--
-- Name: idx_snmp_hw_sensors_scope_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_hw_sensors_scope_state ON public.snmp_hardware_sensors USING btree (device_id, source_type, component_class, lifecycle_status);


--
-- Name: idx_snmp_interface_counter_samples_ts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_interface_counter_samples_ts ON public.snmp_interface_counter_samples USING btree (sampled_at);


--
-- Name: idx_snmp_librenms_rules_vendor_platform; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_librenms_rules_vendor_platform ON public.snmp_librenms_rules USING btree (vendor, platform, rule_status);


--
-- Name: idx_snmp_metric_profiles_model; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_metric_profiles_model ON public.snmp_metric_profiles USING btree (vendor_key, model_key);


--
-- Name: idx_snmp_metric_profiles_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_metric_profiles_scope ON public.snmp_metric_profiles USING btree (vendor_key, platform_key, model_key, scope_priority);


--
-- Name: idx_snmp_metric_profiles_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_metric_profiles_source ON public.snmp_metric_profiles USING btree (source, official_preset_id);


--
-- Name: idx_snmp_mib_items_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mib_items_hash ON public.snmp_mib_import_items USING btree (sha256);


--
-- Name: idx_snmp_mib_items_run; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mib_items_run ON public.snmp_mib_import_items USING btree (run_id, status);


--
-- Name: idx_snmp_mib_items_source_path; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mib_items_source_path ON public.snmp_mib_import_items USING btree (source_id, relative_path);


--
-- Name: idx_snmp_mib_items_vendor; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mib_items_vendor ON public.snmp_mib_import_items USING btree (vendor_key, status);


--
-- Name: idx_snmp_mib_nodes_mib; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mib_nodes_mib ON public.snmp_mib_nodes USING btree (mib_id);


--
-- Name: idx_snmp_mib_nodes_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mib_nodes_name ON public.snmp_mib_nodes USING btree (node_name);


--
-- Name: idx_snmp_mib_nodes_name_lower; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mib_nodes_name_lower ON public.snmp_mib_nodes USING btree (lower(node_name));


--
-- Name: idx_snmp_mib_nodes_oid; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mib_nodes_oid ON public.snmp_mib_nodes USING btree (oid);


--
-- Name: idx_snmp_mib_runs_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mib_runs_source ON public.snmp_mib_import_runs USING btree (source_id, started_at);


--
-- Name: idx_snmp_mib_runs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mib_runs_status ON public.snmp_mib_import_runs USING btree (status, started_at);


--
-- Name: idx_snmp_mib_sources_lookup; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mib_sources_lookup ON public.snmp_mib_sources USING btree (source_type, source_name, source_commit);


--
-- Name: idx_snmp_mibs_builtin_identity; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_snmp_mibs_builtin_identity ON public.snmp_mibs USING btree (lower(TRIM(BOTH FROM name)), lower(TRIM(BOTH FROM vendor)), lower(TRIM(BOTH FROM filename))) WHERE ((source_type = 'builtin'::text) AND (is_active = 1));


--
-- Name: idx_snmp_mibs_librenms_path; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_snmp_mibs_librenms_path ON public.snmp_mibs USING btree (source_id, relative_path) WHERE ((source_type = 'librenms'::text) AND (is_active = 1) AND (relative_path <> ''::text));


--
-- Name: idx_snmp_mibs_module_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mibs_module_name ON public.snmp_mibs USING btree (name);


--
-- Name: idx_snmp_mibs_parse_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mibs_parse_status ON public.snmp_mibs USING btree (parse_status, is_active);


--
-- Name: idx_snmp_mibs_sha256; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mibs_sha256 ON public.snmp_mibs USING btree (sha256);


--
-- Name: idx_snmp_mibs_source_path; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mibs_source_path ON public.snmp_mibs USING btree (source_id, relative_path);


--
-- Name: idx_snmp_mibs_vendor; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_mibs_vendor ON public.snmp_mibs USING btree (vendor);


--
-- Name: idx_snmp_module_variants_module; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_module_variants_module ON public.snmp_module_variants USING btree (module_id);


--
-- Name: idx_snmp_module_variants_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_snmp_module_variants_scope ON public.snmp_module_variants USING btree (module_id, status, enabled);


--
-- Name: idx_storage_usage_bindings_provider; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_storage_usage_bindings_provider ON public.storage_usage_bindings USING btree (provider_id);


--
-- Name: idx_tag_assignments_resource; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tag_assignments_resource ON public.tag_assignments USING btree (resource_type, resource_id);


--
-- Name: idx_tag_assignments_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tag_assignments_source ON public.tag_assignments USING btree (source_type);


--
-- Name: idx_tag_assignments_tag; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tag_assignments_tag ON public.tag_assignments USING btree (tag_id);


--
-- Name: idx_tag_definitions_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tag_definitions_active ON public.tag_definitions USING btree (is_active);


--
-- Name: idx_tag_definitions_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tag_definitions_category ON public.tag_definitions USING btree (category);


--
-- Name: idx_tag_definitions_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tag_definitions_source ON public.tag_definitions USING btree (source_type);


--
-- Name: idx_tag_history_resource; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tag_history_resource ON public.tag_assignment_history USING btree (resource_type, resource_id);


--
-- Name: idx_tag_history_tag; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tag_history_tag ON public.tag_assignment_history USING btree (tag_id);


--
-- Name: idx_template_profiles_template; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_template_profiles_template ON public.config_template_parameter_profiles USING btree (template_id, updated_at);


--
-- Name: idx_template_render_history_template; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_template_render_history_template ON public.config_template_render_history USING btree (template_id, created_at);


--
-- Name: idx_template_reviews_template; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_template_reviews_template ON public.config_template_reviews USING btree (template_id, reviewed_at);


--
-- Name: idx_template_task_drafts_creator; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_template_task_drafts_creator ON public.config_template_task_drafts USING btree (created_by, created_at);


--
-- Name: idx_template_tests_template; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_template_tests_template ON public.config_template_tests USING btree (template_id, template_version);


--
-- Name: idx_template_versions_template; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_template_versions_template ON public.config_template_versions USING btree (template_id, created_at);


--
-- Name: idx_topo_links_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_topo_links_key ON public.topology_links USING btree (link_key);


--
-- Name: idx_topo_links_source_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topo_links_source_target ON public.topology_links USING btree (source_device_id, target_device_id);


--
-- Name: idx_topo_links_src_intf; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topo_links_src_intf ON public.topology_links USING btree (source_interface_id);


--
-- Name: idx_topo_links_target_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topo_links_target_device_id ON public.topology_links USING btree (target_device_id);


--
-- Name: idx_topo_links_tgt_intf; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topo_links_tgt_intf ON public.topology_links USING btree (target_interface_id);


--
-- Name: idx_topology_layouts_updated_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_layouts_updated_at ON public.topology_layouts USING btree (updated_at);


--
-- Name: idx_topology_links_kind; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_links_kind ON public.topology_links USING btree (link_kind);


--
-- Name: idx_topology_links_sites; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_links_sites ON public.topology_links USING btree (source_site_id, target_site_id);


--
-- Name: idx_topology_links_status_last_seen; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_links_status_last_seen ON public.topology_links USING btree (status, last_seen);


--
-- Name: idx_topology_obs_collected_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_obs_collected_at ON public.topology_observations USING btree (collected_at);


--
-- Name: idx_topology_obs_match_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_obs_match_status ON public.topology_observations USING btree (match_status, source_site_id);


--
-- Name: idx_topology_obs_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_obs_target ON public.topology_observations USING btree (target_device_id);


--
-- Name: idx_topology_obs_target_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_obs_target_source ON public.topology_observations USING btree (target_device_id, source_device_id);


--
-- Name: idx_topology_obs_unique; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX idx_topology_obs_unique ON public.topology_observations USING btree (source_device_id, source_port_normalized, neighbor_name_normalized, target_device_id, target_port_normalized, protocol);


--
-- Name: idx_topology_observations_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_observations_active ON public.topology_observations USING btree (source_device_id, is_active, last_seen_at);


--
-- Name: idx_topology_observations_run_collected; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_observations_run_collected ON public.topology_observations USING btree (discovery_run_id, collected_at);


--
-- Name: idx_topology_run_devices_device_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_run_devices_device_id ON public.topology_discovery_run_devices USING btree (device_id);


--
-- Name: idx_topology_run_devices_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_run_devices_run_id ON public.topology_discovery_run_devices USING btree (run_id);


--
-- Name: idx_topology_run_devices_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_run_devices_status ON public.topology_discovery_run_devices USING btree (run_id, status);


--
-- Name: idx_topology_runs_lease; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_runs_lease ON public.topology_discovery_runs USING btree (status, lease_expires_at);


--
-- Name: idx_topology_runs_site_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_runs_site_status ON public.topology_discovery_runs USING btree (site_id, status);


--
-- Name: idx_topology_runs_started_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_runs_started_at ON public.topology_discovery_runs USING btree (started_at);


--
-- Name: idx_topology_runs_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_topology_runs_status ON public.topology_discovery_runs USING btree (status);


--
-- Name: idx_vlan_business_lookup; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vlan_business_lookup ON public.vlan_business_bindings USING btree (site_id, vrf_id, vlan_id, status);


--
-- Name: idx_vlans_discovery_freshness; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vlans_discovery_freshness ON public.vlans USING btree (last_discovered_at, discovery_source);


--
-- Name: idx_vlans_site_vlan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vlans_site_vlan ON public.vlans USING btree (site_id, vlan_id);


--
-- Name: idx_vlans_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vlans_tenant ON public.vlans USING btree (tenant_id);


--
-- Name: idx_vrfs_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vrfs_tenant ON public.vrfs USING btree (tenant_id);


--
-- Name: idx_wan_alert_audit_event; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_alert_audit_event ON public.wan_alert_event_audit USING btree (event_id, created_at DESC);


--
-- Name: idx_wan_baselines_link_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_baselines_link_time ON public.wan_baselines USING btree (link_id, weekday, hour);


--
-- Name: idx_wan_capacity_link_period; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_capacity_link_period ON public.wan_capacity_recommendations USING btree (link_id, period_end DESC);


--
-- Name: idx_wan_correlation_evidence_event; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_correlation_evidence_event ON public.wan_correlation_evidence USING btree (event_id, observed_at);


--
-- Name: idx_wan_correlation_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_correlation_time ON public.wan_correlation_events USING btree (status, starts_at DESC);


--
-- Name: idx_wan_endpoint_history_tenant_link_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_endpoint_history_tenant_link_time ON public.wan_link_endpoint_history USING btree (tenant_id, link_id, valid_from DESC);


--
-- Name: idx_wan_events_direction; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_events_direction ON public.wan_alert_events USING btree (link_id, direction, started_at DESC);


--
-- Name: idx_wan_events_link_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_events_link_time ON public.wan_alert_events USING btree (link_id, started_at DESC);


--
-- Name: idx_wan_events_status_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_events_status_time ON public.wan_alert_events USING btree (status, started_at DESC);


--
-- Name: idx_wan_group_members_link; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_group_members_link ON public.wan_link_group_members USING btree (link_id);


--
-- Name: idx_wan_line_probe_samples_context_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_line_probe_samples_context_time ON public.wan_line_probe_samples USING btree (context_id, scheduled_at DESC);


--
-- Name: idx_wan_line_probe_samples_link_purpose_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_line_probe_samples_link_purpose_time ON public.wan_line_probe_samples USING btree (link_id, purpose, scheduled_at DESC);


--
-- Name: idx_wan_line_probe_samples_target_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_line_probe_samples_target_time ON public.wan_line_probe_samples USING btree (tenant_id, target_id, scheduled_at DESC);


--
-- Name: idx_wan_line_probe_samples_tenant_link_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_line_probe_samples_tenant_link_time ON public.wan_line_probe_samples USING btree (tenant_id, link_id, scheduled_at DESC);


--
-- Name: idx_wan_line_quality_slots_tenant_link_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_line_quality_slots_tenant_link_time ON public.wan_line_quality_slots USING btree (tenant_id, link_id, slot_start DESC);


--
-- Name: idx_wan_line_sla_snapshots_tenant_link_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_line_sla_snapshots_tenant_link_time ON public.wan_line_sla_snapshots USING btree (tenant_id, link_id, window_end DESC);


--
-- Name: idx_wan_link_contract_history_link; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_link_contract_history_link ON public.wan_link_contract_history USING btree (link_id, configuration_version DESC);


--
-- Name: idx_wan_link_contract_history_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_link_contract_history_tenant ON public.wan_link_contract_history USING btree (tenant_id, effective_at DESC);


--
-- Name: idx_wan_link_endpoints_link; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_link_endpoints_link ON public.wan_link_endpoints USING btree (link_id, side);


--
-- Name: idx_wan_link_endpoints_tenant_site; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_link_endpoints_tenant_site ON public.wan_link_endpoints USING btree (tenant_id, site_id);


--
-- Name: idx_wan_link_samples_1h_link_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_link_samples_1h_link_time ON public.wan_link_samples_1h USING btree (link_id, bucket_start DESC);


--
-- Name: idx_wan_link_samples_1h_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_link_samples_1h_time ON public.wan_link_samples_1h USING btree (bucket_start DESC);


--
-- Name: idx_wan_link_samples_5m_link_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_link_samples_5m_link_time ON public.wan_link_samples_5m USING btree (link_id, bucket_start DESC);


--
-- Name: idx_wan_link_samples_5m_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_link_samples_5m_time ON public.wan_link_samples_5m USING btree (bucket_start DESC);


--
-- Name: idx_wan_link_samples_daily_link_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_link_samples_daily_link_time ON public.wan_link_samples_daily USING btree (link_id, bucket_start DESC);


--
-- Name: idx_wan_link_samples_daily_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_link_samples_daily_time ON public.wan_link_samples_daily USING btree (bucket_start DESC);


--
-- Name: idx_wan_link_sla_policy_history_link; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_link_sla_policy_history_link ON public.wan_link_sla_policy_history USING btree (link_id, policy_version DESC);


--
-- Name: idx_wan_links_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_links_device ON public.wan_links USING btree (device_id);


--
-- Name: idx_wan_links_site; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_links_site ON public.wan_links USING btree (site_id, enabled);


--
-- Name: idx_wan_links_tenant_site; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_links_tenant_site ON public.wan_links USING btree (tenant_id, site_id, updated_at DESC);


--
-- Name: idx_wan_maintenance_window; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_maintenance_window ON public.wan_maintenance_windows USING btree (starts_at, ends_at, enabled);


--
-- Name: idx_wan_probe_binding_audit; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_probe_binding_audit ON public.wan_probe_binding_audit USING btree (binding_id, created_at DESC);


--
-- Name: idx_wan_probe_bindings_purpose; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_probe_bindings_purpose ON public.wan_probe_bindings USING btree (purpose, enabled);


--
-- Name: idx_wan_probe_bindings_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_probe_bindings_target ON public.wan_probe_bindings USING btree (target_id, enabled);


--
-- Name: idx_wan_reports_period; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_reports_period ON public.wan_report_runs USING btree (report_type, period_end DESC);


--
-- Name: idx_wan_retention_runs_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_retention_runs_time ON public.wan_retention_runs USING btree (started_at DESC);


--
-- Name: idx_wan_samples_1m_part_link_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_samples_1m_part_link_time ON ONLY public.wan_link_samples_1m_partitioned USING btree (link_id, sampled_at DESC);


--
-- Name: idx_wan_samples_link_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_samples_link_time ON public.wan_link_samples_1m USING btree (link_id, sampled_at DESC);


--
-- Name: idx_wan_samples_quality; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_samples_quality ON public.wan_link_samples_1m USING btree (link_id, collection_status, sampled_at DESC);


--
-- Name: idx_wan_samples_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wan_samples_time ON public.wan_link_samples_1m USING btree (sampled_at DESC);


--
-- Name: ix_action_definitions_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_action_definitions_created_at ON public.action_definitions USING btree (created_at);


--
-- Name: ix_ai_agent_code; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_agent_code ON public.ai_agent USING btree (code);


--
-- Name: ix_ai_agent_run_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_agent_run_scope ON public.ai_agent_run USING btree (tenant_id, user_id_opaque, status, started_at);


--
-- Name: ix_ai_agent_run_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_agent_run_status ON public.ai_agent_run USING btree (status);


--
-- Name: ix_ai_agent_step_runid; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_agent_step_runid ON public.ai_agent_step USING btree (run_id);


--
-- Name: ix_ai_agent_step_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_agent_step_scope ON public.ai_agent_step USING btree (tenant_id, user_id_opaque, run_id, step_no);


--
-- Name: ix_ai_attachment_security_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_attachment_security_tenant ON public.ai_attachment_security_events USING btree (tenant_id, created_at);


--
-- Name: ix_ai_chunk_embedding_vector_hnsw; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_chunk_embedding_vector_hnsw ON public.ai_document_chunk USING hnsw (embedding_vector public.vector_cosine_ops);


--
-- Name: ix_ai_chunk_retrieval_version; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_chunk_retrieval_version ON public.ai_document_chunk USING btree (document_id, retrieval_index_version);


--
-- Name: ix_ai_chunk_search_fts; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_chunk_search_fts ON public.ai_document_chunk USING gin (to_tsvector('simple'::regconfig, COALESCE(search_text, ''::text)));


--
-- Name: ix_ai_chunk_search_trgm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_chunk_search_trgm ON public.ai_document_chunk USING gin (search_text public.gin_trgm_ops);


--
-- Name: ix_ai_diagnostic_case_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_diagnostic_case_scope ON public.ai_diagnostic_cases USING btree (tenant_id, created_by_opaque, status, updated_at);


--
-- Name: ix_ai_diagnostic_cases_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_diagnostic_cases_tenant ON public.ai_diagnostic_cases USING btree (tenant_id, status, updated_at);


--
-- Name: ix_ai_diagnostic_run_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_diagnostic_run_scope ON public.ai_diagnostic_runs USING btree (tenant_id, user_id_opaque, state, started_at);


--
-- Name: ix_ai_diagnostic_step_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_diagnostic_step_scope ON public.ai_diagnostic_steps USING btree (tenant_id, user_id_opaque, run_id, step_no);


--
-- Name: ix_ai_diagnostic_steps_run; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_diagnostic_steps_run ON public.ai_diagnostic_steps USING btree (tenant_id, run_id, step_no);


--
-- Name: ix_ai_doc_chunk_docid; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_doc_chunk_docid ON public.ai_document_chunk USING btree (document_id);


--
-- Name: ix_ai_doc_chunk_neighbor_projection; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_doc_chunk_neighbor_projection ON public.ai_document_chunk USING btree (document_id, ordinal, chunk_role);


--
-- Name: ix_ai_doc_chunk_parent; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_doc_chunk_parent ON public.ai_document_chunk USING btree (document_id, parent_chunk_id, ordinal);


--
-- Name: ix_ai_doc_chunk_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_doc_chunk_type ON public.ai_document_chunk USING btree (document_id, chunk_role, chunk_type, is_retrieval_candidate);


--
-- Name: ix_ai_doc_retrieval_version; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_doc_retrieval_version ON public.ai_document USING btree (tenant_id, status, retrieval_index_version);


--
-- Name: ix_ai_document_acl_principals; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_acl_principals ON public.ai_document USING gin (acl_principals);


--
-- Name: ix_ai_document_canonical_url; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_canonical_url ON public.ai_document USING btree (tenant_id, canonical_url);


--
-- Name: ix_ai_document_category; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_category ON public.ai_document USING btree (document_category);


--
-- Name: ix_ai_document_chunk_document; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_chunk_document ON public.ai_document_chunk USING btree (document_id, chunk_index);


--
-- Name: ix_ai_document_chunk_metadata_gin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_chunk_metadata_gin ON public.ai_document_chunk USING gin (metadata_json);


--
-- Name: ix_ai_document_cli_platform; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_cli_platform ON public.ai_document USING btree (cli_platform);


--
-- Name: ix_ai_document_content_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_content_hash ON public.ai_document USING btree (content_hash);


--
-- Name: ix_ai_document_feature; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_feature ON public.ai_document USING btree (feature);


--
-- Name: ix_ai_document_metadata_gin; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_metadata_gin ON public.ai_document USING gin (metadata_json);


--
-- Name: ix_ai_document_revision_document; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_revision_document ON public.ai_document_revision USING btree (tenant_id, document_id, revision_no DESC);


--
-- Name: ix_ai_document_revision_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_revision_hash ON public.ai_document_revision USING btree (tenant_id, content_hash);


--
-- Name: ix_ai_document_revision_observation; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_revision_observation ON public.ai_document_revision USING btree (tenant_id, document_id, record_type, checked_at DESC);


--
-- Name: ix_ai_document_revision_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_revision_source ON public.ai_document_revision USING btree (tenant_id, canonical_url, fetched_at DESC);


--
-- Name: ix_ai_document_source_content_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_source_content_hash ON public.ai_document USING btree (tenant_id, source_content_hash);


--
-- Name: ix_ai_document_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_status ON public.ai_document USING btree (status);


--
-- Name: ix_ai_document_train; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_train ON public.ai_document USING btree (software_train);


--
-- Name: ix_ai_document_vendor; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_document_vendor ON public.ai_document USING btree (vendor);


--
-- Name: ix_ai_documents_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_documents_scope ON public.ai_document USING btree (tenant_id, status, vendor, platform);


--
-- Name: ix_ai_evidence_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_evidence_scope ON public.ai_evidence USING btree (tenant_id, user_id_opaque, task_id, collected_at);


--
-- Name: ix_ai_evidence_task; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_evidence_task ON public.ai_evidence USING btree (task_id, collected_at);


--
-- Name: ix_ai_experiment_case_result_tenant_run; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_experiment_case_result_tenant_run ON public.ai_experiment_case_result USING btree (tenant_id, experiment_run_id, case_id);


--
-- Name: ix_ai_experiment_run_tenant_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_experiment_run_tenant_status ON public.ai_experiment_run USING btree (tenant_id, status, created_at DESC);


--
-- Name: ix_ai_feedback_conversation; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_feedback_conversation ON public.ai_conversation_feedback USING btree (tenant_id, conversation_id, created_at);


--
-- Name: ix_ai_kb_doc_action_document; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_kb_doc_action_document ON public.ai_knowledge_document_action USING btree (tenant_id, document_id, created_at DESC);


--
-- Name: ix_ai_kb_doc_action_tenant_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_kb_doc_action_tenant_created ON public.ai_knowledge_document_action USING btree (tenant_id, created_at DESC);


--
-- Name: ix_ai_key_rotation_provider; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_key_rotation_provider ON public.ai_provider_key_rotation USING btree (provider_id, status);


--
-- Name: ix_ai_knowledge_base_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_knowledge_base_scope ON public.ai_knowledge_base USING btree (tenant_id, enabled);


--
-- Name: ix_ai_knowledge_directory_tree; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_knowledge_directory_tree ON public.ai_knowledge_directory USING btree (tenant_id, knowledge_base_id, parent_id, sort_order, name);


--
-- Name: ix_ai_knowledge_reindex_job_operation; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_knowledge_reindex_job_operation ON public.ai_knowledge_reindex_job USING btree (tenant_id, operation, created_at);


--
-- Name: ix_ai_knowledge_reindex_job_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_knowledge_reindex_job_status ON public.ai_knowledge_reindex_job USING btree (tenant_id, status, created_at);


--
-- Name: ix_ai_messages_actual_model; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_messages_actual_model ON public.ai_messages USING btree (actual_model_id, provider_id);


--
-- Name: ix_ai_messages_conversation; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_messages_conversation ON public.ai_messages USING btree (conversation_id, sequence_no);


--
-- Name: ix_ai_messages_execution_mode; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_messages_execution_mode ON public.ai_messages USING btree (conversation_id, execution_mode, created_at);


--
-- Name: ix_ai_model_acl_lookup; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_model_acl_lookup ON public.ai_model_acl USING btree (tenant_id, subject_type, subject_id, model_id);


--
-- Name: ix_ai_model_default; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_model_default ON public.ai_model USING btree (is_default);


--
-- Name: ix_ai_model_health; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_model_health ON public.ai_model USING btree (health_status, enabled);


--
-- Name: ix_ai_model_health_check_model_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_model_health_check_model_time ON public.ai_model_health_check USING btree (model_id, checked_at);


--
-- Name: ix_ai_model_health_check_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_model_health_check_time ON public.ai_model_health_check USING btree (checked_at);


--
-- Name: ix_ai_model_provider; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_model_provider ON public.ai_model USING btree (provider_id);


--
-- Name: ix_ai_model_route_priority; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_model_route_priority ON public.ai_model_route USING btree (scene, priority, enabled);


--
-- Name: ix_ai_model_route_scene; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_model_route_scene ON public.ai_model_route USING btree (scene);


--
-- Name: ix_ai_prompt_code; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_prompt_code ON public.ai_prompt USING btree (code);


--
-- Name: ix_ai_prompt_scene; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_prompt_scene ON public.ai_prompt USING btree (scene);


--
-- Name: ix_ai_prompt_version_lifecycle; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_prompt_version_lifecycle ON public.ai_prompt_version USING btree (prompt_id, change_type, version);


--
-- Name: ix_ai_prompt_version_pid; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_prompt_version_pid ON public.ai_prompt_version USING btree (prompt_id, version);


--
-- Name: ix_ai_provider_enabled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_provider_enabled ON public.ai_provider USING btree (enabled);


--
-- Name: ix_ai_provider_health; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_provider_health ON public.ai_provider USING btree (health_status, enabled);


--
-- Name: ix_ai_provider_key_audit_provider; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_provider_key_audit_provider ON public.ai_provider_key_audit USING btree (provider_id, created_at);


--
-- Name: ix_ai_provider_security_controls; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_provider_security_controls ON public.ai_provider_security_controls USING btree (tenant_id, provider_id, kill_switch);


--
-- Name: ix_ai_provider_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_provider_type ON public.ai_provider USING btree (provider_type);


--
-- Name: ix_ai_request_log_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_request_log_created ON public.ai_request_log USING btree (created_at);


--
-- Name: ix_ai_request_log_reqid; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_request_log_reqid ON public.ai_request_log USING btree (request_id);


--
-- Name: ix_ai_request_log_scene; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_request_log_scene ON public.ai_request_log USING btree (scene);


--
-- Name: ix_ai_retrieval_shadow_comparison_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_retrieval_shadow_comparison_created_at ON public.ai_retrieval_shadow_comparison USING btree (created_at);


--
-- Name: ix_ai_retrieval_shadow_comparison_query_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_retrieval_shadow_comparison_query_hash ON public.ai_retrieval_shadow_comparison USING btree (query_hash);


--
-- Name: ix_ai_runtime_rollout_tenant_mode; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_runtime_rollout_tenant_mode ON public.ai_runtime_rollout USING btree (tenant_id, mode, updated_at DESC);


--
-- Name: ix_ai_security_audits_tenant_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_security_audits_tenant_created ON public.ai_outbound_audits USING btree (tenant_id, created_at);


--
-- Name: ix_ai_security_events_decision; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_security_events_decision ON public.ai_security_events USING btree (tenant_id, decision, created_at);


--
-- Name: ix_ai_security_events_request; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_security_events_request ON public.ai_security_events USING btree (request_id);


--
-- Name: ix_ai_security_events_tenant_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_security_events_tenant_created ON public.ai_security_events USING btree (tenant_id, created_at);


--
-- Name: ix_ai_security_incidents_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_security_incidents_status ON public.ai_security_incidents USING btree (status, created_at);


--
-- Name: ix_ai_security_incidents_tenant_status_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_security_incidents_tenant_status_created ON public.ai_security_incidents USING btree (tenant_id, status, created_at);


--
-- Name: ix_ai_security_scope_policy; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_security_scope_policy ON public.ai_security_scope_policies USING btree (tenant_id, scope_type, status);


--
-- Name: ix_ai_shadow_observation_expiry; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_shadow_observation_expiry ON public.ai_shadow_observation USING btree (expires_at);


--
-- Name: ix_ai_shadow_observation_tenant_component; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_shadow_observation_tenant_component ON public.ai_shadow_observation USING btree (tenant_id, component, observed_at DESC);


--
-- Name: ix_ai_tasks_execution_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_tasks_execution_scope ON public.ai_tasks USING btree (tenant_id, user_id_opaque, state, deadline_at, updated_at);


--
-- Name: ix_ai_tasks_execution_token; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_tasks_execution_token ON public.ai_tasks USING btree (execution_token, state, updated_at);


--
-- Name: ix_ai_tasks_tenant_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_tasks_tenant_state ON public.ai_tasks USING btree (tenant_id, state, created_at);


--
-- Name: ix_ai_tenant_security_controls; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_tenant_security_controls ON public.ai_tenant_security_controls USING btree (tenant_id, kill_switch);


--
-- Name: ix_ai_tool_calls_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_tool_calls_scope ON public.ai_tool_calls USING btree (tenant_id, user_id_opaque, task_id, step_no);


--
-- Name: ix_ai_tool_calls_task; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_tool_calls_task ON public.ai_tool_calls USING btree (task_id, step_no);


--
-- Name: ix_ai_tool_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_tool_name ON public.ai_tool USING btree (name);


--
-- Name: ix_ai_uat_case_signoff_events_case; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_uat_case_signoff_events_case ON public.ai_uat_case_signoff_events USING btree (tenant_id, campaign_id, case_id, created_at);


--
-- Name: ix_ai_uat_case_signoffs_tenant_campaign; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_uat_case_signoffs_tenant_campaign ON public.ai_uat_case_signoffs USING btree (tenant_id, campaign_id, status);


--
-- Name: ix_ai_usage_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_usage_date ON public.ai_usage_daily USING btree (date);


--
-- Name: ix_ai_user_model_preference_model; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ai_user_model_preference_model ON public.ai_user_model_preference USING btree (model_id, tenant_id);


--
-- Name: ix_alert_activity_alert; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_alert_activity_alert ON public.alert_activity USING btree (alert_id, created_at);


--
-- Name: ix_alert_correlations_root; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_alert_correlations_root ON public.alert_correlations USING btree (root_alert_id, confidence);


--
-- Name: ix_alert_states_rule_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_alert_states_rule_target ON public.alert_rule_states USING btree (rule_id, target_key);


--
-- Name: ix_alert_storms_tenant_window; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_alert_storms_tenant_window ON public.alert_storms USING btree (tenant_id, window_start, status);


--
-- Name: ix_asset_stack_members_asset; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_asset_stack_members_asset ON public.asset_stack_members USING btree (asset_id, status, member_number);


--
-- Name: ix_change_orders_tenant_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_change_orders_tenant_status ON public.change_orders USING btree (tenant_id, status, created_at);


--
-- Name: ix_config_approval_mfa_steps_used_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_config_approval_mfa_steps_used_at ON public.config_approval_mfa_steps USING btree (used_at);


--
-- Name: ix_config_approval_requests_expiry; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_config_approval_requests_expiry ON public.config_approval_requests USING btree (status, expires_at);


--
-- Name: ix_config_approval_requests_requester; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_config_approval_requests_requester ON public.config_approval_requests USING btree (requester_id, created_at);


--
-- Name: ix_custom_scenarios_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_custom_scenarios_tenant ON public.custom_scenarios USING btree (tenant_id, updated_at);


--
-- Name: ix_device_access_slots_lease; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_device_access_slots_lease ON public.network_device_access_slots USING btree (canonical_device_id, purpose, lease_until);


--
-- Name: ix_devices_platform_profile; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_devices_platform_profile ON public.devices USING btree (platform_profile_id);


--
-- Name: ix_devices_site_binding; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_devices_site_binding ON public.devices USING btree (site_id, device_group_id);


--
-- Name: ix_devices_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_devices_tenant_id ON public.devices USING btree (tenant_id);


--
-- Name: ix_execution_device_results_output_expiry; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_execution_device_results_output_expiry ON public.execution_device_results USING btree (raw_output_expires_at);


--
-- Name: ix_incident_ticket_events_ticket; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_ticket_events_ticket ON public.incident_ticket_events USING btree (ticket_id, created_at, id);


--
-- Name: ix_incident_ticket_links_change_order; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_ticket_links_change_order ON public.incident_ticket_links USING btree (change_order_id);


--
-- Name: ix_incident_tickets_assignee; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_tickets_assignee ON public.incident_tickets USING btree (assignee_id, status, updated_at DESC);


--
-- Name: ix_incident_tickets_group; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_tickets_group ON public.incident_tickets USING btree (assigned_group_id, status, updated_at DESC);


--
-- Name: ix_incident_tickets_queue; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_tickets_queue ON public.incident_tickets USING btree (status, updated_at DESC);


--
-- Name: ix_incident_tickets_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_incident_tickets_tenant ON public.incident_tickets USING btree (tenant_id, status, updated_at DESC);


--
-- Name: ix_ipam_discovery_observations_scope_ip; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ipam_discovery_observations_scope_ip ON public.ipam_discovery_observations USING btree (tenant_id, site_id, vrf_id, ip, source_observed_at DESC);


--
-- Name: ix_ipam_discovery_observations_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ipam_discovery_observations_source ON public.ipam_discovery_observations USING btree (source_device_id, source_type, source_observed_at DESC);


--
-- Name: ix_ipam_discovery_observations_source_identity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ipam_discovery_observations_source_identity ON public.ipam_discovery_observations USING btree (source_identity_key, source_observed_at DESC);


--
-- Name: ix_ipam_discovery_scope_assertions_latest; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ipam_discovery_scope_assertions_latest ON public.ipam_discovery_scope_assertions USING btree (source_identity_key, asserted_at DESC);


--
-- Name: ix_ipam_discovery_snapshots_coverage; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ipam_discovery_snapshots_coverage ON public.ipam_discovery_snapshots USING btree (coverage_complete, tenant_id, site_id, vrf_id, observed_at);


--
-- Name: ix_ipam_discovery_snapshots_device_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ipam_discovery_snapshots_device_time ON public.ipam_discovery_snapshots USING btree (device_id, projected_at DESC);


--
-- Name: ix_kb_alias_tenant_model; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_kb_alias_tenant_model ON public.kb_product_alias USING btree (tenant_id, product_model_id, status);


--
-- Name: ix_kb_family_tenant_vendor; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_kb_family_tenant_vendor ON public.kb_product_family USING btree (tenant_id, vendor_id, status);


--
-- Name: ix_kb_model_tenant_series; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_kb_model_tenant_series ON public.kb_product_model USING btree (tenant_id, series_id);


--
-- Name: ix_kb_model_tenant_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_kb_model_tenant_status ON public.kb_product_model USING btree (tenant_id, status);


--
-- Name: ix_kb_series_tenant_family; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_kb_series_tenant_family ON public.kb_product_series USING btree (tenant_id, family_id, status);


--
-- Name: ix_kb_vendor_tenant_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_kb_vendor_tenant_status ON public.kb_vendor USING btree (tenant_id, status);


--
-- Name: ix_locator_global_access_lease; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_global_access_lease ON public.locator_global_access_slots USING btree (purpose, lease_until);


--
-- Name: ix_locator_history_retention; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_history_retention ON public.locator_history USING btree (retain_until);


--
-- Name: ix_locator_history_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_history_target ON public.locator_history USING btree (tenant_id, scope_hash, target_ip, generated_at DESC);


--
-- Name: ix_locator_observations_freshness; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_observations_freshness ON public.locator_observations USING btree (fresh_until, retain_until);


--
-- Name: ix_locator_observations_lookup; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_observations_lookup ON public.locator_observations USING btree (tenant_id, scope_hash, observation_kind, device_id, vrf_name, target_ip, target_mac);


--
-- Name: ix_locator_outbox_claim; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_outbox_claim ON public.locator_invalidation_outbox USING btree (status, available_at, created_at);


--
-- Name: ix_locator_run_tasks_task; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_run_tasks_task ON public.locator_run_tasks USING btree (task_id, status);


--
-- Name: ix_locator_runs_claim; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_runs_claim ON public.locator_runs USING btree (status, deadline_at, lease_until, created_at);


--
-- Name: ix_locator_runs_owner_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_runs_owner_status ON public.locator_runs USING btree (owner_id, status, created_at DESC);


--
-- Name: ix_locator_runs_scope_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_runs_scope_target ON public.locator_runs USING btree (tenant_id, scope_hash, target_ip, created_at DESC);


--
-- Name: ix_locator_tasks_claim; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_tasks_claim ON public.locator_query_tasks USING btree (status, available_at, priority, id);


--
-- Name: ix_locator_tasks_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_tasks_device ON public.locator_query_tasks USING btree (device_id, operation, status, available_at);


--
-- Name: ix_locator_tasks_lease; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_tasks_lease ON public.locator_query_tasks USING btree (status, lease_until);


--
-- Name: ix_locator_tasks_terminal_retention; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_locator_tasks_terminal_retention ON public.locator_query_tasks USING btree (completed_at) WHERE (status = ANY (ARRAY['succeeded'::text, 'failed'::text, 'cancelled'::text, 'expired'::text]));


--
-- Name: ix_network_global_access_lease; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_network_global_access_lease ON public.network_global_access_slots USING btree (purpose, lease_until);


--
-- Name: ix_official_source_suggestion_tenant_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_official_source_suggestion_tenant_status ON public.official_source_suggestion USING btree (tenant_id, status, updated_at);


--
-- Name: ix_official_source_suggestion_trace; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_official_source_suggestion_trace ON public.official_source_suggestion USING btree (tenant_id, trace_id);


--
-- Name: ix_outbound_ip_events_node_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outbound_ip_events_node_time ON public.outbound_egress_ip_events USING btree (node_id, observed_at);


--
-- Name: ix_outbound_results_run; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outbound_results_run ON public.outbound_probe_results USING btree (run_id);


--
-- Name: ix_outbound_results_target_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outbound_results_target_time ON public.outbound_probe_results USING btree (target_id, sampled_at);


--
-- Name: ix_outbound_runs_node_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outbound_runs_node_time ON public.outbound_probe_runs USING btree (node_id, finished_at);


--
-- Name: ix_outbound_samples_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_outbound_samples_time ON public.outbound_probe_samples USING btree ("timestamp");


--
-- Name: ix_pam_approvals_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_approvals_scope ON public.pam_approval_requests USING btree (tenant_id, state, created_at);


--
-- Name: ix_pam_batch_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_batch_scope ON public.pam_batch_operations USING btree (tenant_id, state, created_at);


--
-- Name: ix_pam_behavior_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_behavior_scope ON public.pam_behavior_flags USING btree (tenant_id, state, created_at);


--
-- Name: ix_pam_break_glass_review; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_break_glass_review ON public.pam_break_glass_events USING btree (tenant_id, post_review_state, created_at);


--
-- Name: ix_pam_checkpoint_transaction; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_checkpoint_transaction ON public.pam_rollback_checkpoints USING btree (tenant_id, change_transaction_id, updated_at);


--
-- Name: ix_pam_command_outputs_event; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_command_outputs_event ON public.pam_command_outputs USING btree (command_event_id);


--
-- Name: ix_pam_command_session_index; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_command_session_index ON public.pam_command_events USING btree (session_id, command_index);


--
-- Name: ix_pam_deferred_due; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_deferred_due ON public.pam_deferred_actions USING btree (tenant_id, state, execute_at);


--
-- Name: ix_pam_external_queue; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_external_queue ON public.pam_external_events USING btree (tenant_id, state, created_at);


--
-- Name: ix_pam_interventions_session; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_interventions_session ON public.pam_session_interventions USING btree (session_id, created_at);


--
-- Name: ix_pam_jit_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_jit_scope ON public.pam_jit_grants USING btree (tenant_id, subject_user_id, state, ends_at);


--
-- Name: ix_pam_operation_tenant_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_operation_tenant_created ON public.pam_operation_events USING btree (tenant_id, created_at);


--
-- Name: ix_pam_policy_session; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_policy_session ON public.pam_policy_events USING btree (session_id, created_at);


--
-- Name: ix_pam_sessions_tenant_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_sessions_tenant_created ON public.pam_sessions USING btree (tenant_id, created_at);


--
-- Name: ix_pam_tacacs_event; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_tacacs_event ON public.pam_tacacs_reconciliations USING btree (tenant_id, created_at);


--
-- Name: ix_pam_transactions_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_transactions_device ON public.pam_change_transactions USING btree (tenant_id, device_id, state);


--
-- Name: ix_pam_transfers_session; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pam_transfers_session ON public.pam_file_transfer_events USING btree (session_id, created_at);


--
-- Name: ix_parser_template_audit_template; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_parser_template_audit_template ON public.parser_template_audit_logs USING btree (template_id, created_at);


--
-- Name: ix_parser_template_audit_version; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_parser_template_audit_version ON public.parser_template_audit_logs USING btree (version_id, created_at);


--
-- Name: ix_parser_template_versions_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_parser_template_versions_created_at ON public.parser_template_versions USING btree (created_at);


--
-- Name: ix_parser_templates_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_parser_templates_created_at ON public.parser_templates USING btree (created_at);


--
-- Name: ix_parser_test_samples_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_parser_test_samples_created_at ON public.parser_test_samples USING btree (created_at);


--
-- Name: ix_parser_test_samples_output_expiry; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_parser_test_samples_output_expiry ON public.parser_test_samples USING btree (raw_output_expires_at);


--
-- Name: ix_platform_action_runs_failure_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_action_runs_failure_time ON public.platform_action_runs USING btree (status, error_code, created_at DESC);


--
-- Name: ix_platform_action_runs_profile_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_action_runs_profile_time ON public.platform_action_runs USING btree (platform_profile_id, created_at DESC);


--
-- Name: ix_platform_action_runs_release_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_action_runs_release_time ON public.platform_action_runs USING btree (platform_release_id, created_at DESC);


--
-- Name: ix_platform_identification_conflicts_device; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_identification_conflicts_device ON public.platform_identification_conflicts USING btree (device_id, status, updated_at);


--
-- Name: ix_platform_identification_conflicts_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_identification_conflicts_scope ON public.platform_identification_conflicts USING btree (tenant_id, status, updated_at);


--
-- Name: ix_platform_identification_rules_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_identification_rules_created_at ON public.platform_identification_rules USING btree (created_at);


--
-- Name: ix_platform_profiles_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_profiles_created_at ON public.platform_profiles USING btree (created_at);


--
-- Name: ix_platform_profiles_current_release; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_profiles_current_release ON public.platform_profiles USING btree (current_release_id);


--
-- Name: ix_platform_release_actions_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_release_actions_created_at ON public.platform_release_actions USING btree (created_at);


--
-- Name: ix_platform_release_audit_logs_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_release_audit_logs_created_at ON public.platform_release_audit_logs USING btree (created_at);


--
-- Name: ix_platform_releases_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_releases_created_at ON public.platform_releases USING btree (created_at);


--
-- Name: ix_playbook_execution_approvals_execution; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_playbook_execution_approvals_execution ON public.playbook_execution_approvals USING btree (execution_id, status);


--
-- Name: ix_playbook_execution_approvals_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_playbook_execution_approvals_tenant ON public.playbook_execution_approvals USING btree (tenant_id, created_at);


--
-- Name: ix_playbook_executions_output_expiry; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_playbook_executions_output_expiry ON public.playbook_executions USING btree (raw_output_expires_at);


--
-- Name: ix_playbook_executions_tenant_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_playbook_executions_tenant_created ON public.playbook_executions USING btree (tenant_id, created_at);


--
-- Name: ix_playbook_executions_version; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_playbook_executions_version ON public.playbook_executions USING btree (playbook_version_id);


--
-- Name: ix_playbook_release_audit_logs_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_playbook_release_audit_logs_created_at ON public.playbook_release_audit_logs USING btree (created_at);


--
-- Name: ix_playbook_versions_checksum; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_playbook_versions_checksum ON public.playbook_versions USING btree (checksum);


--
-- Name: ix_playbook_versions_playbook; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_playbook_versions_playbook ON public.playbook_versions USING btree (playbook_id, version_number);


--
-- Name: ix_playbook_versions_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_playbook_versions_status ON public.playbook_versions USING btree (playbook_id, tenant_id, status);


--
-- Name: ix_rack_devices_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_rack_devices_asset_id ON public.rack_devices USING btree (asset_id);


--
-- Name: ix_rack_devices_device_type_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_rack_devices_device_type_id ON public.rack_devices USING btree (device_type_id);


--
-- Name: ix_rack_devices_rack_position_u; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_rack_devices_rack_position_u ON public.rack_devices USING btree (rack_id, "position", start_u);


--
-- Name: ix_rack_quality_code_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_rack_quality_code_status ON public.rack_data_quality_issues USING btree (issue_code, status, detected_at);


--
-- Name: ix_rack_quality_entity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_rack_quality_entity ON public.rack_data_quality_issues USING btree (entity_type, entity_id, status);


--
-- Name: ix_scheduled_job_grants_job_version; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_scheduled_job_grants_job_version ON public.scheduled_job_authorization_grants USING btree (job_id, version DESC);


--
-- Name: ix_scheduled_job_grants_status_expiry; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_scheduled_job_grants_status_expiry ON public.scheduled_job_authorization_grants USING btree (status, valid_until);


--
-- Name: ix_scheduled_job_runs_job_schedule; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_scheduled_job_runs_job_schedule ON public.scheduled_job_runs USING btree (job_id, scheduled_for DESC, run_id DESC);


--
-- Name: ix_scheduled_job_runs_status_started; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_scheduled_job_runs_status_started ON public.scheduled_job_runs USING btree (status, started_at);


--
-- Name: ix_scripts_tenant_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_scripts_tenant_status ON public.scripts USING btree (tenant_id, status);


--
-- Name: ix_service_catalog_active; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_catalog_active ON public.service_catalog_items USING btree (tenant_id, active, name);


--
-- Name: ix_service_request_change_order_links_change_order; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_request_change_order_links_change_order ON public.service_request_change_order_links USING btree (change_order_id);


--
-- Name: ix_service_request_events_request; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_request_events_request ON public.service_request_events USING btree (request_id, created_at, id);


--
-- Name: ix_service_requests_group; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_requests_group ON public.service_requests USING btree (assignment_group_id, status, updated_at DESC);


--
-- Name: ix_service_requests_queue; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_requests_queue ON public.service_requests USING btree (tenant_id, status, updated_at DESC);


--
-- Name: ix_service_requests_requester; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_service_requests_requester ON public.service_requests USING btree (requester_id, status, updated_at DESC);


--
-- Name: ix_telemetry_config_jobs_queue; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_telemetry_config_jobs_queue ON public.telemetry_config_jobs USING btree (state, next_retry_at, created_at);


--
-- Name: ix_telemetry_config_jobs_tenant_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_telemetry_config_jobs_tenant_created ON public.telemetry_config_jobs USING btree (tenant_id, created_at DESC);


--
-- Name: ix_telemetry_device_configs_collector_enabled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_telemetry_device_configs_collector_enabled ON public.telemetry_device_configs USING btree (collector_id, enabled, tenant_id);


--
-- Name: ix_telemetry_subscriptions_tenant_enabled; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_telemetry_subscriptions_tenant_enabled ON public.telemetry_subscriptions USING btree (tenant_id, desired_enabled, config_id);


--
-- Name: ix_ticket_assignment_group_members_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ticket_assignment_group_members_user ON public.ticket_assignment_group_members USING btree (user_id, group_id);


--
-- Name: ix_ticket_notification_attempts_outbox; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ticket_notification_attempts_outbox ON public.ticket_notification_attempts USING btree (outbox_id, attempt_no, created_at);


--
-- Name: ix_ticket_notification_ready; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ticket_notification_ready ON public.ticket_notification_outbox USING btree (status, available_at, created_at);


--
-- Name: ix_ticket_notification_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ticket_notification_source ON public.ticket_notification_outbox USING btree (source_type, incident_ticket_id, service_request_id, created_at DESC);


--
-- Name: ix_ticket_sla_due; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ticket_sla_due ON public.ticket_sla_clocks USING btree (status, deadline_at) WHERE (status = 'running'::text);


--
-- Name: ix_ticket_sla_events_clock; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ticket_sla_events_clock ON public.ticket_sla_events USING btree (clock_id, created_at, id);


--
-- Name: ix_ticket_sla_incident; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ticket_sla_incident ON public.ticket_sla_clocks USING btree (incident_ticket_id, kind);


--
-- Name: ix_ticket_sla_service_request; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ticket_sla_service_request ON public.ticket_sla_clocks USING btree (service_request_id, kind);


--
-- Name: ix_topology_change_events_entity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_change_events_entity ON public.topology_change_events USING btree (entity_type, entity_id, created_at);


--
-- Name: ix_topology_device_icon_overrides_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_device_icon_overrides_type ON public.topology_device_icon_overrides USING btree (device_type, device_id);


--
-- Name: ix_topology_device_icons_type_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_device_icons_type_name ON public.topology_device_icons USING btree (device_type, name, created_at, id);


--
-- Name: ix_topology_edge_evidence_edge; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_edge_evidence_edge ON public.topology_edge_evidence USING btree (edge_id, observed_at);


--
-- Name: ix_topology_edge_history_edge; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_edge_history_edge ON public.topology_edge_history USING btree (tenant_id, edge_id, created_at);


--
-- Name: ix_topology_edges_tenant_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_edges_tenant_status ON public.topology_edges USING btree (tenant_id, status, relation_type);


--
-- Name: ix_topology_group_members_group; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_group_members_group ON public.topology_group_members USING btree (group_id, status);


--
-- Name: ix_topology_history_entity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_history_entity ON public.topology_history USING btree (tenant_id, entity_type, entity_id, created_at);


--
-- Name: ix_topology_history_event; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_history_event ON public.topology_history USING btree (tenant_id, event_type, created_at);


--
-- Name: ix_topology_nodes_tenant_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_nodes_tenant_type ON public.topology_nodes USING btree (tenant_id, node_type, status);


--
-- Name: ix_topology_protocol_obs_protocol; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_protocol_obs_protocol ON public.topology_protocol_observations USING btree (protocol, relation_type, last_seen);


--
-- Name: ix_topology_protocol_obs_source; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_protocol_obs_source ON public.topology_protocol_observations USING btree (source_device_id, is_active, last_seen);


--
-- Name: ix_topology_protocol_obs_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_protocol_obs_target ON public.topology_protocol_observations USING btree (target_device_id, protocol, is_active);


--
-- Name: ix_topology_relations_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_topology_relations_type ON public.topology_relations USING btree (tenant_id, relation_type, status);


--
-- Name: uq_asset_stack_members_active_slot; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_asset_stack_members_active_slot ON public.asset_stack_members USING btree (asset_id, member_number) WHERE (status = 'active'::text);


--
-- Name: uq_asset_stack_members_active_sn; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_asset_stack_members_active_sn ON public.asset_stack_members USING btree (tenant_id, lower(serial_number)) WHERE ((status = 'active'::text) AND (btrim(serial_number) <> ''::text));


--
-- Name: uq_asset_stack_members_active_tag; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_asset_stack_members_active_tag ON public.asset_stack_members USING btree (tenant_id, lower(physical_asset_tag)) WHERE ((status = 'active'::text) AND (btrim(physical_asset_tag) <> ''::text));


--
-- Name: uq_devices_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_devices_asset_id ON public.devices USING btree (asset_id) WHERE ((asset_id IS NOT NULL) AND (asset_id <> ''::text));


--
-- Name: uq_devices_id_asset_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_devices_id_asset_id ON public.devices USING btree (id, asset_id);


--
-- Name: uq_devices_id_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_devices_id_tenant_id ON public.devices USING btree (id, tenant_id);


--
-- Name: uq_incident_tickets_ticket_number; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_incident_tickets_ticket_number ON public.incident_tickets USING btree (ticket_number);


--
-- Name: uq_ip_addresses_legacy_scope_active; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ip_addresses_legacy_scope_active ON public.ip_addresses USING btree (COALESCE(tenant_id, 'tenant-default'::text), COALESCE(vrf_id, ''::text), address_inet) WHERE ((address_space_id IS NULL) AND (address_inet IS NOT NULL) AND (COALESCE(status, 'active'::text) <> ALL (ARRAY['released'::text, 'available'::text])));


--
-- Name: uq_ip_addresses_space_active; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ip_addresses_space_active ON public.ip_addresses USING btree (address_space_id, address_inet) WHERE ((address_space_id IS NOT NULL) AND (address_inet IS NOT NULL) AND (COALESCE(status, 'active'::text) <> ALL (ARRAY['released'::text, 'available'::text])));


--
-- Name: uq_ipam_address_spaces_id_tenant; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ipam_address_spaces_id_tenant ON public.ipam_address_spaces USING btree (id, security_tenant_id);


--
-- Name: uq_ipam_address_spaces_tenant_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ipam_address_spaces_tenant_name ON public.ipam_address_spaces USING btree (security_tenant_id, lower(btrim(name)));


--
-- Name: uq_ipam_address_spaces_vrf; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ipam_address_spaces_vrf ON public.ipam_address_spaces USING btree (vrf_id) WHERE (vrf_id IS NOT NULL);


--
-- Name: uq_ipam_aggregates_tenant_cidr; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ipam_aggregates_tenant_cidr ON public.ipam_aggregates USING btree (tenant_id, prefix_cidr);


--
-- Name: uq_ipam_asns_tenant_asn; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ipam_asns_tenant_asn ON public.ipam_asns USING btree (tenant_id, asn);


--
-- Name: uq_ipam_dhcp_external_identity; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ipam_dhcp_external_identity ON public.ipam_dhcp_leases USING btree (COALESCE(tenant_id, 'tenant-default'::text), lower(btrim(COALESCE(dhcp_server, ''::text))), btrim(external_id)) WHERE ((external_id IS NOT NULL) AND (btrim(external_id) <> ''::text));


--
-- Name: uq_ipam_rirs_tenant_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ipam_rirs_tenant_name ON public.ipam_rirs USING btree (tenant_id, lower(name));


--
-- Name: uq_ipam_route_targets_tenant_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ipam_route_targets_tenant_name ON public.ipam_route_targets USING btree (tenant_id, lower(name));


--
-- Name: uq_ipam_vips_space_host_active; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ipam_vips_space_host_active ON public.ipam_vips USING btree (address_space_id, address_inet) WHERE ((address_space_id IS NOT NULL) AND (address_inet IS NOT NULL) AND (COALESCE(status, 'active'::text) <> ALL (ARRAY['released'::text, 'deprecated'::text, 'disabled'::text])));


--
-- Name: uq_ipam_vlan_groups_tenant_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ipam_vlan_groups_tenant_name ON public.ipam_vlan_groups USING btree (tenant_id, lower(name));


--
-- Name: uq_librenms_bindings_native_device; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_librenms_bindings_native_device ON public.librenms_device_bindings USING btree (instance_id, librenms_device_id) WHERE (librenms_device_id IS NOT NULL);


--
-- Name: uq_pam_sessions_remote_desktop_ticket_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_pam_sessions_remote_desktop_ticket_hash ON public.pam_sessions USING btree (remote_desktop_ticket_hash) WHERE (remote_desktop_ticket_hash <> ''::text);


--
-- Name: uq_parser_templates_system_profile_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_parser_templates_system_profile_code ON public.parser_templates USING btree (platform_code, COALESCE(platform_profile_id, ''::text), template_code) WHERE (tenant_id IS NULL);


--
-- Name: uq_parser_templates_tenant_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_parser_templates_tenant_code ON public.parser_templates USING btree (tenant_id, platform_code, template_code) WHERE (tenant_id IS NOT NULL);


--
-- Name: uq_physical_assets_asset_tag_ci; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_physical_assets_asset_tag_ci ON public.physical_assets USING btree (lower(TRIM(BOTH FROM asset_tag))) WHERE (TRIM(BOTH FROM COALESCE(asset_tag, ''::text)) <> ''::text);


--
-- Name: uq_physical_assets_hostname_ci; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_physical_assets_hostname_ci ON public.physical_assets USING btree (lower(TRIM(BOTH FROM hostname))) WHERE (TRIM(BOTH FROM COALESCE(hostname, ''::text)) <> ''::text);


--
-- Name: uq_physical_assets_management_ip_ci; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_physical_assets_management_ip_ci ON public.physical_assets USING btree (lower(TRIM(BOTH FROM management_ip))) WHERE (TRIM(BOTH FROM COALESCE(management_ip, ''::text)) <> ''::text);


--
-- Name: uq_platform_identification_conflict_open; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_platform_identification_conflict_open ON public.platform_identification_conflicts USING btree (device_id, conflict_fingerprint, status);


--
-- Name: uq_platform_profiles_system_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_platform_profiles_system_code ON public.platform_profiles USING btree (platform_code) WHERE ((tenant_id IS NULL) AND (source = 'SYSTEM'::text));


--
-- Name: uq_platform_profiles_tenant_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_platform_profiles_tenant_code ON public.platform_profiles USING btree (tenant_id, platform_code) WHERE (tenant_id IS NOT NULL);


--
-- Name: uq_platform_releases_one_published; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_platform_releases_one_published ON public.platform_releases USING btree (profile_id) WHERE (status = 'PUBLISHED'::text);


--
-- Name: uq_prefix_observation_identity; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_prefix_observation_identity ON public.prefix_observations USING btree (prefix_id, source_device_id, source_type, observed_value);


--
-- Name: uq_prefixes_address_space_cidr; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_prefixes_address_space_cidr ON public.prefixes USING btree (address_space_id, prefix_cidr) WHERE ((address_space_id IS NOT NULL) AND (prefix_cidr IS NOT NULL));


--
-- Name: uq_prefixes_legacy_scope_cidr; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_prefixes_legacy_scope_cidr ON public.prefixes USING btree (COALESCE(tenant_id, 'tenant-default'::text), COALESCE(vrf_id, ''::text), COALESCE(site_id, ''::text), prefix_cidr) WHERE ((address_space_id IS NULL) AND (prefix_cidr IS NOT NULL));


--
-- Name: uq_rack_devices_nonempty_asset; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_rack_devices_nonempty_asset ON public.rack_devices USING btree (asset_id) WHERE ((asset_id IS NOT NULL) AND (TRIM(BOTH FROM asset_id) <> ''::text));


--
-- Name: uq_scheduled_job_run_one_running_per_job; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_scheduled_job_run_one_running_per_job ON public.scheduled_job_runs USING btree (job_id) WHERE (status = 'running'::text);


--
-- Name: uq_snmp_hw_native_entity_measurement; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_snmp_hw_native_entity_measurement ON public.snmp_hardware_sensors USING btree (native_instance_id, native_device_id, native_entity_id, component_class, measurement_type, series_variant) WHERE (data_origin = 'librenms_native'::text);


--
-- Name: uq_storage_provider_configs_default; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_storage_provider_configs_default ON public.storage_provider_configs USING btree (is_default) WHERE is_default;


--
-- Name: uq_telemetry_subscriptions_config_name_active; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_telemetry_subscriptions_config_name_active ON public.telemetry_subscriptions USING btree (config_id, name) WHERE (deleted_at IS NULL);


--
-- Name: uq_telemetry_tls_profiles_tenant_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_telemetry_tls_profiles_tenant_name ON public.telemetry_tls_profiles USING btree (tenant_id, lower(btrim(name)));


--
-- Name: uq_ticket_assignment_groups_tenant_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_ticket_assignment_groups_tenant_name ON public.ticket_assignment_groups USING btree (tenant_id, lower(name));


--
-- Name: uq_topology_run_device; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_topology_run_device ON public.topology_discovery_run_devices USING btree (run_id, device_id);


--
-- Name: uq_topology_runs_idempotency; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_topology_runs_idempotency ON public.topology_discovery_runs USING btree (idempotency_key) WHERE (idempotency_key <> ''::text);


--
-- Name: uq_user_resource_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_user_resource_scope ON public.user_resource_scopes USING btree (user_id, resource_type, scope_type, scope_id);


--
-- Name: uq_vlan_business_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_vlan_business_scope ON public.vlan_business_bindings USING btree (site_id, vrf_id, vlan_id, business_system);


--
-- Name: uq_vlans_group_vid; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_vlans_group_vid ON public.vlans USING btree (vlan_group_id, vlan_id) WHERE (vlan_group_id IS NOT NULL);


--
-- Name: uq_vlans_site_vlan; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_vlans_site_vlan ON public.vlans USING btree (site_id, vlan_id);


--
-- Name: uq_vrfs_id_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_vrfs_id_tenant_id ON public.vrfs USING btree (id, tenant_id);


--
-- Name: uq_vrfs_tenant_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_vrfs_tenant_name ON public.vrfs USING btree (tenant_id, vrf_name);


--
-- Name: uq_wan_active_alert; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_wan_active_alert ON public.wan_alert_events USING btree (link_id, metric) WHERE (status = ANY (ARRAY['firing'::text, 'acknowledged'::text]));


--
-- Name: uq_wan_active_correlation; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_wan_active_correlation ON public.wan_correlation_events USING btree (correlation_group, root_cause_code) WHERE (status = ANY (ARRAY['open'::text, 'acknowledged'::text]));


--
-- Name: uq_wan_links_interface; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_wan_links_interface ON public.wan_links USING btree (device_id, interface_id);


--
-- Name: uq_wan_probe_bindings_link_target_purpose; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_wan_probe_bindings_link_target_purpose ON public.wan_probe_bindings USING btree (link_id, target_id, purpose);


--
-- Name: ux_ai_document_document_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ux_ai_document_document_id ON public.ai_document USING btree (document_id) WHERE (document_id IS NOT NULL);


--
-- Name: ux_ai_document_revision_content; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ux_ai_document_revision_content ON public.ai_document_revision USING btree (tenant_id, document_id, content_hash) WHERE ((content_hash <> ''::text) AND (record_type = 'document_revision'::text));


--
-- Name: ux_ai_document_revision_source_observation; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ux_ai_document_revision_source_observation ON public.ai_document_revision USING btree (tenant_id, source_observation_id) WHERE (source_observation_id <> ''::text);


--
-- Name: ux_ai_model_provider_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ux_ai_model_provider_code ON public.ai_model USING btree (provider_id, model_code);


--
-- Name: ux_ai_provider_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ux_ai_provider_name ON public.ai_provider USING btree (name);


--
-- Name: ux_ai_usage_daily_scope; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ux_ai_usage_daily_scope ON public.ai_usage_daily USING btree (date, provider_id, model_id, scene);


--
-- Name: wan_link_samples_1m_202610_link_id_sampled_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX wan_link_samples_1m_202610_link_id_sampled_at_idx ON public.wan_link_samples_1m_202610 USING btree (link_id, sampled_at DESC);


--
-- Name: wan_link_samples_1m_202610_sampled_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX wan_link_samples_1m_202610_sampled_at_idx ON public.wan_link_samples_1m_202610 USING brin (sampled_at);


--
-- Name: wan_link_samples_1m_202611_link_id_sampled_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX wan_link_samples_1m_202611_link_id_sampled_at_idx ON public.wan_link_samples_1m_202611 USING btree (link_id, sampled_at DESC);


--
-- Name: wan_link_samples_1m_202611_sampled_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX wan_link_samples_1m_202611_sampled_at_idx ON public.wan_link_samples_1m_202611 USING brin (sampled_at);


--
-- Name: wan_link_samples_1m_202612_link_id_sampled_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX wan_link_samples_1m_202612_link_id_sampled_at_idx ON public.wan_link_samples_1m_202612 USING btree (link_id, sampled_at DESC);


--
-- Name: wan_link_samples_1m_202612_sampled_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX wan_link_samples_1m_202612_sampled_at_idx ON public.wan_link_samples_1m_202612 USING brin (sampled_at);


--
-- Name: wan_link_samples_1m_202701_link_id_sampled_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX wan_link_samples_1m_202701_link_id_sampled_at_idx ON public.wan_link_samples_1m_202701 USING btree (link_id, sampled_at DESC);


--
-- Name: wan_link_samples_1m_202701_sampled_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX wan_link_samples_1m_202701_sampled_at_idx ON public.wan_link_samples_1m_202701 USING brin (sampled_at);


--
-- Name: wan_link_samples_1m_202702_link_id_sampled_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX wan_link_samples_1m_202702_link_id_sampled_at_idx ON public.wan_link_samples_1m_202702 USING btree (link_id, sampled_at DESC);


--
-- Name: wan_link_samples_1m_202702_sampled_at_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX wan_link_samples_1m_202702_sampled_at_idx ON public.wan_link_samples_1m_202702 USING brin (sampled_at);


--
-- Name: wan_link_samples_1m_202610_link_id_sampled_at_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_wan_samples_1m_part_link_time ATTACH PARTITION public.wan_link_samples_1m_202610_link_id_sampled_at_idx;


--
-- Name: wan_link_samples_1m_202610_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.wan_link_samples_1m_partitioned_pkey ATTACH PARTITION public.wan_link_samples_1m_202610_pkey;


--
-- Name: wan_link_samples_1m_202610_sampled_at_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.brin_wan_samples_1m_partitioned_time ATTACH PARTITION public.wan_link_samples_1m_202610_sampled_at_idx;


--
-- Name: wan_link_samples_1m_202611_link_id_sampled_at_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_wan_samples_1m_part_link_time ATTACH PARTITION public.wan_link_samples_1m_202611_link_id_sampled_at_idx;


--
-- Name: wan_link_samples_1m_202611_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.wan_link_samples_1m_partitioned_pkey ATTACH PARTITION public.wan_link_samples_1m_202611_pkey;


--
-- Name: wan_link_samples_1m_202611_sampled_at_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.brin_wan_samples_1m_partitioned_time ATTACH PARTITION public.wan_link_samples_1m_202611_sampled_at_idx;


--
-- Name: wan_link_samples_1m_202612_link_id_sampled_at_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_wan_samples_1m_part_link_time ATTACH PARTITION public.wan_link_samples_1m_202612_link_id_sampled_at_idx;


--
-- Name: wan_link_samples_1m_202612_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.wan_link_samples_1m_partitioned_pkey ATTACH PARTITION public.wan_link_samples_1m_202612_pkey;


--
-- Name: wan_link_samples_1m_202612_sampled_at_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.brin_wan_samples_1m_partitioned_time ATTACH PARTITION public.wan_link_samples_1m_202612_sampled_at_idx;


--
-- Name: wan_link_samples_1m_202701_link_id_sampled_at_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_wan_samples_1m_part_link_time ATTACH PARTITION public.wan_link_samples_1m_202701_link_id_sampled_at_idx;


--
-- Name: wan_link_samples_1m_202701_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.wan_link_samples_1m_partitioned_pkey ATTACH PARTITION public.wan_link_samples_1m_202701_pkey;


--
-- Name: wan_link_samples_1m_202701_sampled_at_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.brin_wan_samples_1m_partitioned_time ATTACH PARTITION public.wan_link_samples_1m_202701_sampled_at_idx;


--
-- Name: wan_link_samples_1m_202702_link_id_sampled_at_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.idx_wan_samples_1m_part_link_time ATTACH PARTITION public.wan_link_samples_1m_202702_link_id_sampled_at_idx;


--
-- Name: wan_link_samples_1m_202702_pkey; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.wan_link_samples_1m_partitioned_pkey ATTACH PARTITION public.wan_link_samples_1m_202702_pkey;


--
-- Name: wan_link_samples_1m_202702_sampled_at_idx; Type: INDEX ATTACH; Schema: public; Owner: -
--

ALTER INDEX public.brin_wan_samples_1m_partitioned_time ATTACH PARTITION public.wan_link_samples_1m_202702_sampled_at_idx;


--
-- Name: ai_document trg_ai_document_acl_principals; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_ai_document_acl_principals BEFORE INSERT OR UPDATE OF acl_json ON public.ai_document FOR EACH ROW EXECUTE FUNCTION public.nexora_rag_acl_principals_sync();


--
-- Name: ai_document_chunk trg_ai_document_chunk_search_tsv; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_ai_document_chunk_search_tsv BEFORE INSERT OR UPDATE OF search_text ON public.ai_document_chunk FOR EACH ROW EXECUTE FUNCTION public.nexora_rag_chunk_search_tsv();


--
-- Name: incident_ticket_events trg_incident_ticket_events_append_only; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_incident_ticket_events_append_only BEFORE DELETE OR UPDATE ON public.incident_ticket_events FOR EACH ROW EXECUTE FUNCTION public.prevent_incident_ticket_event_mutation();


--
-- Name: topology_links trg_locator_topology_generation; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_locator_topology_generation AFTER INSERT OR DELETE OR UPDATE ON public.topology_links FOR EACH ROW EXECUTE FUNCTION public.bump_locator_topology_generation();


--
-- Name: scheduled_job_authorization_grants trg_scheduled_job_grant_snapshot_immutable; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_scheduled_job_grant_snapshot_immutable BEFORE DELETE OR UPDATE ON public.scheduled_job_authorization_grants FOR EACH ROW EXECUTE FUNCTION public.prevent_scheduled_job_grant_snapshot_mutation();


--
-- Name: scheduled_job_runs trg_scheduled_job_run_snapshot_immutable; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_scheduled_job_run_snapshot_immutable BEFORE DELETE OR UPDATE ON public.scheduled_job_runs FOR EACH ROW EXECUTE FUNCTION public.prevent_scheduled_job_run_snapshot_mutation();


--
-- Name: service_catalog_versions trg_service_catalog_versions_immutable; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_service_catalog_versions_immutable BEFORE DELETE OR UPDATE ON public.service_catalog_versions FOR EACH ROW EXECUTE FUNCTION public.prevent_itsm_published_version_mutation();


--
-- Name: service_request_change_order_links trg_service_request_change_order_links_append_only; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_service_request_change_order_links_append_only BEFORE DELETE OR UPDATE ON public.service_request_change_order_links FOR EACH ROW EXECUTE FUNCTION public.prevent_service_request_change_order_link_mutation();


--
-- Name: service_request_events trg_service_request_events_append_only; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_service_request_events_append_only BEFORE DELETE OR UPDATE ON public.service_request_events FOR EACH ROW EXECUTE FUNCTION public.prevent_itsm_event_mutation();


--
-- Name: alert_events trg_sync_alert_events_delete; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_alert_events_delete AFTER DELETE ON public.alert_events FOR EACH ROW EXECUTE FUNCTION public.fn_sync_alert_events_delete();


--
-- Name: alert_events trg_sync_alert_events_insert; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_alert_events_insert AFTER INSERT ON public.alert_events FOR EACH ROW EXECUTE FUNCTION public.fn_sync_alert_events_insert();


--
-- Name: alert_events trg_sync_alert_events_update; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_alert_events_update AFTER UPDATE ON public.alert_events FOR EACH ROW EXECUTE FUNCTION public.fn_sync_alert_events_update();


--
-- Name: audit_events trg_sync_audit_events_insert; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_audit_events_insert AFTER INSERT ON public.audit_events FOR EACH ROW EXECUTE FUNCTION public.fn_sync_audit_events_insert();


--
-- Name: config_snapshots trg_sync_config_snapshots_delete; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_config_snapshots_delete AFTER DELETE ON public.config_snapshots FOR EACH ROW EXECUTE FUNCTION public.fn_sync_config_snapshots_delete();


--
-- Name: config_snapshots trg_sync_config_snapshots_insert; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_config_snapshots_insert AFTER INSERT ON public.config_snapshots FOR EACH ROW EXECUTE FUNCTION public.fn_sync_config_snapshots_insert();


--
-- Name: config_snapshots trg_sync_config_snapshots_update; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_config_snapshots_update AFTER UPDATE ON public.config_snapshots FOR EACH ROW EXECUTE FUNCTION public.fn_sync_config_snapshots_update();


--
-- Name: jobs trg_sync_jobs_insert; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_jobs_insert AFTER INSERT ON public.jobs FOR EACH ROW EXECUTE FUNCTION public.fn_sync_jobs_insert();


--
-- Name: jobs trg_sync_jobs_update; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_jobs_update AFTER UPDATE ON public.jobs FOR EACH ROW EXECUTE FUNCTION public.fn_sync_jobs_update();


--
-- Name: topology_discovery_runs trg_sync_topo_runs_insert; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_topo_runs_insert AFTER INSERT ON public.topology_discovery_runs FOR EACH ROW EXECUTE FUNCTION public.fn_sync_topo_runs_insert();


--
-- Name: topology_discovery_runs trg_sync_topo_runs_update; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_topo_runs_update AFTER UPDATE ON public.topology_discovery_runs FOR EACH ROW EXECUTE FUNCTION public.fn_sync_topo_runs_update();


--
-- Name: device_telemetry_samples trg_telemetry_to_perf_metrics; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_telemetry_to_perf_metrics AFTER INSERT ON public.device_telemetry_samples FOR EACH ROW EXECUTE FUNCTION public.fn_telemetry_to_perf_metrics();


--
-- Name: ticket_notification_attempts trg_ticket_notification_attempts_append_only; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_ticket_notification_attempts_append_only BEFORE DELETE OR UPDATE ON public.ticket_notification_attempts FOR EACH ROW EXECUTE FUNCTION public.prevent_itsm_event_mutation();


--
-- Name: ticket_sla_events trg_ticket_sla_events_append_only; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_ticket_sla_events_append_only BEFORE DELETE OR UPDATE ON public.ticket_sla_events FOR EACH ROW EXECUTE FUNCTION public.prevent_itsm_event_mutation();


--
-- Name: ticket_sla_policy_versions trg_ticket_sla_policy_versions_immutable; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_ticket_sla_policy_versions_immutable BEFORE DELETE OR UPDATE ON public.ticket_sla_policy_versions FOR EACH ROW EXECUTE FUNCTION public.prevent_itsm_published_version_mutation();


--
-- Name: ticket_work_calendar_versions trg_ticket_work_calendar_versions_immutable; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_ticket_work_calendar_versions_immutable BEFORE DELETE OR UPDATE ON public.ticket_work_calendar_versions FOR EACH ROW EXECUTE FUNCTION public.prevent_itsm_published_version_mutation();


--
-- Name: ai_agent_run ai_agent_run_agent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_agent_run
    ADD CONSTRAINT ai_agent_run_agent_id_fkey FOREIGN KEY (agent_id) REFERENCES public.ai_agent(id) ON DELETE CASCADE;


--
-- Name: ai_agent_step ai_agent_step_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_agent_step
    ADD CONSTRAINT ai_agent_step_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.ai_agent_run(id) ON DELETE CASCADE;


--
-- Name: ai_document_chunk ai_document_chunk_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_document_chunk
    ADD CONSTRAINT ai_document_chunk_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.ai_document(id) ON DELETE CASCADE;


--
-- Name: ai_document ai_document_knowledge_base_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_document
    ADD CONSTRAINT ai_document_knowledge_base_id_fkey FOREIGN KEY (knowledge_base_id) REFERENCES public.ai_knowledge_base(id) ON DELETE CASCADE;


--
-- Name: ai_document_revision ai_document_revision_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_document_revision
    ADD CONSTRAINT ai_document_revision_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.ai_document(id) ON DELETE CASCADE;


--
-- Name: ai_experiment_case_result ai_experiment_case_result_experiment_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_experiment_case_result
    ADD CONSTRAINT ai_experiment_case_result_experiment_run_id_fkey FOREIGN KEY (experiment_run_id) REFERENCES public.ai_experiment_run(id) ON DELETE RESTRICT;


--
-- Name: ai_knowledge_directory ai_knowledge_directory_knowledge_base_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_knowledge_directory
    ADD CONSTRAINT ai_knowledge_directory_knowledge_base_id_fkey FOREIGN KEY (knowledge_base_id) REFERENCES public.ai_knowledge_base(id) ON DELETE CASCADE;


--
-- Name: ai_knowledge_directory ai_knowledge_directory_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_knowledge_directory
    ADD CONSTRAINT ai_knowledge_directory_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.ai_knowledge_directory(id) ON DELETE CASCADE;


--
-- Name: ai_knowledge_directory_state ai_knowledge_directory_state_knowledge_base_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_knowledge_directory_state
    ADD CONSTRAINT ai_knowledge_directory_state_knowledge_base_id_fkey FOREIGN KEY (knowledge_base_id) REFERENCES public.ai_knowledge_base(id) ON DELETE CASCADE;


--
-- Name: ai_messages ai_messages_conversation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_messages
    ADD CONSTRAINT ai_messages_conversation_id_fkey FOREIGN KEY (conversation_id) REFERENCES public.ai_conversations(id) ON DELETE CASCADE;


--
-- Name: ai_model_acl ai_model_acl_model_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_model_acl
    ADD CONSTRAINT ai_model_acl_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.ai_model(id) ON DELETE CASCADE;


--
-- Name: ai_model_health_check ai_model_health_check_model_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_model_health_check
    ADD CONSTRAINT ai_model_health_check_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.ai_model(id) ON DELETE CASCADE;


--
-- Name: ai_model ai_model_provider_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_model
    ADD CONSTRAINT ai_model_provider_id_fkey FOREIGN KEY (provider_id) REFERENCES public.ai_provider(id) ON DELETE CASCADE;


--
-- Name: ai_model_route ai_model_route_model_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_model_route
    ADD CONSTRAINT ai_model_route_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.ai_model(id) ON DELETE CASCADE;


--
-- Name: ai_prompt_version ai_prompt_version_prompt_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_prompt_version
    ADD CONSTRAINT ai_prompt_version_prompt_id_fkey FOREIGN KEY (prompt_id) REFERENCES public.ai_prompt(id) ON DELETE CASCADE;


--
-- Name: ai_provider_key_audit ai_provider_key_audit_provider_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_provider_key_audit
    ADD CONSTRAINT ai_provider_key_audit_provider_id_fkey FOREIGN KEY (provider_id) REFERENCES public.ai_provider(id) ON DELETE CASCADE;


--
-- Name: ai_provider_key_rotation ai_provider_key_rotation_provider_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_provider_key_rotation
    ADD CONSTRAINT ai_provider_key_rotation_provider_id_fkey FOREIGN KEY (provider_id) REFERENCES public.ai_provider(id) ON DELETE CASCADE;


--
-- Name: ai_shadow_observation ai_shadow_observation_experiment_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_shadow_observation
    ADD CONSTRAINT ai_shadow_observation_experiment_run_id_fkey FOREIGN KEY (experiment_run_id) REFERENCES public.ai_experiment_run(id) ON DELETE RESTRICT;


--
-- Name: ai_user_model_preference ai_user_model_preference_model_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ai_user_model_preference
    ADD CONSTRAINT ai_user_model_preference_model_id_fkey FOREIGN KEY (model_id) REFERENCES public.ai_model(id) ON DELETE CASCADE;


--
-- Name: alarms alarms_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alarms
    ADD CONSTRAINT alarms_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: alert_activity alert_activity_alert_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_activity
    ADD CONSTRAINT alert_activity_alert_id_fkey FOREIGN KEY (alert_id) REFERENCES public.alert_events(id) ON DELETE CASCADE;


--
-- Name: alert_correlations alert_correlations_alert_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_correlations
    ADD CONSTRAINT alert_correlations_alert_id_fkey FOREIGN KEY (alert_id) REFERENCES public.alert_events(id) ON DELETE CASCADE;


--
-- Name: alert_rule_history alert_rule_history_rule_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_rule_history
    ADD CONSTRAINT alert_rule_history_rule_id_fkey FOREIGN KEY (rule_id) REFERENCES public.alert_rules(id) ON DELETE CASCADE;


--
-- Name: alert_rule_history alert_rule_history_settings_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alert_rule_history
    ADD CONSTRAINT alert_rule_history_settings_id_fkey FOREIGN KEY (settings_id) REFERENCES public.alert_rule_settings(id);


--
-- Name: arp_table arp_table_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.arp_table
    ADD CONSTRAINT arp_table_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: asset_chassis_members asset_chassis_members_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_chassis_members
    ADD CONSTRAINT asset_chassis_members_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES public.physical_assets(id) ON DELETE CASCADE;


--
-- Name: asset_remote_desktop_profiles asset_remote_desktop_profiles_admin_credential_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_remote_desktop_profiles
    ADD CONSTRAINT asset_remote_desktop_profiles_admin_credential_fkey FOREIGN KEY (admin_credential_id) REFERENCES public.credentials(id) ON DELETE RESTRICT;


--
-- Name: asset_remote_desktop_profiles asset_remote_desktop_profiles_asset_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_remote_desktop_profiles
    ADD CONSTRAINT asset_remote_desktop_profiles_asset_fkey FOREIGN KEY (asset_id) REFERENCES public.physical_assets(id) ON DELETE CASCADE;


--
-- Name: asset_remote_desktop_profiles asset_remote_desktop_profiles_normal_credential_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_remote_desktop_profiles
    ADD CONSTRAINT asset_remote_desktop_profiles_normal_credential_fkey FOREIGN KEY (normal_credential_id) REFERENCES public.credentials(id) ON DELETE RESTRICT;


--
-- Name: asset_stack_members asset_stack_members_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_stack_members
    ADD CONSTRAINT asset_stack_members_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES public.physical_assets(id) ON DELETE CASCADE;


--
-- Name: asset_stack_members asset_stack_members_rack_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_stack_members
    ADD CONSTRAINT asset_stack_members_rack_id_fkey FOREIGN KEY (rack_id) REFERENCES public.racks(id) ON DELETE SET NULL;


--
-- Name: asset_stack_members asset_stack_members_replaced_by_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_stack_members
    ADD CONSTRAINT asset_stack_members_replaced_by_id_fkey FOREIGN KEY (replaced_by_id) REFERENCES public.asset_stack_members(id) ON DELETE SET NULL;


--
-- Name: asset_web_access_profiles asset_web_access_profiles_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.asset_web_access_profiles
    ADD CONSTRAINT asset_web_access_profiles_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES public.physical_assets(id) ON DELETE CASCADE;


--
-- Name: bgp_route_table bgp_route_table_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.bgp_route_table
    ADD CONSTRAINT bgp_route_table_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: capacity_snapshots capacity_snapshots_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.capacity_snapshots
    ADD CONSTRAINT capacity_snapshots_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id);


--
-- Name: change_order_control_sheet_attachments change_order_control_sheet_attachments_order_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.change_order_control_sheet_attachments
    ADD CONSTRAINT change_order_control_sheet_attachments_order_id_fkey FOREIGN KEY (order_id) REFERENCES public.change_orders(id) ON DELETE CASCADE;


--
-- Name: cmdb_collection_snapshots cmdb_collection_snapshots_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cmdb_collection_snapshots
    ADD CONSTRAINT cmdb_collection_snapshots_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: cmdb_device_interface_address_observations cmdb_device_interface_address_observations_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cmdb_device_interface_address_observations
    ADD CONSTRAINT cmdb_device_interface_address_observations_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: cmdb_device_interface_observations cmdb_device_interface_observations_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cmdb_device_interface_observations
    ADD CONSTRAINT cmdb_device_interface_observations_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: cmdb_device_vlan_observations cmdb_device_vlan_observations_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cmdb_device_vlan_observations
    ADD CONSTRAINT cmdb_device_vlan_observations_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: cmdb_device_vlan_port_observations cmdb_device_vlan_port_observations_device_id_vlan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cmdb_device_vlan_port_observations
    ADD CONSTRAINT cmdb_device_vlan_port_observations_device_id_vlan_id_fkey FOREIGN KEY (device_id, vlan_id) REFERENCES public.cmdb_device_vlan_observations(device_id, vlan_id) ON DELETE CASCADE;


--
-- Name: collector_task_queue collector_task_queue_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.collector_task_queue
    ADD CONSTRAINT collector_task_queue_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: compliance_findings compliance_findings_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compliance_findings
    ADD CONSTRAINT compliance_findings_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id);


--
-- Name: compliance_findings compliance_findings_rule_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compliance_findings
    ADD CONSTRAINT compliance_findings_rule_id_fkey FOREIGN KEY (rule_id) REFERENCES public.compliance_rules(id);


--
-- Name: compliance_findings compliance_findings_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.compliance_findings
    ADD CONSTRAINT compliance_findings_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.compliance_runs(id);


--
-- Name: config_backup_run_devices config_backup_run_devices_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_backup_run_devices
    ADD CONSTRAINT config_backup_run_devices_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE SET NULL;


--
-- Name: config_backup_run_devices config_backup_run_devices_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_backup_run_devices
    ADD CONSTRAINT config_backup_run_devices_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.config_backup_runs(id) ON DELETE CASCADE;


--
-- Name: config_backups config_backups_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_backups
    ADD CONSTRAINT config_backups_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: config_drift_results config_drift_results_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_drift_results
    ADD CONSTRAINT config_drift_results_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id);


--
-- Name: config_snapshots config_snapshots_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_snapshots
    ADD CONSTRAINT config_snapshots_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id);


--
-- Name: config_snapshots config_snapshots_storage_config_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.config_snapshots
    ADD CONSTRAINT config_snapshots_storage_config_id_fkey FOREIGN KEY (storage_config_id) REFERENCES public.storage_provider_configs(id) ON DELETE RESTRICT;


--
-- Name: credential_password_sync_jobs credential_password_sync_jobs_job_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.credential_password_sync_jobs
    ADD CONSTRAINT credential_password_sync_jobs_job_id_fkey FOREIGN KEY (job_id) REFERENCES public.jobs(id) ON DELETE CASCADE;


--
-- Name: credential_password_sync_targets credential_password_sync_targets_job_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.credential_password_sync_targets
    ADD CONSTRAINT credential_password_sync_targets_job_id_fkey FOREIGN KEY (job_id) REFERENCES public.credential_password_sync_jobs(job_id) ON DELETE CASCADE;


--
-- Name: credential_password_sync_targets credential_password_sync_targets_job_target_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.credential_password_sync_targets
    ADD CONSTRAINT credential_password_sync_targets_job_target_id_fkey FOREIGN KEY (job_target_id) REFERENCES public.job_targets(id) ON DELETE CASCADE;


--
-- Name: device_collection_status device_collection_status_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.device_collection_status
    ADD CONSTRAINT device_collection_status_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: device_health_samples device_health_samples_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.device_health_samples
    ADD CONSTRAINT device_health_samples_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id);


--
-- Name: device_telemetry_hourly device_telemetry_hourly_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.device_telemetry_hourly
    ADD CONSTRAINT device_telemetry_hourly_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: device_telemetry_samples device_telemetry_samples_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.device_telemetry_samples
    ADD CONSTRAINT device_telemetry_samples_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: discovery_observations discovery_observations_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.discovery_observations
    ADD CONSTRAINT discovery_observations_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.discovery_runs(id) ON DELETE CASCADE;


--
-- Name: discovery_observations discovery_observations_source_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.discovery_observations
    ADD CONSTRAINT discovery_observations_source_device_id_fkey FOREIGN KEY (source_device_id) REFERENCES public.devices(id) ON DELETE SET NULL;


--
-- Name: execution_device_results execution_device_results_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.execution_device_results
    ADD CONSTRAINT execution_device_results_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.playbook_executions(id);


--
-- Name: devices fk_devices_platform_profile; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.devices
    ADD CONSTRAINT fk_devices_platform_profile FOREIGN KEY (platform_profile_id) REFERENCES public.platform_profiles(id) ON DELETE SET NULL NOT VALID;


--
-- Name: ip_addresses fk_ip_addresses_device; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ip_addresses
    ADD CONSTRAINT fk_ip_addresses_device FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE SET NULL NOT VALID;


--
-- Name: ip_addresses fk_ip_addresses_interface; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ip_addresses
    ADD CONSTRAINT fk_ip_addresses_interface FOREIGN KEY (interface_id) REFERENCES public.interfaces(id) ON DELETE SET NULL NOT VALID;


--
-- Name: ip_addresses fk_ip_addresses_pool; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ip_addresses
    ADD CONSTRAINT fk_ip_addresses_pool FOREIGN KEY (pool_id) REFERENCES public.ipam_pools(id) ON DELETE RESTRICT;


--
-- Name: ipam_fhrp_groups fk_ipam_fhrp_group_address_space_tenant; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_groups
    ADD CONSTRAINT fk_ipam_fhrp_group_address_space_tenant FOREIGN KEY (address_space_id, security_tenant_id) REFERENCES public.ipam_address_spaces(id, security_tenant_id) ON DELETE RESTRICT;


--
-- Name: ipam_dhcp_leases fk_ipam_lease_address_space; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_dhcp_leases
    ADD CONSTRAINT fk_ipam_lease_address_space FOREIGN KEY (address_space_id) REFERENCES public.ipam_address_spaces(id) ON DELETE RESTRICT;


--
-- Name: ipam_dhcp_leases fk_ipam_lease_pool; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_dhcp_leases
    ADD CONSTRAINT fk_ipam_lease_pool FOREIGN KEY (pool_id) REFERENCES public.ipam_pools(id) ON DELETE RESTRICT;


--
-- Name: ipam_pools fk_ipam_pools_address_space; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_pools
    ADD CONSTRAINT fk_ipam_pools_address_space FOREIGN KEY (address_space_id) REFERENCES public.ipam_address_spaces(id) ON DELETE RESTRICT;


--
-- Name: ipam_vips fk_ipam_vips_address_space; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_vips
    ADD CONSTRAINT fk_ipam_vips_address_space FOREIGN KEY (address_space_id) REFERENCES public.ipam_address_spaces(id) ON DELETE RESTRICT;


--
-- Name: ipam_vips fk_ipam_vips_prefix; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_vips
    ADD CONSTRAINT fk_ipam_vips_prefix FOREIGN KEY (prefix_id) REFERENCES public.prefixes(id) ON DELETE RESTRICT;


--
-- Name: platform_profiles fk_platform_profiles_current_release; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_profiles
    ADD CONSTRAINT fk_platform_profiles_current_release FOREIGN KEY (current_release_id) REFERENCES public.platform_releases(id) ON DELETE SET NULL NOT VALID;


--
-- Name: telemetry_config_jobs fk_telemetry_config_jobs_device_config_tenant; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_config_jobs
    ADD CONSTRAINT fk_telemetry_config_jobs_device_config_tenant FOREIGN KEY (device_config_id, tenant_id) REFERENCES public.telemetry_device_configs(id, tenant_id) ON DELETE RESTRICT;


--
-- Name: telemetry_config_jobs fk_telemetry_config_jobs_subscription_tenant; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_config_jobs
    ADD CONSTRAINT fk_telemetry_config_jobs_subscription_tenant FOREIGN KEY (subscription_id, tenant_id) REFERENCES public.telemetry_subscriptions(id, tenant_id) ON DELETE RESTRICT;


--
-- Name: telemetry_config_jobs fk_telemetry_config_jobs_telemetry_collector; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_config_jobs
    ADD CONSTRAINT fk_telemetry_config_jobs_telemetry_collector FOREIGN KEY (collector_id) REFERENCES public.telemetry_collectors(id) ON DELETE RESTRICT;


--
-- Name: telemetry_device_configs fk_telemetry_device_configs_device_asset; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_device_configs
    ADD CONSTRAINT fk_telemetry_device_configs_device_asset FOREIGN KEY (device_id, asset_id) REFERENCES public.devices(id, asset_id) ON DELETE RESTRICT;


--
-- Name: telemetry_device_configs fk_telemetry_device_configs_device_tenant; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_device_configs
    ADD CONSTRAINT fk_telemetry_device_configs_device_tenant FOREIGN KEY (device_id, tenant_id) REFERENCES public.devices(id, tenant_id) ON DELETE RESTRICT;


--
-- Name: telemetry_device_configs fk_telemetry_device_configs_telemetry_collector; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_device_configs
    ADD CONSTRAINT fk_telemetry_device_configs_telemetry_collector FOREIGN KEY (collector_id) REFERENCES public.telemetry_collectors(id) ON DELETE RESTRICT;


--
-- Name: telemetry_device_configs fk_telemetry_device_configs_tls_tenant; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_device_configs
    ADD CONSTRAINT fk_telemetry_device_configs_tls_tenant FOREIGN KEY (tls_profile_id, tenant_id) REFERENCES public.telemetry_tls_profiles(id, tenant_id) ON DELETE RESTRICT;


--
-- Name: telemetry_subscription_runtime fk_telemetry_subscription_runtime_subscription_tenant; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscription_runtime
    ADD CONSTRAINT fk_telemetry_subscription_runtime_subscription_tenant FOREIGN KEY (subscription_id, tenant_id) REFERENCES public.telemetry_subscriptions(id, tenant_id) ON DELETE RESTRICT;


--
-- Name: telemetry_subscriptions fk_telemetry_subscriptions_config_tenant; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscriptions
    ADD CONSTRAINT fk_telemetry_subscriptions_config_tenant FOREIGN KEY (config_id, tenant_id) REFERENCES public.telemetry_device_configs(id, tenant_id) ON DELETE RESTRICT;


--
-- Name: telemetry_subscriptions fk_telemetry_subscriptions_template_tenant_version; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscriptions
    ADD CONSTRAINT fk_telemetry_subscriptions_template_tenant_version FOREIGN KEY (template_id, tenant_id, template_version) REFERENCES public.telemetry_subscription_templates(id, tenant_id, version) ON DELETE RESTRICT;


--
-- Name: incident_ticket_events incident_ticket_events_ticket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_ticket_events
    ADD CONSTRAINT incident_ticket_events_ticket_id_fkey FOREIGN KEY (ticket_id) REFERENCES public.incident_tickets(id) ON DELETE RESTRICT;


--
-- Name: incident_ticket_links incident_ticket_links_change_order_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_ticket_links
    ADD CONSTRAINT incident_ticket_links_change_order_id_fkey FOREIGN KEY (change_order_id) REFERENCES public.change_orders(id) ON DELETE RESTRICT;


--
-- Name: incident_ticket_links incident_ticket_links_ticket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_ticket_links
    ADD CONSTRAINT incident_ticket_links_ticket_id_fkey FOREIGN KEY (ticket_id) REFERENCES public.incident_tickets(id) ON DELETE RESTRICT;


--
-- Name: incident_tickets incident_tickets_assigned_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_tickets
    ADD CONSTRAINT incident_tickets_assigned_group_id_fkey FOREIGN KEY (assigned_group_id) REFERENCES public.ticket_assignment_groups(id) ON DELETE SET NULL;


--
-- Name: incident_tickets incident_tickets_assignee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_tickets
    ADD CONSTRAINT incident_tickets_assignee_id_fkey FOREIGN KEY (assignee_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: incident_tickets incident_tickets_merged_into_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_tickets
    ADD CONSTRAINT incident_tickets_merged_into_id_fkey FOREIGN KEY (merged_into_id) REFERENCES public.incident_tickets(id) ON DELETE RESTRICT;


--
-- Name: incident_tickets incident_tickets_source_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.incident_tickets
    ADD CONSTRAINT incident_tickets_source_incident_id_fkey FOREIGN KEY (source_incident_id) REFERENCES public.monitoring_incidents(id) ON DELETE RESTRICT;


--
-- Name: inspection_results inspection_results_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inspection_results
    ADD CONSTRAINT inspection_results_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id);


--
-- Name: inspection_results inspection_results_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inspection_results
    ADD CONSTRAINT inspection_results_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.inspection_runs(id);


--
-- Name: inspection_runs inspection_runs_schedule_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inspection_runs
    ADD CONSTRAINT inspection_runs_schedule_id_fkey FOREIGN KEY (schedule_id) REFERENCES public.inspection_schedules(id);


--
-- Name: interfaces interfaces_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.interfaces
    ADD CONSTRAINT interfaces_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: interfaces interfaces_parent_interface_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.interfaces
    ADD CONSTRAINT interfaces_parent_interface_id_fkey FOREIGN KEY (parent_interface_id) REFERENCES public.interfaces(id) ON DELETE SET NULL;


--
-- Name: ip_addresses ip_addresses_address_space_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ip_addresses
    ADD CONSTRAINT ip_addresses_address_space_id_fkey FOREIGN KEY (address_space_id) REFERENCES public.ipam_address_spaces(id) ON DELETE RESTRICT;


--
-- Name: ip_addresses ip_addresses_subnet_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ip_addresses
    ADD CONSTRAINT ip_addresses_subnet_id_fkey FOREIGN KEY (subnet_id) REFERENCES public.prefixes(id) ON DELETE CASCADE;


--
-- Name: ipam_address_spaces ipam_address_spaces_tenant_fk; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_address_spaces
    ADD CONSTRAINT ipam_address_spaces_tenant_fk FOREIGN KEY (security_tenant_id) REFERENCES public.tenants(id) ON DELETE RESTRICT;


--
-- Name: ipam_address_spaces ipam_address_spaces_vrf_tenant_fk; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_address_spaces
    ADD CONSTRAINT ipam_address_spaces_vrf_tenant_fk FOREIGN KEY (vrf_id, security_tenant_id) REFERENCES public.vrfs(id, tenant_id) ON DELETE RESTRICT;


--
-- Name: ipam_aggregates ipam_aggregates_rir_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_aggregates
    ADD CONSTRAINT ipam_aggregates_rir_id_fkey FOREIGN KEY (rir_id) REFERENCES public.ipam_rirs(id) ON DELETE RESTRICT;


--
-- Name: ipam_asns ipam_asns_rir_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_asns
    ADD CONSTRAINT ipam_asns_rir_id_fkey FOREIGN KEY (rir_id) REFERENCES public.ipam_rirs(id) ON DELETE RESTRICT;


--
-- Name: ipam_asns ipam_asns_site_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_asns
    ADD CONSTRAINT ipam_asns_site_id_fkey FOREIGN KEY (site_id) REFERENCES public.sites(id) ON DELETE SET NULL;


--
-- Name: ipam_current_endpoint_observations ipam_current_endpoint_observations_source_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_current_endpoint_observations
    ADD CONSTRAINT ipam_current_endpoint_observations_source_device_id_fkey FOREIGN KEY (source_device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: ipam_current_fdb_observations ipam_current_fdb_observations_source_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_current_fdb_observations
    ADD CONSTRAINT ipam_current_fdb_observations_source_device_id_fkey FOREIGN KEY (source_device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: ipam_current_fhrp_collection_states ipam_current_fhrp_collection_states_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_current_fhrp_collection_states
    ADD CONSTRAINT ipam_current_fhrp_collection_states_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: ipam_current_fhrp_observations ipam_current_fhrp_observations_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_current_fhrp_observations
    ADD CONSTRAINT ipam_current_fhrp_observations_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: ipam_device_routing_contexts ipam_device_routing_contexts_address_space_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_device_routing_contexts
    ADD CONSTRAINT ipam_device_routing_contexts_address_space_id_fkey FOREIGN KEY (address_space_id) REFERENCES public.ipam_address_spaces(id) ON DELETE RESTRICT;


--
-- Name: ipam_device_routing_contexts ipam_device_routing_contexts_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_device_routing_contexts
    ADD CONSTRAINT ipam_device_routing_contexts_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: ipam_discovery_observations ipam_discovery_observations_snapshot_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_discovery_observations
    ADD CONSTRAINT ipam_discovery_observations_snapshot_id_fkey FOREIGN KEY (snapshot_id) REFERENCES public.ipam_discovery_snapshots(id) ON DELETE CASCADE;


--
-- Name: ipam_endpoint_collection_states ipam_endpoint_collection_states_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_endpoint_collection_states
    ADD CONSTRAINT ipam_endpoint_collection_states_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: ipam_fhrp_group_members ipam_fhrp_group_members_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_group_members
    ADD CONSTRAINT ipam_fhrp_group_members_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE RESTRICT;


--
-- Name: ipam_fhrp_group_members ipam_fhrp_group_members_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_group_members
    ADD CONSTRAINT ipam_fhrp_group_members_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.ipam_fhrp_groups(id) ON DELETE RESTRICT;


--
-- Name: ipam_fhrp_group_members ipam_fhrp_group_members_interface_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_group_members
    ADD CONSTRAINT ipam_fhrp_group_members_interface_id_fkey FOREIGN KEY (interface_id) REFERENCES public.interfaces(id) ON DELETE SET NULL;


--
-- Name: ipam_fhrp_group_vips ipam_fhrp_group_vips_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_group_vips
    ADD CONSTRAINT ipam_fhrp_group_vips_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.ipam_fhrp_groups(id) ON DELETE RESTRICT;


--
-- Name: ipam_fhrp_group_vips ipam_fhrp_group_vips_vip_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_group_vips
    ADD CONSTRAINT ipam_fhrp_group_vips_vip_id_fkey FOREIGN KEY (vip_id) REFERENCES public.ipam_vips(id) ON DELETE RESTRICT;


--
-- Name: ipam_fhrp_groups ipam_fhrp_groups_security_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_fhrp_groups
    ADD CONSTRAINT ipam_fhrp_groups_security_tenant_id_fkey FOREIGN KEY (security_tenant_id) REFERENCES public.tenants(id) ON DELETE RESTRICT;


--
-- Name: ipam_pools ipam_pools_prefix_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_pools
    ADD CONSTRAINT ipam_pools_prefix_id_fkey FOREIGN KEY (prefix_id) REFERENCES public.prefixes(id) ON DELETE CASCADE;


--
-- Name: ipam_pools ipam_pools_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_pools
    ADD CONSTRAINT ipam_pools_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE SET NULL;


--
-- Name: ipam_vips ipam_vips_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_vips
    ADD CONSTRAINT ipam_vips_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE SET NULL;


--
-- Name: ipam_vips ipam_vips_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_vips
    ADD CONSTRAINT ipam_vips_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE SET NULL;


--
-- Name: ipam_vrf_route_targets ipam_vrf_route_targets_route_target_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_vrf_route_targets
    ADD CONSTRAINT ipam_vrf_route_targets_route_target_id_fkey FOREIGN KEY (route_target_id) REFERENCES public.ipam_route_targets(id) ON DELETE CASCADE;


--
-- Name: ipam_vrf_route_targets ipam_vrf_route_targets_vrf_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ipam_vrf_route_targets
    ADD CONSTRAINT ipam_vrf_route_targets_vrf_id_fkey FOREIGN KEY (vrf_id) REFERENCES public.vrfs(id) ON DELETE CASCADE;


--
-- Name: job_artifacts job_artifacts_job_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_artifacts
    ADD CONSTRAINT job_artifacts_job_id_fkey FOREIGN KEY (job_id) REFERENCES public.jobs(id) ON DELETE CASCADE;


--
-- Name: job_events job_events_job_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_events
    ADD CONSTRAINT job_events_job_id_fkey FOREIGN KEY (job_id) REFERENCES public.jobs(id) ON DELETE CASCADE;


--
-- Name: job_steps job_steps_job_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_steps
    ADD CONSTRAINT job_steps_job_id_fkey FOREIGN KEY (job_id) REFERENCES public.jobs(id) ON DELETE CASCADE;


--
-- Name: job_targets job_targets_job_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.job_targets
    ADD CONSTRAINT job_targets_job_id_fkey FOREIGN KEY (job_id) REFERENCES public.jobs(id) ON DELETE CASCADE;


--
-- Name: jobs jobs_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.jobs
    ADD CONSTRAINT jobs_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id);


--
-- Name: kb_product_alias kb_product_alias_tenant_id_product_model_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_alias
    ADD CONSTRAINT kb_product_alias_tenant_id_product_model_id_fkey FOREIGN KEY (tenant_id, product_model_id) REFERENCES public.kb_product_model(tenant_id, id) ON DELETE RESTRICT;


--
-- Name: kb_product_family kb_product_family_tenant_id_vendor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_family
    ADD CONSTRAINT kb_product_family_tenant_id_vendor_id_fkey FOREIGN KEY (tenant_id, vendor_id) REFERENCES public.kb_vendor(tenant_id, id) ON DELETE RESTRICT;


--
-- Name: kb_product_model kb_product_model_tenant_id_series_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_model
    ADD CONSTRAINT kb_product_model_tenant_id_series_id_fkey FOREIGN KEY (tenant_id, series_id) REFERENCES public.kb_product_series(tenant_id, id) ON DELETE RESTRICT;


--
-- Name: kb_product_series kb_product_series_tenant_id_family_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.kb_product_series
    ADD CONSTRAINT kb_product_series_tenant_id_family_id_fkey FOREIGN KEY (tenant_id, family_id) REFERENCES public.kb_product_family(tenant_id, id) ON DELETE RESTRICT;


--
-- Name: librenms_device_bindings librenms_device_bindings_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.librenms_device_bindings
    ADD CONSTRAINT librenms_device_bindings_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES public.physical_assets(id) ON DELETE CASCADE;


--
-- Name: librenms_device_bindings librenms_device_bindings_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.librenms_device_bindings
    ADD CONSTRAINT librenms_device_bindings_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: librenms_device_bindings librenms_device_bindings_instance_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.librenms_device_bindings
    ADD CONSTRAINT librenms_device_bindings_instance_id_fkey FOREIGN KEY (instance_id) REFERENCES public.librenms_instances(id) ON DELETE RESTRICT;


--
-- Name: librenms_instances librenms_instances_token_credential_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.librenms_instances
    ADD CONSTRAINT librenms_instances_token_credential_id_fkey FOREIGN KEY (token_credential_id) REFERENCES public.credentials(id) ON DELETE SET NULL;


--
-- Name: links links_source_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.links
    ADD CONSTRAINT links_source_device_id_fkey FOREIGN KEY (source_device_id) REFERENCES public.devices(id);


--
-- Name: links links_target_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.links
    ADD CONSTRAINT links_target_device_id_fkey FOREIGN KEY (target_device_id) REFERENCES public.devices(id);


--
-- Name: locator_history locator_history_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_history
    ADD CONSTRAINT locator_history_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.locator_runs(id) ON DELETE SET NULL;


--
-- Name: locator_observations locator_observations_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_observations
    ADD CONSTRAINT locator_observations_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: locator_observations locator_observations_query_task_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_observations
    ADD CONSTRAINT locator_observations_query_task_id_fkey FOREIGN KEY (query_task_id) REFERENCES public.locator_query_tasks(id) ON DELETE SET NULL;


--
-- Name: locator_query_tasks locator_query_tasks_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_query_tasks
    ADD CONSTRAINT locator_query_tasks_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE SET NULL;


--
-- Name: locator_run_tasks locator_run_tasks_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_run_tasks
    ADD CONSTRAINT locator_run_tasks_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.locator_runs(id) ON DELETE CASCADE;


--
-- Name: locator_run_tasks locator_run_tasks_task_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.locator_run_tasks
    ADD CONSTRAINT locator_run_tasks_task_id_fkey FOREIGN KEY (task_id) REFERENCES public.locator_query_tasks(id) ON DELETE CASCADE;


--
-- Name: mac_table mac_table_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mac_table
    ADD CONSTRAINT mac_table_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: monitoring_collection_assignments monitoring_collection_assignments_collector_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_collection_assignments
    ADD CONSTRAINT monitoring_collection_assignments_collector_id_fkey FOREIGN KEY (collector_id) REFERENCES public.monitoring_collectors(id);


--
-- Name: monitoring_collection_assignments monitoring_collection_assignments_module_variant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_collection_assignments
    ADD CONSTRAINT monitoring_collection_assignments_module_variant_id_fkey FOREIGN KEY (module_variant_id) REFERENCES public.snmp_module_variants(id);


--
-- Name: monitoring_config_versions monitoring_config_versions_collector_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_config_versions
    ADD CONSTRAINT monitoring_config_versions_collector_id_fkey FOREIGN KEY (collector_id) REFERENCES public.monitoring_collectors(id);


--
-- Name: monitoring_incident_alerts monitoring_incident_alerts_alert_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_incident_alerts
    ADD CONSTRAINT monitoring_incident_alerts_alert_id_fkey FOREIGN KEY (alert_id) REFERENCES public.alert_events(id) ON DELETE CASCADE;


--
-- Name: monitoring_incident_alerts monitoring_incident_alerts_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_incident_alerts
    ADD CONSTRAINT monitoring_incident_alerts_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.monitoring_incidents(id) ON DELETE CASCADE;


--
-- Name: monitoring_incident_timeline monitoring_incident_timeline_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_incident_timeline
    ADD CONSTRAINT monitoring_incident_timeline_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.monitoring_incidents(id) ON DELETE CASCADE;


--
-- Name: monitoring_target_snapshots monitoring_target_snapshots_collector_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.monitoring_target_snapshots
    ADD CONSTRAINT monitoring_target_snapshots_collector_id_fkey FOREIGN KEY (collector_id) REFERENCES public.monitoring_collectors(id);


--
-- Name: neighbor_table neighbor_table_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.neighbor_table
    ADD CONSTRAINT neighbor_table_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: network_device_access_slots network_device_access_slots_canonical_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.network_device_access_slots
    ADD CONSTRAINT network_device_access_slots_canonical_device_id_fkey FOREIGN KEY (canonical_device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: odf_frames odf_frames_site_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.odf_frames
    ADD CONSTRAINT odf_frames_site_id_fkey FOREIGN KEY (site_id) REFERENCES public.sites(id) ON DELETE CASCADE;


--
-- Name: odf_ports odf_ports_frame_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.odf_ports
    ADD CONSTRAINT odf_ports_frame_id_fkey FOREIGN KEY (frame_id) REFERENCES public.odf_frames(id) ON DELETE CASCADE;


--
-- Name: odf_ports odf_ports_tray_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.odf_ports
    ADD CONSTRAINT odf_ports_tray_id_fkey FOREIGN KEY (tray_id) REFERENCES public.odf_trays(id) ON DELETE CASCADE;


--
-- Name: odf_trays odf_trays_frame_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.odf_trays
    ADD CONSTRAINT odf_trays_frame_id_fkey FOREIGN KEY (frame_id) REFERENCES public.odf_frames(id) ON DELETE CASCADE;


--
-- Name: pam_access_requests pam_access_requests_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_access_requests
    ADD CONSTRAINT pam_access_requests_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES public.physical_assets(id) ON DELETE SET NULL;


--
-- Name: pam_command_outputs pam_command_outputs_command_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_command_outputs
    ADD CONSTRAINT pam_command_outputs_command_event_id_fkey FOREIGN KEY (command_event_id) REFERENCES public.pam_command_events(id) ON DELETE CASCADE;


--
-- Name: pam_session_tokens pam_session_tokens_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_session_tokens
    ADD CONSTRAINT pam_session_tokens_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES public.physical_assets(id) ON DELETE CASCADE;


--
-- Name: pam_session_tokens pam_session_tokens_request_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_session_tokens
    ADD CONSTRAINT pam_session_tokens_request_id_fkey FOREIGN KEY (request_id) REFERENCES public.pam_access_requests(id);


--
-- Name: pam_sessions pam_sessions_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_sessions
    ADD CONSTRAINT pam_sessions_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES public.physical_assets(id) ON DELETE SET NULL;


--
-- Name: pam_sessions pam_sessions_storage_config_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pam_sessions
    ADD CONSTRAINT pam_sessions_storage_config_id_fkey FOREIGN KEY (storage_config_id) REFERENCES public.storage_provider_configs(id) ON DELETE RESTRICT;


--
-- Name: parser_template_audit_logs parser_template_audit_logs_template_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parser_template_audit_logs
    ADD CONSTRAINT parser_template_audit_logs_template_id_fkey FOREIGN KEY (template_id) REFERENCES public.parser_templates(id) ON DELETE CASCADE;


--
-- Name: parser_template_audit_logs parser_template_audit_logs_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parser_template_audit_logs
    ADD CONSTRAINT parser_template_audit_logs_version_id_fkey FOREIGN KEY (version_id) REFERENCES public.parser_template_versions(id) ON DELETE CASCADE;


--
-- Name: parser_template_versions parser_template_versions_template_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parser_template_versions
    ADD CONSTRAINT parser_template_versions_template_id_fkey FOREIGN KEY (template_id) REFERENCES public.parser_templates(id) ON DELETE CASCADE;


--
-- Name: parser_templates parser_templates_platform_profile_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parser_templates
    ADD CONSTRAINT parser_templates_platform_profile_id_fkey FOREIGN KEY (platform_profile_id) REFERENCES public.platform_profiles(id) ON DELETE SET NULL;


--
-- Name: parser_test_samples parser_test_samples_template_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parser_test_samples
    ADD CONSTRAINT parser_test_samples_template_version_id_fkey FOREIGN KEY (template_version_id) REFERENCES public.parser_template_versions(id) ON DELETE CASCADE;


--
-- Name: performance_metrics performance_metrics_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performance_metrics
    ADD CONSTRAINT performance_metrics_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: platform_identification_rules platform_identification_rules_platform_profile_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_identification_rules
    ADD CONSTRAINT platform_identification_rules_platform_profile_id_fkey FOREIGN KEY (platform_profile_id) REFERENCES public.platform_profiles(id) ON DELETE CASCADE;


--
-- Name: platform_release_actions platform_release_actions_action_code_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_release_actions
    ADD CONSTRAINT platform_release_actions_action_code_fkey FOREIGN KEY (action_code) REFERENCES public.action_definitions(action_code) ON DELETE RESTRICT;


--
-- Name: platform_release_actions platform_release_actions_release_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_release_actions
    ADD CONSTRAINT platform_release_actions_release_id_fkey FOREIGN KEY (release_id) REFERENCES public.platform_releases(id) ON DELETE CASCADE;


--
-- Name: platform_release_audit_logs platform_release_audit_logs_release_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_release_audit_logs
    ADD CONSTRAINT platform_release_audit_logs_release_id_fkey FOREIGN KEY (release_id) REFERENCES public.platform_releases(id) ON DELETE CASCADE;


--
-- Name: platform_releases platform_releases_profile_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_releases
    ADD CONSTRAINT platform_releases_profile_id_fkey FOREIGN KEY (profile_id) REFERENCES public.platform_profiles(id) ON DELETE CASCADE;


--
-- Name: playbook_execution_approvals playbook_execution_approvals_execution_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.playbook_execution_approvals
    ADD CONSTRAINT playbook_execution_approvals_execution_id_fkey FOREIGN KEY (execution_id) REFERENCES public.playbook_executions(id) ON DELETE CASCADE;


--
-- Name: prefix_classification_history prefix_classification_history_prefix_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prefix_classification_history
    ADD CONSTRAINT prefix_classification_history_prefix_id_fkey FOREIGN KEY (prefix_id) REFERENCES public.prefixes(id) ON DELETE CASCADE;


--
-- Name: prefix_observations prefix_observations_prefix_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prefix_observations
    ADD CONSTRAINT prefix_observations_prefix_id_fkey FOREIGN KEY (prefix_id) REFERENCES public.prefixes(id) ON DELETE CASCADE;


--
-- Name: prefixes prefixes_address_space_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prefixes
    ADD CONSTRAINT prefixes_address_space_id_fkey FOREIGN KEY (address_space_id) REFERENCES public.ipam_address_spaces(id) ON DELETE RESTRICT;


--
-- Name: prefixes prefixes_site_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prefixes
    ADD CONSTRAINT prefixes_site_id_fkey FOREIGN KEY (site_id) REFERENCES public.sites(id) ON DELETE SET NULL;


--
-- Name: prefixes prefixes_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prefixes
    ADD CONSTRAINT prefixes_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: prefixes prefixes_vlan_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prefixes
    ADD CONSTRAINT prefixes_vlan_id_fkey FOREIGN KEY (vlan_id) REFERENCES public.vlans(id) ON DELETE SET NULL;


--
-- Name: prefixes prefixes_vrf_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.prefixes
    ADD CONSTRAINT prefixes_vrf_id_fkey FOREIGN KEY (vrf_id) REFERENCES public.vrfs(id) ON DELETE SET NULL;


--
-- Name: rack_devices rack_devices_device_type_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rack_devices
    ADD CONSTRAINT rack_devices_device_type_id_fkey FOREIGN KEY (device_type_id) REFERENCES public.device_types(id);


--
-- Name: rack_devices rack_devices_rack_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rack_devices
    ADD CONSTRAINT rack_devices_rack_id_fkey FOREIGN KEY (rack_id) REFERENCES public.racks(id);


--
-- Name: racks racks_site_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.racks
    ADD CONSTRAINT racks_site_id_fkey FOREIGN KEY (site_id) REFERENCES public.sites(id) ON DELETE CASCADE;


--
-- Name: reconciliation_actions reconciliation_actions_finding_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reconciliation_actions
    ADD CONSTRAINT reconciliation_actions_finding_id_fkey FOREIGN KEY (finding_id) REFERENCES public.reconciliation_findings(id) ON DELETE CASCADE;


--
-- Name: reconciliation_findings reconciliation_findings_observation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reconciliation_findings
    ADD CONSTRAINT reconciliation_findings_observation_id_fkey FOREIGN KEY (observation_id) REFERENCES public.discovery_observations(id) ON DELETE SET NULL;


--
-- Name: reconciliation_findings reconciliation_findings_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reconciliation_findings
    ADD CONSTRAINT reconciliation_findings_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.reconciliation_runs(id) ON DELETE CASCADE;


--
-- Name: reconciliation_runs reconciliation_runs_discovery_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reconciliation_runs
    ADD CONSTRAINT reconciliation_runs_discovery_run_id_fkey FOREIGN KEY (discovery_run_id) REFERENCES public.discovery_runs(id) ON DELETE SET NULL;


--
-- Name: route_table route_table_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.route_table
    ADD CONSTRAINT route_table_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: routing_neighbors routing_neighbors_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.routing_neighbors
    ADD CONSTRAINT routing_neighbors_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: scheduled_job_runs scheduled_job_runs_grant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.scheduled_job_runs
    ADD CONSTRAINT scheduled_job_runs_grant_id_fkey FOREIGN KEY (grant_id) REFERENCES public.scheduled_job_authorization_grants(grant_id) ON DELETE RESTRICT;


--
-- Name: service_catalog_versions service_catalog_versions_approval_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_catalog_versions
    ADD CONSTRAINT service_catalog_versions_approval_group_id_fkey FOREIGN KEY (approval_group_id) REFERENCES public.ticket_assignment_groups(id) ON DELETE RESTRICT;


--
-- Name: service_catalog_versions service_catalog_versions_assignment_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_catalog_versions
    ADD CONSTRAINT service_catalog_versions_assignment_group_id_fkey FOREIGN KEY (assignment_group_id) REFERENCES public.ticket_assignment_groups(id) ON DELETE RESTRICT;


--
-- Name: service_catalog_versions service_catalog_versions_catalog_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_catalog_versions
    ADD CONSTRAINT service_catalog_versions_catalog_item_id_fkey FOREIGN KEY (catalog_item_id) REFERENCES public.service_catalog_items(id) ON DELETE RESTRICT;


--
-- Name: service_catalog_versions service_catalog_versions_sla_policy_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_catalog_versions
    ADD CONSTRAINT service_catalog_versions_sla_policy_version_id_fkey FOREIGN KEY (sla_policy_version_id) REFERENCES public.ticket_sla_policy_versions(id) ON DELETE RESTRICT;


--
-- Name: service_request_change_order_links service_request_change_order_links_change_order_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_request_change_order_links
    ADD CONSTRAINT service_request_change_order_links_change_order_id_fkey FOREIGN KEY (change_order_id) REFERENCES public.change_orders(id) ON DELETE RESTRICT;


--
-- Name: service_request_change_order_links service_request_change_order_links_service_request_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_request_change_order_links
    ADD CONSTRAINT service_request_change_order_links_service_request_id_fkey FOREIGN KEY (service_request_id) REFERENCES public.service_requests(id) ON DELETE RESTRICT;


--
-- Name: service_request_events service_request_events_request_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_request_events
    ADD CONSTRAINT service_request_events_request_id_fkey FOREIGN KEY (request_id) REFERENCES public.service_requests(id) ON DELETE RESTRICT;


--
-- Name: service_requests service_requests_approval_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_requests
    ADD CONSTRAINT service_requests_approval_group_id_fkey FOREIGN KEY (approval_group_id) REFERENCES public.ticket_assignment_groups(id) ON DELETE RESTRICT;


--
-- Name: service_requests service_requests_assignee_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_requests
    ADD CONSTRAINT service_requests_assignee_id_fkey FOREIGN KEY (assignee_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: service_requests service_requests_assignment_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_requests
    ADD CONSTRAINT service_requests_assignment_group_id_fkey FOREIGN KEY (assignment_group_id) REFERENCES public.ticket_assignment_groups(id) ON DELETE RESTRICT;


--
-- Name: service_requests service_requests_catalog_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_requests
    ADD CONSTRAINT service_requests_catalog_item_id_fkey FOREIGN KEY (catalog_item_id) REFERENCES public.service_catalog_items(id) ON DELETE RESTRICT;


--
-- Name: service_requests service_requests_catalog_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_requests
    ADD CONSTRAINT service_requests_catalog_version_id_fkey FOREIGN KEY (catalog_version_id) REFERENCES public.service_catalog_versions(id) ON DELETE RESTRICT;


--
-- Name: service_requests service_requests_requester_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.service_requests
    ADD CONSTRAINT service_requests_requester_id_fkey FOREIGN KEY (requester_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: sites sites_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sites
    ADD CONSTRAINT sites_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: snmp_device_discoveries snmp_device_discoveries_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_device_discoveries
    ADD CONSTRAINT snmp_device_discoveries_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: snmp_hardware_capabilities snmp_hardware_capabilities_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_hardware_capabilities
    ADD CONSTRAINT snmp_hardware_capabilities_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: snmp_hardware_discovery_runs snmp_hardware_discovery_runs_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_hardware_discovery_runs
    ADD CONSTRAINT snmp_hardware_discovery_runs_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: snmp_hardware_sensors snmp_hardware_sensors_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_hardware_sensors
    ADD CONSTRAINT snmp_hardware_sensors_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: snmp_interface_counter_samples snmp_interface_counter_samples_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_interface_counter_samples
    ADD CONSTRAINT snmp_interface_counter_samples_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: snmp_metric_counter_samples snmp_metric_counter_samples_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_metric_counter_samples
    ADD CONSTRAINT snmp_metric_counter_samples_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: snmp_mib_nodes snmp_mib_nodes_mib_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_mib_nodes
    ADD CONSTRAINT snmp_mib_nodes_mib_id_fkey FOREIGN KEY (mib_id) REFERENCES public.snmp_mibs(id) ON DELETE CASCADE;


--
-- Name: snmp_module_variants snmp_module_variants_module_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.snmp_module_variants
    ADD CONSTRAINT snmp_module_variants_module_id_fkey FOREIGN KEY (module_id) REFERENCES public.snmp_modules(id) ON DELETE CASCADE;


--
-- Name: storage_usage_bindings storage_usage_bindings_provider_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.storage_usage_bindings
    ADD CONSTRAINT storage_usage_bindings_provider_id_fkey FOREIGN KEY (provider_id) REFERENCES public.storage_provider_configs(id) ON DELETE RESTRICT;


--
-- Name: tag_assignments tag_assignments_tag_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tag_assignments
    ADD CONSTRAINT tag_assignments_tag_id_fkey FOREIGN KEY (tag_id) REFERENCES public.tag_definitions(id);


--
-- Name: tag_definitions tag_definitions_category_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tag_definitions
    ADD CONSTRAINT tag_definitions_category_fkey FOREIGN KEY (category) REFERENCES public.tag_categories(code);


--
-- Name: telemetry_config_jobs telemetry_config_jobs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_config_jobs
    ADD CONSTRAINT telemetry_config_jobs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE RESTRICT;


--
-- Name: telemetry_device_configs telemetry_device_configs_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_device_configs
    ADD CONSTRAINT telemetry_device_configs_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES public.physical_assets(id) ON DELETE RESTRICT;


--
-- Name: telemetry_device_configs telemetry_device_configs_credential_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_device_configs
    ADD CONSTRAINT telemetry_device_configs_credential_id_fkey FOREIGN KEY (credential_id) REFERENCES public.credentials(id) ON DELETE RESTRICT;


--
-- Name: telemetry_device_configs telemetry_device_configs_profile_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_device_configs
    ADD CONSTRAINT telemetry_device_configs_profile_id_fkey FOREIGN KEY (profile_id) REFERENCES public.telemetry_protocol_profiles(id) ON DELETE RESTRICT;


--
-- Name: telemetry_device_configs telemetry_device_configs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_device_configs
    ADD CONSTRAINT telemetry_device_configs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE RESTRICT;


--
-- Name: telemetry_subscription_runtime telemetry_subscription_runtime_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscription_runtime
    ADD CONSTRAINT telemetry_subscription_runtime_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE RESTRICT;


--
-- Name: telemetry_subscription_templates telemetry_subscription_templates_profile_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscription_templates
    ADD CONSTRAINT telemetry_subscription_templates_profile_id_fkey FOREIGN KEY (profile_id) REFERENCES public.telemetry_protocol_profiles(id) ON DELETE RESTRICT;


--
-- Name: telemetry_subscription_templates telemetry_subscription_templates_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscription_templates
    ADD CONSTRAINT telemetry_subscription_templates_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE RESTRICT;


--
-- Name: telemetry_subscriptions telemetry_subscriptions_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_subscriptions
    ADD CONSTRAINT telemetry_subscriptions_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE RESTRICT;


--
-- Name: telemetry_tls_profiles telemetry_tls_profiles_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.telemetry_tls_profiles
    ADD CONSTRAINT telemetry_tls_profiles_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE RESTRICT;


--
-- Name: ticket_assignment_group_members ticket_assignment_group_members_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_assignment_group_members
    ADD CONSTRAINT ticket_assignment_group_members_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.ticket_assignment_groups(id) ON DELETE CASCADE;


--
-- Name: ticket_assignment_group_members ticket_assignment_group_members_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_assignment_group_members
    ADD CONSTRAINT ticket_assignment_group_members_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: ticket_notification_attempts ticket_notification_attempts_outbox_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_notification_attempts
    ADD CONSTRAINT ticket_notification_attempts_outbox_id_fkey FOREIGN KEY (outbox_id) REFERENCES public.ticket_notification_outbox(id) ON DELETE RESTRICT;


--
-- Name: ticket_notification_outbox ticket_notification_outbox_incident_ticket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_notification_outbox
    ADD CONSTRAINT ticket_notification_outbox_incident_ticket_id_fkey FOREIGN KEY (incident_ticket_id) REFERENCES public.incident_tickets(id) ON DELETE RESTRICT;


--
-- Name: ticket_notification_outbox ticket_notification_outbox_recipient_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_notification_outbox
    ADD CONSTRAINT ticket_notification_outbox_recipient_user_id_fkey FOREIGN KEY (recipient_user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: ticket_notification_outbox ticket_notification_outbox_service_request_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_notification_outbox
    ADD CONSTRAINT ticket_notification_outbox_service_request_id_fkey FOREIGN KEY (service_request_id) REFERENCES public.service_requests(id) ON DELETE RESTRICT;


--
-- Name: ticket_sla_clocks ticket_sla_clocks_incident_ticket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_clocks
    ADD CONSTRAINT ticket_sla_clocks_incident_ticket_id_fkey FOREIGN KEY (incident_ticket_id) REFERENCES public.incident_tickets(id) ON DELETE RESTRICT;


--
-- Name: ticket_sla_clocks ticket_sla_clocks_policy_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_clocks
    ADD CONSTRAINT ticket_sla_clocks_policy_version_id_fkey FOREIGN KEY (policy_version_id) REFERENCES public.ticket_sla_policy_versions(id) ON DELETE RESTRICT;


--
-- Name: ticket_sla_clocks ticket_sla_clocks_service_request_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_clocks
    ADD CONSTRAINT ticket_sla_clocks_service_request_id_fkey FOREIGN KEY (service_request_id) REFERENCES public.service_requests(id) ON DELETE RESTRICT;


--
-- Name: ticket_sla_events ticket_sla_events_clock_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_events
    ADD CONSTRAINT ticket_sla_events_clock_id_fkey FOREIGN KEY (clock_id) REFERENCES public.ticket_sla_clocks(id) ON DELETE RESTRICT;


--
-- Name: ticket_sla_policy_assignments ticket_sla_policy_assignments_policy_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_policy_assignments
    ADD CONSTRAINT ticket_sla_policy_assignments_policy_version_id_fkey FOREIGN KEY (policy_version_id) REFERENCES public.ticket_sla_policy_versions(id) ON DELETE RESTRICT;


--
-- Name: ticket_sla_policy_versions ticket_sla_policy_versions_calendar_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_policy_versions
    ADD CONSTRAINT ticket_sla_policy_versions_calendar_version_id_fkey FOREIGN KEY (calendar_version_id) REFERENCES public.ticket_work_calendar_versions(id) ON DELETE RESTRICT;


--
-- Name: ticket_sla_policy_versions ticket_sla_policy_versions_policy_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_sla_policy_versions
    ADD CONSTRAINT ticket_sla_policy_versions_policy_id_fkey FOREIGN KEY (policy_id) REFERENCES public.ticket_sla_policies(id) ON DELETE RESTRICT;


--
-- Name: ticket_work_calendar_versions ticket_work_calendar_versions_calendar_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_work_calendar_versions
    ADD CONSTRAINT ticket_work_calendar_versions_calendar_id_fkey FOREIGN KEY (calendar_id) REFERENCES public.ticket_work_calendars(id) ON DELETE RESTRICT;


--
-- Name: topology_device_icon_defaults topology_device_icon_defaults_icon_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_device_icon_defaults
    ADD CONSTRAINT topology_device_icon_defaults_icon_id_fkey FOREIGN KEY (icon_id) REFERENCES public.topology_device_icons(id) ON DELETE RESTRICT;


--
-- Name: topology_device_icon_overrides topology_device_icon_overrides_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_device_icon_overrides
    ADD CONSTRAINT topology_device_icon_overrides_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: topology_device_icon_overrides topology_device_icon_overrides_icon_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_device_icon_overrides
    ADD CONSTRAINT topology_device_icon_overrides_icon_id_fkey FOREIGN KEY (icon_id) REFERENCES public.topology_device_icons(id) ON DELETE RESTRICT;


--
-- Name: topology_device_icons topology_device_icons_storage_config_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_device_icons
    ADD CONSTRAINT topology_device_icons_storage_config_id_fkey FOREIGN KEY (storage_config_id) REFERENCES public.storage_provider_configs(id) ON DELETE RESTRICT;


--
-- Name: topology_device_lldp_snapshots topology_device_lldp_snapshots_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_device_lldp_snapshots
    ADD CONSTRAINT topology_device_lldp_snapshots_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id) ON DELETE CASCADE;


--
-- Name: topology_discovery_run_devices topology_discovery_run_devices_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_discovery_run_devices
    ADD CONSTRAINT topology_discovery_run_devices_device_id_fkey FOREIGN KEY (device_id) REFERENCES public.devices(id);


--
-- Name: topology_discovery_run_devices topology_discovery_run_devices_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_discovery_run_devices
    ADD CONSTRAINT topology_discovery_run_devices_run_id_fkey FOREIGN KEY (run_id) REFERENCES public.topology_discovery_runs(id);


--
-- Name: topology_edge_evidence topology_edge_evidence_edge_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_edge_evidence
    ADD CONSTRAINT topology_edge_evidence_edge_id_fkey FOREIGN KEY (edge_id) REFERENCES public.topology_edges(id) ON DELETE CASCADE;


--
-- Name: topology_edge_history topology_edge_history_edge_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_edge_history
    ADD CONSTRAINT topology_edge_history_edge_id_fkey FOREIGN KEY (edge_id) REFERENCES public.topology_edges(id) ON DELETE CASCADE;


--
-- Name: topology_group_members topology_group_members_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_group_members
    ADD CONSTRAINT topology_group_members_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.topology_groups(id) ON DELETE CASCADE;


--
-- Name: topology_layouts topology_layouts_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_layouts
    ADD CONSTRAINT topology_layouts_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: topology_links topology_links_source_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_links
    ADD CONSTRAINT topology_links_source_device_id_fkey FOREIGN KEY (source_device_id) REFERENCES public.devices(id);


--
-- Name: topology_links topology_links_source_interface_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_links
    ADD CONSTRAINT topology_links_source_interface_id_fkey FOREIGN KEY (source_interface_id) REFERENCES public.interfaces(id);


--
-- Name: topology_links topology_links_target_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_links
    ADD CONSTRAINT topology_links_target_device_id_fkey FOREIGN KEY (target_device_id) REFERENCES public.devices(id);


--
-- Name: topology_links topology_links_target_interface_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_links
    ADD CONSTRAINT topology_links_target_interface_id_fkey FOREIGN KEY (target_interface_id) REFERENCES public.interfaces(id);


--
-- Name: topology_observations topology_observations_discovery_run_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_observations
    ADD CONSTRAINT topology_observations_discovery_run_id_fkey FOREIGN KEY (discovery_run_id) REFERENCES public.topology_discovery_runs(id);


--
-- Name: topology_observations topology_observations_source_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_observations
    ADD CONSTRAINT topology_observations_source_device_id_fkey FOREIGN KEY (source_device_id) REFERENCES public.devices(id);


--
-- Name: topology_observations topology_observations_target_device_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.topology_observations
    ADD CONSTRAINT topology_observations_target_device_id_fkey FOREIGN KEY (target_device_id) REFERENCES public.devices(id);


--
-- Name: user_resource_scopes user_resource_scopes_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_resource_scopes
    ADD CONSTRAINT user_resource_scopes_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: vlans vlans_site_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vlans
    ADD CONSTRAINT vlans_site_id_fkey FOREIGN KEY (site_id) REFERENCES public.sites(id) ON DELETE CASCADE;


--
-- Name: vlans vlans_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vlans
    ADD CONSTRAINT vlans_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: vlans vlans_vlan_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vlans
    ADD CONSTRAINT vlans_vlan_group_id_fkey FOREIGN KEY (vlan_group_id) REFERENCES public.ipam_vlan_groups(id) ON DELETE SET NULL;


--
-- Name: vrfs vrfs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.vrfs
    ADD CONSTRAINT vrfs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--
SET search_path = public, pg_catalog;
