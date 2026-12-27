-- Glasses Platform v0.2. Run once with the dedicated migration role.
-- An error rolls the entire migration back. No DROP or automatic app startup DDL.
BEGIN;
CREATE SCHEMA IF NOT EXISTS glasses;

CREATE TABLE glasses.apps (
    app_id varchar(64) PRIMARY KEY CHECK (app_id ~ '^[a-z][a-z0-9-]{0,63}$'),
    app_name varchar(100) NOT NULL CHECK (btrim(app_name) <> ''),
    icon_object_key text UNIQUE CHECK (icon_object_key IS NULL OR
        (char_length(icon_object_key) <= 1024 AND
         icon_object_key ~ ('^glasses/apps/' || app_id || '/icons/[0-9a-f]{32}[.](png|jpg|webp)$'))),
    entry_url varchar(2048) NOT NULL CHECK (entry_url LIKE 'https://%'),
    min_bridge_version varchar(29) NOT NULL CHECK (min_bridge_version ~ '^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$'),
    required_capabilities text[] NOT NULL DEFAULT '{}'::text[]
        CHECK (cardinality(required_capabilities) <= 32 AND array_position(required_capabilities, NULL) IS NULL),
    status varchar(16) NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','PUBLISHED')),
    revision bigint NOT NULL DEFAULT 1 CHECK (revision BETWEEN 1 AND 9007199254740991),
    created_by text NOT NULL CHECK (btrim(created_by) <> ''),
    updated_by text NOT NULL CHECK (btrim(updated_by) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (status <> 'PUBLISHED' OR icon_object_key IS NOT NULL)
);

CREATE TABLE glasses.app_access_rules (
    app_id varchar(64) NOT NULL REFERENCES glasses.apps(app_id) ON DELETE RESTRICT,
    principal_type varchar(16) NOT NULL CHECK (principal_type IN ('USER','DEPARTMENT','ALL')),
    principal_id text NOT NULL CHECK (btrim(principal_id) <> ''),
    created_by text NOT NULL CHECK (btrim(created_by) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (app_id, principal_type, principal_id),
    CHECK ((principal_type = 'ALL' AND principal_id = '*') OR
           (principal_type <> 'ALL' AND principal_id <> '*'))
);
CREATE INDEX app_access_rules_principal_idx ON glasses.app_access_rules (principal_type, principal_id, app_id);

CREATE TABLE glasses.user_apps (
    user_id text NOT NULL CHECK (btrim(user_id) <> ''),
    app_id varchar(64) NOT NULL REFERENCES glasses.apps(app_id) ON DELETE RESTRICT,
    added_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, app_id)
);

CREATE TABLE glasses.devices (
    device_id uuid PRIMARY KEY,
    serial_number text NOT NULL UNIQUE CHECK (btrim(serial_number) <> ''),
    firmware_version text,
    capabilities text[] NOT NULL DEFAULT '{}'::text[] CHECK (array_position(capabilities, NULL) IS NULL),
    enabled boolean NOT NULL DEFAULT false,
    battery_pct smallint CHECK (battery_pct BETWEEN 0 AND 100),
    reported_connection_status varchar(16) NOT NULL DEFAULT 'UNKNOWN'
        CHECK (reported_connection_status IN ('CONNECTED','DISCONNECTED','UNKNOWN')),
    last_observed_at timestamptz,
    last_seen_at timestamptz,
    created_by text NOT NULL CHECK (btrim(created_by) <> ''),
    updated_by text NOT NULL CHECK (btrim(updated_by) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((last_observed_at IS NULL AND last_seen_at IS NULL AND reported_connection_status = 'UNKNOWN') OR
           (last_observed_at IS NOT NULL AND last_seen_at IS NOT NULL))
);

CREATE TABLE glasses.device_bindings (
    device_id uuid PRIMARY KEY REFERENCES glasses.devices(device_id) ON DELETE RESTRICT,
    user_id text NOT NULL CHECK (btrim(user_id) <> ''),
    bound_at timestamptz NOT NULL DEFAULT now(),
    bound_by text NOT NULL CHECK (btrim(bound_by) <> '')
);
CREATE INDEX device_bindings_user_idx ON glasses.device_bindings (user_id);

CREATE TABLE glasses.app_version_policies (
    platform varchar(16) PRIMARY KEY CHECK (platform = 'IOS'),
    min_app_version varchar(29) NOT NULL CHECK (min_app_version ~ '^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$'),
    latest_app_version varchar(29) NOT NULL CHECK (latest_app_version ~ '^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$'),
    revision bigint NOT NULL DEFAULT 1 CHECK (revision BETWEEN 1 AND 9007199254740991),
    updated_by text NOT NULL CHECK (btrim(updated_by) <> ''),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (CASE WHEN min_app_version ~ '^(0|[1-9][0-9]{0,8})[.](0|[1-9][0-9]{0,8})[.](0|[1-9][0-9]{0,8})$'
                 AND latest_app_version ~ '^(0|[1-9][0-9]{0,8})[.](0|[1-9][0-9]{0,8})[.](0|[1-9][0-9]{0,8})$'
                THEN string_to_array(min_app_version,'.')::integer[] <= string_to_array(latest_app_version,'.')::integer[]
                ELSE false END)
);

CREATE TABLE glasses.operation_logs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id text,
    action varchar(32) NOT NULL CHECK (btrim(action) <> ''),
    target_type varchar(32) NOT NULL CHECK (btrim(target_type) <> ''),
    target_id text NOT NULL CHECK (btrim(target_id) <> ''),
    result varchar(16) NOT NULL CHECK (result IN ('SUCCESS','FAILURE','DENIED')),
    request_id text NOT NULL CHECK (btrim(request_id) <> ''),
    details jsonb CHECK (details IS NULL OR (jsonb_typeof(details) = 'object' AND octet_length(details::text) <= 8192)),
    occurred_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX operation_logs_target_time_idx ON glasses.operation_logs (target_type, target_id, occurred_at DESC);

CREATE TABLE glasses.common_configs (
    config_group varchar(64) NOT NULL CHECK (btrim(config_group) <> ''),
    config_key varchar(64) NOT NULL CHECK (btrim(config_key) <> ''),
    display_name varchar(100) NOT NULL CHECK (btrim(display_name) <> ''),
    config_value jsonb NOT NULL,
    sort_order integer NOT NULL DEFAULT 0 CHECK (sort_order >= 0),
    enabled boolean NOT NULL DEFAULT true,
    revision bigint NOT NULL DEFAULT 1 CHECK (revision BETWEEN 1 AND 9007199254740991),
    updated_by text NOT NULL CHECK (btrim(updated_by) <> ''),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (config_group, config_key)
);
COMMIT;
