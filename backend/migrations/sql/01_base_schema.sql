-- 50% or more AI-generated

-- required for GiST equality used in exclusion constraints
CREATE EXTENSION IF NOT EXISTS "btree_gist";

CREATE OR REPLACE FUNCTION trigger_set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION is_nonblank_text(val TEXT)
RETURNS BOOLEAN
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE AS $$
    SELECT length(btrim(
        val,
        E' \t\n\r\f\v\x1c\x1d\x1e\x1f'
        || U&'\0085\00A0\1680\2000\2001\2002\2003\2004\2005\2006\2007\2008\2009\200A\2028\2029\202F\205F\3000'
    )) > 0;
$$;

-- ============================================================================
-- global platform feature flags
-- ============================================================================
CREATE TABLE feature_flags (
    name VARCHAR(127) PRIMARY KEY
        CONSTRAINT chk_feature_flags_name_format CHECK (name ~ '^[a-z0-9][a-z0-9_-]{0,126}$'),
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    rollout_percent INTEGER NOT NULL DEFAULT 0
        CONSTRAINT chk_feature_flags_rollout_percent CHECK (rollout_percent BETWEEN 0 AND 100),
    salt VARCHAR(64) NOT NULL DEFAULT '',
    description TEXT,
    updated_by TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_feature_flags_updated_at
BEFORE UPDATE ON feature_flags
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE feature_flag_overrides (
    id UUID PRIMARY KEY,
    flag_name VARCHAR(127) NOT NULL
        REFERENCES feature_flags (name) ON DELETE CASCADE,
    target_type TEXT NOT NULL
        CONSTRAINT chk_ff_override_target_type CHECK (target_type IN ('organization', 'identity')),
    target_id UUID NOT NULL,
    enabled BOOLEAN NOT NULL,
    reason TEXT,
    updated_by TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_feature_flag_overrides_target UNIQUE (flag_name, target_type, target_id)
);

CREATE INDEX idx_feature_flag_overrides_lookup
    ON feature_flag_overrides (target_type, target_id);

CREATE TRIGGER trg_feature_flag_overrides_updated_at
BEFORE UPDATE ON feature_flag_overrides
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- ============================================================================
-- global identities , temporary local auth & organizations (tenants)
-- ============================================================================
CREATE TABLE identities (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    issuer TEXT NOT NULL,           -- 'local' for temporary local auth, or OIDC issuer URL
    subject TEXT NOT NULL,          -- external OIDC sub, or identity id string for local
    email TEXT, -- informational attribute only; never used as an authorization id
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'suspended', 'deleted')),
    is_platform_operator BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_identities_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (issuer, subject)
);

CREATE UNIQUE INDEX uq_identities_local_email
ON identities (lower(email))
WHERE issuer = 'local' AND deleted_at IS NULL AND email IS NOT NULL;

CREATE TRIGGER trg_identities_updated_at
BEFORE UPDATE ON identities
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- temporary local password auth; drop these two tables after OIDC migration
-- excluded from audit_trigger() so secrets/hashes never enter audit JSONB.
CREATE TABLE local_credentials (
    identity_id UUID PRIMARY KEY
        REFERENCES identities(id) ON DELETE CASCADE,
    password_hash TEXT NOT NULL
        CONSTRAINT chk_local_credentials_hash_not_empty CHECK (length(btrim(password_hash)) > 0),
    password_updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_local_credentials_updated_at
BEFORE UPDATE ON local_credentials
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE password_reset_tokens (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    identity_id UUID NOT NULL
        REFERENCES identities(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE
        CONSTRAINT chk_password_reset_token_not_empty CHECK (length(btrim(token_hash)) > 0),
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_password_reset_tokens_identity_active
ON password_reset_tokens (identity_id)
WHERE used_at IS NULL;

CREATE TABLE organizations (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    name TEXT NOT NULL,
    owner_identity_id UUID NOT NULL
        REFERENCES identities(id),
    status TEXT NOT NULL DEFAULT 'provisioning'
        CHECK (status IN ('provisioning', 'active', 'suspended', 'deleted')),
    settings JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_organizations_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL))
);

CREATE INDEX idx_organizations_owner ON organizations (owner_identity_id);

CREATE TRIGGER trg_organizations_updated_at
BEFORE UPDATE ON organizations
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- ============================================================================
-- tenant memberships & business personas & calendar connections
-- ============================================================================
-- one identity can join many organizations, but only once per organization.

CREATE TABLE memberships (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL
        REFERENCES organizations(id),
    identity_id UUID NOT NULL
        REFERENCES identities(id),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'suspended', 'revoked')),
    joined_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at TIMESTAMPTZ,
    CONSTRAINT chk_memberships_revoked
        CHECK ((status = 'revoked') = (revoked_at IS NOT NULL)),
    UNIQUE (organization_id, id),
    UNIQUE (organization_id, identity_id)
);

CREATE INDEX idx_memberships_org_identity
ON memberships (organization_id, identity_id, status);

-- supports fast login/session resolution across tenants for a given authenticated identity
CREATE INDEX idx_memberships_identity_active
ON memberships (identity_id)
WHERE status = 'active';

CREATE TRIGGER trg_memberships_updated_at
BEFORE UPDATE ON memberships
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- profiles describe business personas, not authorization; permissions live separately
CREATE TABLE advisor_profiles (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    membership_id UUID NOT NULL,
    display_name TEXT NOT NULL,
    license_number TEXT,
    jurisdictions TEXT[] NOT NULL DEFAULT '{}',
    supervisory_membership_id UUID,
    timezone TEXT NOT NULL DEFAULT 'America/Toronto',
    booking_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, membership_id),
    FOREIGN KEY (organization_id, membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, supervisory_membership_id)
        REFERENCES memberships(organization_id, id)
);

CREATE TRIGGER trg_advisor_profiles_updated_at
BEFORE UPDATE ON advisor_profiles
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- composite foreign key prevents profiles from referencing another tenant's membership
CREATE TABLE staff_profiles (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    membership_id UUID NOT NULL,
    display_name TEXT NOT NULL,
    department TEXT,
    job_title TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, membership_id),
    FOREIGN KEY (organization_id, membership_id)
        REFERENCES memberships(organization_id, id)
);

CREATE TRIGGER trg_staff_profiles_updated_at
BEFORE UPDATE ON staff_profiles
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- Encrypted OAuth tokens for advisor calendar/conferencing sync (e.g. Google Meet/Calendar).
-- Excluded from audit_trigger() to keep encrypted credentials out of audit JSONB.
CREATE TABLE external_calendar_connections (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    advisor_membership_id UUID NOT NULL,
    provider TEXT NOT NULL DEFAULT 'google'
        CHECK (provider IN ('google', 'microsoft')),
    credentials_ciphertext TEXT NOT NULL,
    external_calendar_id TEXT,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'needs_reconnect', 'revoked')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, advisor_membership_id, provider),
    FOREIGN KEY (organization_id, advisor_membership_id)
        REFERENCES advisor_profiles(organization_id, membership_id) ON DELETE CASCADE
);

CREATE TRIGGER trg_external_calendar_connections_updated_at
BEFORE UPDATE ON external_calendar_connections
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- ============================================================================
-- subscriptions, primary resource containers
-- subscriptions partition tenant resources and provide a narrower permission boundary
-- ============================================================================
CREATE TABLE subscriptions (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL
        REFERENCES organizations(id),
    name TEXT NOT NULL,
    purpose TEXT NOT NULL DEFAULT 'client_portfolio'
        CHECK (purpose IN ('default', 'client_portfolio', 'workspace')),
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    status TEXT NOT NULL DEFAULT 'provisioning'
        CHECK (status IN ('provisioning', 'active', 'suspended', 'deleted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_subscriptions_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, id)
);

CREATE TRIGGER trg_subscriptions_updated_at
BEFORE UPDATE ON subscriptions
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- guarantee at most one default subscription per organization
CREATE UNIQUE INDEX uq_one_default_subscription
ON subscriptions (organization_id)
WHERE is_default = TRUE AND status != 'deleted';

CREATE INDEX idx_subscriptions_org_status
ON subscriptions (organization_id, status);

-- deferred constraint trigger to guarantee every active organization has a default subscription
CREATE OR REPLACE FUNCTION enforce_default_subscription_exists()
RETURNS TRIGGER AS $$
DECLARE
    v_org_id UUID;
BEGIN
    IF TG_TABLE_NAME = 'organizations' THEN
        v_org_id := NEW.id;
    ELSIF TG_OP = 'DELETE' THEN
        v_org_id := OLD.organization_id;
    ELSE
        v_org_id := NEW.organization_id;
    END IF;

    IF TG_TABLE_NAME = 'subscriptions' AND TG_OP = 'UPDATE' THEN
        IF OLD.organization_id IS DISTINCT FROM NEW.organization_id THEN
            IF EXISTS (
                SELECT 1 FROM organizations o
                WHERE o.id = OLD.organization_id AND o.status = 'active'
            )
            AND NOT EXISTS (
                SELECT 1 FROM subscriptions s
                WHERE s.organization_id = OLD.organization_id
                  AND s.is_default = TRUE
                  AND s.status IN ('provisioning', 'active')
                  AND s.id IS DISTINCT FROM NEW.id
            ) THEN
                RAISE EXCEPTION
                    'Active organization % must have a usable default subscription', OLD.organization_id
                    USING ERRCODE = '23514';
            END IF;
        END IF;
    END IF;

    -- Affected organization must retain a usable default
    IF EXISTS (
        SELECT 1 FROM organizations o
        WHERE o.id = v_org_id AND o.status = 'active'
    )
    AND NOT EXISTS (
        SELECT 1 FROM subscriptions s
        WHERE s.organization_id = v_org_id
          AND s.is_default = TRUE
          AND s.status IN ('provisioning', 'active')
    ) THEN
        RAISE EXCEPTION
            'Active organization % must have a usable default subscription', v_org_id
            USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER trg_organization_default_subscription
AFTER INSERT OR UPDATE ON organizations
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION enforce_default_subscription_exists();

CREATE CONSTRAINT TRIGGER trg_subscription_default_invariant
AFTER INSERT OR UPDATE OR DELETE ON subscriptions
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION enforce_default_subscription_exists();

-- ============================================================================
-- subscription-owned resources:: agents, clients, goals, notes, folders, docs
-- ============================================================================
CREATE TABLE agents (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    home_subscription_id UUID NOT NULL,
    name TEXT NOT NULL,
    agent_type TEXT NOT NULL DEFAULT 'assistant',
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'inactive', 'deleted')),
    configuration_version INTEGER NOT NULL DEFAULT 1,
    max_delegation_ttl_seconds INTEGER NOT NULL DEFAULT 86400,
    created_by_membership_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_agents_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, id),
    FOREIGN KEY (organization_id, created_by_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, home_subscription_id)
        REFERENCES subscriptions(organization_id, id)
);

CREATE INDEX idx_agents_home_subscription
ON agents (organization_id, home_subscription_id, status);

CREATE TRIGGER trg_agents_updated_at
BEFORE UPDATE ON agents
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE clients (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    display_name TEXT NOT NULL,
    email TEXT,
    phone TEXT,
    address TEXT,
    date_of_birth DATE
        CONSTRAINT chk_clients_dob_range
        CHECK (date_of_birth IS NULL OR (date_of_birth >= DATE '1900-01-01' AND date_of_birth <= CURRENT_DATE + 1)),
    occupation TEXT,
    onboarding_stage TEXT
        CHECK (onboarding_stage IS NULL OR onboarding_stage IN (
            'corporate_introduction',
            'investment_education',
            'tax_education',
            'insurance_education',
            'financial_needs_analysis',
            'financial_plan'
        )),
    primary_advisor_membership_id UUID,
    last_contacted_at TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('provisioning', 'active', 'inactive', 'archived', 'deleted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_clients_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id)
        REFERENCES subscriptions(organization_id, id),
    FOREIGN KEY (organization_id, primary_advisor_membership_id)
        REFERENCES advisor_profiles(organization_id, membership_id)
);

-- deduplicate active client emails within the same subscription
CREATE UNIQUE INDEX uq_clients_subscription_email
    ON clients (organization_id, subscription_id, lower(email))
    WHERE deleted_at IS NULL AND email IS NOT NULL;

-- optimized for listing active clients per subscription or advisor
CREATE INDEX idx_clients_subscription_active
    ON clients (organization_id, subscription_id, created_at DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX idx_clients_advisor_active
    ON clients (organization_id, primary_advisor_membership_id)
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_clients_updated_at
    BEFORE UPDATE ON clients
    FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE client_financial_summaries (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    client_id UUID NOT NULL,
    annual_income NUMERIC(14, 2)
        CHECK (annual_income IS NULL OR annual_income >= 0),
    risk_tolerance TEXT
        CHECK (risk_tolerance IS NULL OR risk_tolerance IN (
            'conservative', 'moderate', 'aggressive'
        )),
    target_retirement_age SMALLINT
        CHECK (target_retirement_age IS NULL OR target_retirement_age BETWEEN 0 AND 130),
    status TEXT NOT NULL DEFAULT 'active' 
        CHECK (status IN ('active', 'deleted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_client_financial_summaries_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id)
        REFERENCES clients(organization_id, subscription_id, id)
);

CREATE UNIQUE INDEX uq_client_financial_summaries_client_active
    ON client_financial_summaries (organization_id, subscription_id, client_id)
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_client_financial_summaries_updated_at
BEFORE UPDATE ON client_financial_summaries
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE client_financial_snapshots (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    client_id UUID NOT NULL,
    version_number INTEGER NOT NULL
        CONSTRAINT chk_client_financial_snapshots_version CHECK (version_number >= 1),
    as_of_date DATE NOT NULL DEFAULT CURRENT_DATE,
    label TEXT,
    -- Optional: snapshot summary metrics alongside cashflow/balance sheet
    annual_income NUMERIC(14, 2)
        CHECK (annual_income IS NULL OR annual_income >= 0),
    risk_tolerance TEXT
        CHECK (risk_tolerance IS NULL OR risk_tolerance IN ('conservative', 'moderate', 'aggressive')),
    target_retirement_age SMALLINT
        CHECK (target_retirement_age IS NULL OR target_retirement_age BETWEEN 0 AND 130),
    created_by_membership_id UUID,
    created_by_agent_id UUID,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'finalized', 'deleted')),
    finalized_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_client_financial_snapshots_single_creator
        CHECK (num_nonnulls(created_by_membership_id, created_by_agent_id) = 1),
    CONSTRAINT chk_client_financial_snapshots_finalized CHECK (
        (status = 'finalized' AND finalized_at IS NOT NULL)
        OR (status = 'draft' AND finalized_at IS NULL)
        OR (status = 'deleted')
    ),
    CONSTRAINT chk_client_financial_snapshots_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, subscription_id, id),
    UNIQUE (organization_id, subscription_id, client_id, id),
    UNIQUE (organization_id, subscription_id, client_id, version_number),
    FOREIGN KEY (organization_id, subscription_id, client_id)
        REFERENCES clients(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, created_by_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, created_by_agent_id)
        REFERENCES agents(organization_id, id)
);

-- At most one active editable draft per client at a time
CREATE UNIQUE INDEX uq_client_financial_snapshots_one_draft
    ON client_financial_snapshots (organization_id, subscription_id, client_id)
    WHERE status = 'draft';

CREATE INDEX idx_client_financial_snapshots_history
    ON client_financial_snapshots (organization_id, subscription_id, client_id, as_of_date DESC, version_number DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX idx_client_financial_snapshots_client_active
    ON client_financial_snapshots (organization_id, subscription_id, client_id, created_at DESC)
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_client_financial_snapshots_updated_at
BEFORE UPDATE ON client_financial_snapshots
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- The trim sets cover Unicode whitespace independently of the database locale.
CREATE TABLE client_expenses (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    client_id UUID NOT NULL,
    snapshot_id UUID NOT NULL,
    description TEXT NOT NULL
        CONSTRAINT chk_client_expenses_description_not_empty
        CHECK (is_nonblank_text(description) AND char_length(description) <= 120),
    amount NUMERIC(14, 2) NOT NULL
        CHECK (amount > 0),
    frequency TEXT NOT NULL
        CHECK (frequency IN ('weekly', 'monthly', 'annually')),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'deleted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_client_expenses_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id, snapshot_id)
        REFERENCES client_financial_snapshots(organization_id, subscription_id, client_id, id)
);

CREATE INDEX idx_client_expenses_client_snapshot
    ON client_expenses (organization_id, subscription_id, client_id, snapshot_id);

CREATE INDEX idx_client_expenses_snapshot_active
    ON client_expenses (organization_id, subscription_id, snapshot_id)
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_client_expenses_updated_at
    BEFORE UPDATE ON client_expenses
    FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE client_incomes (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    client_id UUID NOT NULL,
    snapshot_id UUID NOT NULL,
    description TEXT NOT NULL
        CONSTRAINT chk_client_incomes_description_not_empty
        CHECK (is_nonblank_text(description) AND char_length(description) <= 120),
    amount NUMERIC(14, 2) NOT NULL
        CHECK (amount > 0),
    frequency TEXT NOT NULL
        CHECK (frequency IN ('weekly', 'monthly', 'annually')),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'deleted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_client_incomes_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id, snapshot_id)
        REFERENCES client_financial_snapshots(organization_id, subscription_id, client_id, id)
);

CREATE INDEX idx_client_incomes_client_snapshot
    ON client_incomes (organization_id, subscription_id, client_id, snapshot_id);

CREATE INDEX idx_client_incomes_snapshot_active
    ON client_incomes (organization_id, subscription_id, snapshot_id)
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_client_incomes_updated_at
    BEFORE UPDATE ON client_incomes
    FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();


CREATE TABLE client_assets (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    client_id UUID NOT NULL,
    snapshot_id UUID NOT NULL,
    description TEXT NOT NULL
        CONSTRAINT chk_client_assets_description_not_empty
        CHECK (is_nonblank_text(description) AND char_length(description) <= 120),
    value NUMERIC(14, 2) NOT NULL
        CHECK (value > 0),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'deleted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_client_assets_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id, snapshot_id)
        REFERENCES client_financial_snapshots(organization_id, subscription_id, client_id, id)
);

CREATE INDEX idx_client_assets_client_snapshot
    ON client_assets (organization_id, subscription_id, client_id, snapshot_id);

CREATE INDEX idx_client_assets_snapshot_active
    ON client_assets (organization_id, subscription_id, snapshot_id)
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_client_assets_updated_at
    BEFORE UPDATE ON client_assets
    FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE client_debts (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    client_id UUID NOT NULL,
    snapshot_id UUID NOT NULL,
    description TEXT NOT NULL
        CONSTRAINT chk_client_debts_description_not_empty
        CHECK (is_nonblank_text(description) AND char_length(description) <= 120),
    balance NUMERIC(14, 2) NOT NULL
        CHECK (balance > 0),
    interest_rate NUMERIC(5, 2) NOT NULL
        CHECK (interest_rate >= 0),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'deleted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_client_debts_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id, snapshot_id)
        REFERENCES client_financial_snapshots(organization_id, subscription_id, client_id, id)
);

CREATE INDEX idx_client_debts_client_snapshot
    ON client_debts (organization_id, subscription_id, client_id, snapshot_id);

CREATE INDEX idx_client_debts_snapshot_active
    ON client_debts (organization_id, subscription_id, snapshot_id)
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_client_debts_updated_at
    BEFORE UPDATE ON client_debts
    FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();


CREATE OR REPLACE FUNCTION prevent_finalized_snapshot_item_mutation()
RETURNS TRIGGER AS $$
DECLARE
    v_snapshot_id UUID := COALESCE(NEW.snapshot_id, OLD.snapshot_id);
    v_status TEXT;
BEGIN
    SELECT status INTO v_status
    FROM client_financial_snapshots
    WHERE id = v_snapshot_id;

    IF v_status = 'finalized' THEN
        RAISE EXCEPTION 'Cannot % items on finalized snapshot %', TG_OP, v_snapshot_id
            USING ERRCODE = '23514';
    END IF;
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

DO $$
DECLARE
    t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'client_expenses', 'client_incomes', 'client_assets', 'client_debts'
    ] LOOP
        EXECUTE format(
            'DROP TRIGGER IF EXISTS %I ON %I',
            'trg_' || t || '_prevent_finalized_mutation', t
        );
        EXECUTE format(
            'CREATE TRIGGER %I
             BEFORE INSERT OR UPDATE OR DELETE ON %I
             FOR EACH ROW EXECUTE FUNCTION prevent_finalized_snapshot_item_mutation()',
            'trg_' || t || '_prevent_finalized_mutation', t
        );
    END LOOP;
END;
$$;

CREATE TABLE client_protection_needs (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    client_id UUID NOT NULL,
    need_type TEXT NOT NULL
        CHECK (need_type IN (
            'debt_repayment',
            'income_replacement',
            'mortgage_repayment',
            'education_funding',
            'final_expenses',
            'emergency_fund'
        )),
    amount NUMERIC(14, 2) NOT NULL
        CHECK (amount >= 0),
    is_secured BOOLEAN NOT NULL DEFAULT FALSE,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'deleted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_client_protection_needs_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id)
        REFERENCES clients(organization_id, subscription_id, id)
);

CREATE INDEX idx_client_protection_needs_client_active
    ON client_protection_needs (organization_id, subscription_id, client_id, created_at ASC)
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_client_protection_needs_updated_at
    BEFORE UPDATE ON client_protection_needs
    FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE goal_types (
    code TEXT PRIMARY KEY
        CONSTRAINT chk_goal_types_code_format CHECK (code ~ '^[a-z0-9][a-z0-9_]{0,63}$'),
    name TEXT NOT NULL,
    duration TEXT NOT NULL
        CHECK (duration IN ('short_term', 'medium_term', 'long_term')),
    category TEXT NOT NULL
);

INSERT INTO goal_types (code, name, duration, category) VALUES
    ('emergency_fund', 'Build Savings for Unexpected Expenses', 'short_term', 'Emergency Fund'),
    ('debt_payoff', 'Pay Off Credit Cards / Debts', 'short_term', 'Debt Payoff'),
    ('major_purchase', 'Make a Major Purchase', 'short_term', 'Cash Flow'),
    ('buy_home', 'Buy a New Home', 'medium_term', 'Real Estate'),
    ('mortgage_payoff', 'Reduce or Pay Off Mortgage', 'medium_term', 'Equity Goal'),
    ('alternative_income', 'Alternative Income (Disability / Death Protection)', 'medium_term', 'Insurance'),
    ('retirement', 'Build Retirement Wealth', 'long_term', 'Core Target'),
    ('education', 'Education Funding', 'long_term', '529 College'),
    ('aging_parents', 'Help Support Aging Parents', 'long_term', 'Family Trust'),
    ('legacy_estate', 'Other Horizon Goals', 'long_term', 'Legacy / Estate')
ON CONFLICT (code) DO NOTHING;

CREATE TABLE goals (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    client_id UUID NOT NULL,
    name TEXT NOT NULL,
    duration TEXT
        CHECK (duration IS NULL OR duration IN ('short_term', 'medium_term', 'long_term')),
    goal_type TEXT REFERENCES goal_types(code),
    category TEXT,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'inactive', 'achieved', 'archived', 'deleted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_goals_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id)
        REFERENCES clients(organization_id, subscription_id, id)
);

CREATE INDEX idx_goals_client_active
ON goals (organization_id, subscription_id, client_id)
WHERE deleted_at IS NULL;

CREATE TRIGGER trg_goals_updated_at
BEFORE UPDATE ON goals
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();


CREATE TABLE notes (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    client_id UUID NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    author_membership_id UUID,
    author_agent_id UUID,
    version INTEGER NOT NULL DEFAULT 1,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_notes_single_author
        CHECK (num_nonnulls(author_membership_id, author_agent_id) = 1),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id)
        REFERENCES clients(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, author_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, author_agent_id)
        REFERENCES agents(organization_id, id)
);

CREATE INDEX idx_notes_client_chronological
ON notes (organization_id, subscription_id, client_id, created_at DESC)
WHERE deleted_at IS NULL;

CREATE TRIGGER trg_notes_updated_at
BEFORE UPDATE ON notes
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();


CREATE TABLE note_history (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    note_id UUID NOT NULL,
    version_number INTEGER NOT NULL
        CONSTRAINT chk_note_history_version CHECK (version_number >= 1),
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    edited_by_membership_id UUID,
    edited_by_agent_id UUID,
    version_updated_at TIMESTAMPTZ NOT NULL,
    archived_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_note_history_single_editor
        CHECK (num_nonnulls(edited_by_membership_id, edited_by_agent_id) = 1),
    UNIQUE (organization_id, subscription_id, id),
    UNIQUE (organization_id, subscription_id, note_id, version_number),
    FOREIGN KEY (organization_id, subscription_id, note_id)
        REFERENCES notes(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, edited_by_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, edited_by_agent_id)
        REFERENCES agents(organization_id, id)
);

CREATE INDEX idx_note_history_note_version
    ON note_history (organization_id, subscription_id, note_id, version_number DESC);

CREATE OR REPLACE FUNCTION prevent_note_history_mutation()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Note history records are immutable: % are prohibited', TG_OP
        USING ERRCODE = '42501';
    RETURN NULL;
END;
$$;

CREATE TRIGGER trg_note_history_immutable_stmt
    BEFORE UPDATE OR DELETE OR TRUNCATE ON note_history
    FOR EACH STATEMENT EXECUTE FUNCTION prevent_note_history_mutation();

CREATE TRIGGER trg_note_history_immutable_row
    BEFORE UPDATE OR DELETE ON note_history
    FOR EACH ROW EXECUTE FUNCTION prevent_note_history_mutation();

CREATE TABLE folders (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    parent_folder_id UUID,
    name TEXT NOT NULL,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id)
        REFERENCES subscriptions(organization_id, id),
    FOREIGN KEY (organization_id, subscription_id, parent_folder_id)
        REFERENCES folders(organization_id, subscription_id, id),
    CHECK (parent_folder_id IS NULL OR parent_folder_id != id)
);

CREATE INDEX idx_folders_parent_active
ON folders (organization_id, subscription_id, parent_folder_id)
WHERE deleted_at IS NULL;

CREATE OR REPLACE FUNCTION enforce_folder_hierarchy_integrity()
RETURNS TRIGGER AS $$
DECLARE
    v_cycle_detected BOOLEAN;
BEGIN
    -- Never allow a folder to move across organizations or subscriptions
    IF NEW.organization_id IS DISTINCT FROM OLD.organization_id
       OR NEW.subscription_id IS DISTINCT FROM OLD.subscription_id
    THEN
        RAISE EXCEPTION 'Folder % cannot be moved across organizations or subscriptions', OLD.id
            USING ERRCODE = '23514';
    END IF;

    -- If moving to root (NULL) or parent_folder_id is unchanged, no cycle is possible
    IF NEW.parent_folder_id IS NULL
       OR NEW.parent_folder_id IS NOT DISTINCT FROM OLD.parent_folder_id
    THEN
        RETURN NEW;
    END IF;

    WITH RECURSIVE ancestors AS (
        SELECT id, parent_folder_id
        FROM folders
        WHERE organization_id = NEW.organization_id
          AND subscription_id = NEW.subscription_id
          AND id = NEW.parent_folder_id
        UNION ALL
        SELECT f.id, f.parent_folder_id
        FROM folders f
        INNER JOIN ancestors a
            ON f.organization_id = NEW.organization_id
           AND f.subscription_id = NEW.subscription_id
           AND f.id = a.parent_folder_id
    )
    SELECT EXISTS (SELECT 1 FROM ancestors WHERE id = NEW.id) INTO v_cycle_detected;

    IF v_cycle_detected THEN
        RAISE EXCEPTION 'Cannot move folder % inside its own descendant %', NEW.id, NEW.parent_folder_id
            USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_folders_hierarchy_integrity
BEFORE UPDATE OF organization_id, subscription_id, parent_folder_id ON folders
FOR EACH ROW EXECUTE FUNCTION enforce_folder_hierarchy_integrity();

CREATE TRIGGER trg_folders_updated_at
BEFORE UPDATE ON folders
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE documents (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    folder_id UUID,
    client_id UUID,
    name TEXT NOT NULL,
    storage_key TEXT,
    classification TEXT NOT NULL DEFAULT 'confidential'
        CHECK (classification IN ('internal', 'confidential', 'restricted')),
    content_summary TEXT,
    workflow_status TEXT NOT NULL DEFAULT 'unsent'
        CHECK (workflow_status IN ('unsent', 'sent', 'yet_to_be_signed', 'signed', 'completed')),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('provisioning', 'active', 'legal_hold', 'deleted')),
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_documents_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id)
        REFERENCES subscriptions(organization_id, id),
    FOREIGN KEY (organization_id, subscription_id, folder_id)
        REFERENCES folders(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id)
        REFERENCES clients(organization_id, subscription_id, id)
);

CREATE INDEX idx_documents_client_active
ON documents (organization_id, subscription_id, client_id, created_at DESC)
WHERE deleted_at IS NULL;

CREATE INDEX idx_documents_folder_active
ON documents (organization_id, subscription_id, folder_id)
WHERE deleted_at IS NULL;

CREATE TRIGGER trg_documents_updated_at
BEFORE UPDATE ON documents
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- ============================================================================
-- meetings & tasks; includes followups + SLA tracking
-- ============================================================================
CREATE TABLE meeting_types (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    advisor_membership_id UUID NOT NULL,
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    duration_minutes INTEGER NOT NULL DEFAULT 30
        CHECK (duration_minutes BETWEEN 5 AND 480),
    slot_interval_minutes INTEGER NOT NULL DEFAULT 15
        CHECK (slot_interval_minutes IN (5, 10, 15, 20, 30, 60)),
    buffer_before_minutes INTEGER NOT NULL DEFAULT 0
        CHECK (buffer_before_minutes BETWEEN 0 AND 120),
    buffer_after_minutes INTEGER NOT NULL DEFAULT 0
        CHECK (buffer_after_minutes BETWEEN 0 AND 120),
    minimum_notice_minutes INTEGER NOT NULL DEFAULT 60
        CHECK (minimum_notice_minutes >= 0),
    max_days_in_advance INTEGER NOT NULL DEFAULT 60
        CHECK (max_days_in_advance BETWEEN 1 AND 365),
    meeting_mode TEXT NOT NULL DEFAULT 'video'
        CHECK (meeting_mode IN ('video', 'phone', 'in_person')),
    pre_meeting_agent_id UUID,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, subscription_id, id),
    UNIQUE (organization_id, advisor_membership_id, slug),
    FOREIGN KEY (organization_id, subscription_id)
        REFERENCES subscriptions(organization_id, id),
    FOREIGN KEY (organization_id, advisor_membership_id)
        REFERENCES advisor_profiles(organization_id, membership_id),
    FOREIGN KEY (organization_id, pre_meeting_agent_id)
        REFERENCES agents(organization_id, id)
);

CREATE INDEX idx_meeting_types_advisor
ON meeting_types (organization_id, subscription_id, advisor_membership_id)
WHERE is_active = TRUE;

CREATE TRIGGER trg_meeting_types_updated_at
BEFORE UPDATE ON meeting_types
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();


-- half-open ranges allow adjacent meetings without treating their shared boundary as overlap
-- GiST exclusion makes the no-overlapping-busy-meetings rule a database invariant
CREATE TABLE meetings (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    advisor_membership_id UUID,
    meeting_type_id UUID,
    folder_id UUID,
    client_id UUID,
    title TEXT NOT NULL,
    category TEXT,
    agenda TEXT,
    meeting_mode TEXT NOT NULL DEFAULT 'video'
        CHECK (meeting_mode IN ('video', 'phone', 'in_person')),
    location_or_platform TEXT,
    meeting_url TEXT,
    meeting_code TEXT,
    external_calendar_id TEXT,
    external_event_id TEXT,
    is_busy BOOLEAN NOT NULL DEFAULT TRUE,
    organizer_membership_id UUID,
    organizer_agent_id UUID,
    attendee_membership_ids UUID[] NOT NULL DEFAULT '{}',
    scheduled_range TSTZRANGE NOT NULL
        CHECK (
            NOT isempty(scheduled_range)
            AND lower_inc(scheduled_range)
            AND NOT upper_inc(scheduled_range)
            AND (upper(scheduled_range) - lower(scheduled_range) <= INTERVAL '24 hours')
        ),
    scheduled_at TIMESTAMPTZ GENERATED ALWAYS AS (lower(scheduled_range)) STORED,
    duration_minutes INTEGER GENERATED ALWAYS AS (
        (EXTRACT(EPOCH FROM (upper(scheduled_range) - lower(scheduled_range))) / 60)::INTEGER
    ) STORED,
    completion_status TEXT NOT NULL DEFAULT 'scheduled'
        CHECK (completion_status IN ('scheduled', 'rescheduled', 'completed', 'no_show', 'cancelled')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_meetings_cancelled_not_busy
        CHECK (completion_status != 'cancelled' OR is_busy = FALSE),
    CONSTRAINT chk_meetings_single_organizer
        CHECK (num_nonnulls(organizer_membership_id, organizer_agent_id) = 1),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id)
        REFERENCES subscriptions(organization_id, id),
    FOREIGN KEY (organization_id, subscription_id, folder_id)
        REFERENCES folders(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id)
        REFERENCES clients(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, advisor_membership_id)
        REFERENCES advisor_profiles(organization_id, membership_id),
    FOREIGN KEY (organization_id, organizer_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, organizer_agent_id)
        REFERENCES agents(organization_id, id),
    FOREIGN KEY (organization_id, subscription_id, meeting_type_id)
        REFERENCES meeting_types(organization_id, subscription_id, id),
    CONSTRAINT excl_meetings_no_advisor_busy_overlap
        EXCLUDE USING GIST (
            organization_id WITH =,
            advisor_membership_id WITH =,
            scheduled_range WITH &&
        )
        WHERE (
            completion_status IN ('scheduled', 'rescheduled')
            AND is_busy = TRUE
            AND deleted_at IS NULL
            AND advisor_membership_id IS NOT NULL
        )
);

CREATE INDEX idx_meetings_advisor_schedule
    ON meetings (organization_id, advisor_membership_id, scheduled_at ASC)
    WHERE deleted_at IS NULL;

CREATE INDEX idx_meetings_client_active
    ON meetings (organization_id, subscription_id, client_id, scheduled_at DESC) 
    WHERE deleted_at IS NULL;

CREATE TRIGGER trg_meetings_updated_at
BEFORE UPDATE ON meetings
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE tasks (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    advisor_membership_id UUID,
    folder_id UUID,
    client_id UUID,
    meeting_id UUID,
    task_type TEXT NOT NULL DEFAULT 'general'
        CHECK (task_type IN ('general', 'follow_up', 'agent_prep')),
    category TEXT DEFAULT 'presentations'
        CHECK (category IS NULL OR category IN ('presentations', 'follow_ups')),
    title TEXT NOT NULL
        CHECK (length(btrim(title)) > 0),
    description TEXT,
    priority TEXT NOT NULL DEFAULT 'medium'
        CHECK (priority IN ('low', 'medium', 'high')),
    onboarding_stage TEXT
        CHECK (onboarding_stage IS NULL OR onboarding_stage IN (
            'corporate_introduction',
            'investment_education',
            'tax_education',
            'insurance_education',
            'financial_needs_analysis',
            'financial_plan'
        )),
    due_at TIMESTAMPTZ,
    assignee_membership_id UUID,
    assignee_agent_id UUID,
    assigned_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    last_error TEXT,
    task_status TEXT NOT NULL DEFAULT 'todo'
        CHECK (task_status IN ('todo', 'in_progress', 'in_review', 'completed', 'cancelled', 'failed')),
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_tasks_completed_at
        CHECK ((task_status = 'completed') = (completed_at IS NOT NULL)),
    CONSTRAINT chk_tasks_single_assignee
        CHECK (num_nonnulls(assignee_membership_id, assignee_agent_id) <= 1),
    CONSTRAINT chk_tasks_follow_up_requires_fields
    CHECK (
        task_type != 'follow_up'
        OR (
            advisor_membership_id IS NOT NULL
            AND client_id IS NOT NULL
            AND onboarding_stage IS NOT NULL
            AND due_at IS NOT NULL
        )
    ),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id)
        REFERENCES subscriptions(organization_id, id),
    FOREIGN KEY (organization_id, subscription_id, folder_id)
        REFERENCES folders(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id)
        REFERENCES clients(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, meeting_id)
        REFERENCES meetings(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, advisor_membership_id)
        REFERENCES advisor_profiles(organization_id, membership_id),
    FOREIGN KEY (organization_id, assignee_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, assignee_agent_id)
        REFERENCES agents(organization_id, id)
);

CREATE INDEX idx_tasks_assignee_membership_active
ON tasks (organization_id, assignee_membership_id, task_status)
WHERE deleted_at IS NULL AND assignee_membership_id IS NOT NULL;

CREATE INDEX idx_tasks_assignee_agent_active
ON tasks (organization_id, assignee_agent_id, task_status)
WHERE deleted_at IS NULL AND assignee_agent_id IS NOT NULL;

CREATE INDEX idx_tasks_client_active
ON tasks (organization_id, subscription_id, client_id, task_status)
WHERE deleted_at IS NULL;

CREATE INDEX idx_tasks_advisor_due_active
ON tasks (organization_id, advisor_membership_id, due_at ASC)
WHERE deleted_at IS NULL AND task_status IN ('todo', 'in_progress', 'in_review');

CREATE TRIGGER trg_tasks_updated_at
BEFORE UPDATE ON tasks
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- ============================================================================
-- scheduling, availability, public booking engine
-- ============================================================================
CREATE TABLE public_booking_links (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    organizer_membership_id UUID NOT NULL,
    advisor_membership_id UUID,
    meeting_type_id UUID,
    public_token TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    hold_ttl_seconds INTEGER NOT NULL DEFAULT 300
        CHECK (hold_ttl_seconds BETWEEN 60 AND 1800),
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, organizer_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, subscription_id)
        REFERENCES subscriptions(organization_id, id),
    FOREIGN KEY (organization_id, advisor_membership_id)
        REFERENCES advisor_profiles(organization_id, membership_id),
    FOREIGN KEY (organization_id, subscription_id, meeting_type_id)
        REFERENCES meeting_types(organization_id, subscription_id, id)
);

CREATE TRIGGER trg_public_booking_links_updated_at
BEFORE UPDATE ON public_booking_links
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- store recurring local business hours separately from dated exceptions
CREATE TABLE availability_rules (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    advisor_membership_id UUID NOT NULL,
    day_of_week SMALLINT NOT NULL
        CHECK (day_of_week BETWEEN 0 AND 6), -- 0 = Sunday .. 6 = Saturday
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    timezone TEXT NOT NULL DEFAULT 'America/Toronto',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    valid_from DATE NOT NULL DEFAULT CURRENT_DATE,
    valid_until DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, id),
    FOREIGN KEY (organization_id, advisor_membership_id)
        REFERENCES advisor_profiles(organization_id, membership_id) ON DELETE CASCADE,
    CONSTRAINT chk_availability_rule_time_order
        CHECK (end_time > start_time),
    CONSTRAINT chk_availability_rule_validity_window
        CHECK (valid_until IS NULL OR valid_until >= valid_from)
);

CREATE INDEX idx_availability_rules_advisor_active
ON availability_rules (organization_id, advisor_membership_id, day_of_week)
WHERE is_active = TRUE;

CREATE TRIGGER trg_availability_rules_updated_at
BEFORE UPDATE ON availability_rules
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- overrides represent date-specific availability or closures that take precedence in scheduling
CREATE TABLE availability_overrides (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    advisor_membership_id UUID NOT NULL,
    override_date DATE NOT NULL,
    is_available BOOLEAN NOT NULL DEFAULT FALSE,
    custom_window TSTZRANGE,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, id),
    FOREIGN KEY (organization_id, advisor_membership_id)
        REFERENCES advisor_profiles(organization_id, membership_id) ON DELETE CASCADE,
    CONSTRAINT chk_override_window_bounds CHECK (
        custom_window IS NULL
        OR (
            NOT isempty(custom_window)
            AND lower_inc(custom_window)
            AND NOT upper_inc(custom_window)
            AND (upper(custom_window) - lower(custom_window) <= INTERVAL '24 hours')
        )
    ),
    CONSTRAINT chk_override_available_requires_window CHECK (
        (is_available = TRUE AND custom_window IS NOT NULL)
        OR (is_available = FALSE)
    )
);

CREATE INDEX idx_availability_overrides_advisor_date
ON availability_overrides (organization_id, advisor_membership_id, override_date);

CREATE TRIGGER trg_availability_overrides_updated_at
BEFORE UPDATE ON availability_overrides
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE public_prospects (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    email TEXT NOT NULL,
    full_name TEXT NOT NULL,
    phone TEXT,
    company_name TEXT,
    linked_client_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id)
        REFERENCES subscriptions(organization_id, id),
    FOREIGN KEY (organization_id, subscription_id, linked_client_id)
        REFERENCES clients(organization_id, subscription_id, id)
);

CREATE UNIQUE INDEX uq_public_prospects_email
ON public_prospects (organization_id, subscription_id, lower(email));

CREATE TRIGGER trg_public_prospects_updated_at
BEFORE UPDATE ON public_prospects
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

-- a hold temporarily reserves capacity; confirmation converts it into a durable booking
-- reserve buffers as well as the client-visible slot to prevent back-to-back meetings
-- from violating preparation, travel, or follow-up requirements.
-- exclusion constraint is the final database-level guard against overlapping reservations
CREATE TABLE bookings (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID NOT NULL,
    advisor_membership_id UUID NOT NULL,
    booking_link_id UUID NOT NULL,
    meeting_type_id UUID NOT NULL,
    prospect_id UUID,
    client_id UUID,
    internal_meeting_id UUID,
    status TEXT NOT NULL DEFAULT 'HELD'
        CHECK (status IN ('HELD', 'CONFIRMED', 'CANCELLED', 'EXPIRED')),
    -- client-visible appointment interval: [start_at, end_at)
    slot_range TSTZRANGE NOT NULL,
    -- conflict-enforced interval including buffers: [start_at - buffer_before, end_at + buffer_after)
    reserved_range TSTZRANGE NOT NULL,
    prospect_timezone TEXT NOT NULL DEFAULT 'UTC',
    reschedule_token_hash TEXT UNIQUE,
    meeting_topic TEXT,
    prospect_notes TEXT,
    hold_expires_at TIMESTAMPTZ,
    cancel_token_hash TEXT UNIQUE,
    cancelled_at TIMESTAMPTZ,
    cancellation_reason TEXT,
    rescheduled_from_id UUID,
    idempotency_key TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, subscription_id, id),
    UNIQUE (organization_id, idempotency_key),
    FOREIGN KEY (organization_id, subscription_id)
        REFERENCES subscriptions(organization_id, id),
    FOREIGN KEY (organization_id, advisor_membership_id)
        REFERENCES advisor_profiles(organization_id, membership_id),
    FOREIGN KEY (organization_id, subscription_id, booking_link_id)
        REFERENCES public_booking_links(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, meeting_type_id)
        REFERENCES meeting_types(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, prospect_id)
        REFERENCES public_prospects(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, client_id)
        REFERENCES clients(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, internal_meeting_id)
        REFERENCES meetings(organization_id, subscription_id, id),
    FOREIGN KEY (organization_id, subscription_id, rescheduled_from_id)
        REFERENCES bookings(organization_id, subscription_id, id),

    -- range sanity checks: canonical half-open [start, end), non-empty, < 24h, reserved contains slot
    CONSTRAINT chk_bookings_slot_range_valid CHECK (
        NOT isempty(slot_range)
        AND NOT lower_inf(slot_range)
        AND NOT upper_inf(slot_range)
        AND isfinite(lower(slot_range))
        AND isfinite(upper(slot_range))
        AND lower_inc(slot_range)
        AND NOT upper_inc(slot_range)
        AND upper(slot_range) > lower(slot_range)
        AND upper(slot_range) - lower(slot_range) <= INTERVAL '24 hours'
    ),
    CONSTRAINT chk_bookings_reserved_range_valid CHECK (
        NOT isempty(reserved_range)
        AND NOT lower_inf(reserved_range)
        AND NOT upper_inf(reserved_range)
        AND isfinite(lower(reserved_range))
        AND isfinite(upper(reserved_range))
        AND lower_inc(reserved_range)
        AND NOT upper_inc(reserved_range)
        AND upper(reserved_range) > lower(reserved_range)
        AND reserved_range @> slot_range
        AND upper(reserved_range) - lower(reserved_range) <= INTERVAL '24 hours'
    ),
    CONSTRAINT chk_bookings_status_invariants CHECK (
        (status = 'HELD' AND hold_expires_at IS NOT NULL)
        OR (status = 'CONFIRMED' AND hold_expires_at IS NULL AND (prospect_id IS NOT NULL OR client_id IS NOT NULL) AND cancel_token_hash IS NOT NULL)
        OR (status = 'CANCELLED' AND cancelled_at IS NOT NULL)
        OR (status = 'EXPIRED')
    ),
    -- concurrency guarantee: scoped gist exclusion constraint
    -- prevents any two held or confirmed bookings for the same advisor from overlapping reserved_range
    CONSTRAINT excl_bookings_no_advisor_overlap
        EXCLUDE USING GIST (
            organization_id WITH =,
            advisor_membership_id WITH =,
            reserved_range WITH &&
        )
        WHERE (status IN ('HELD', 'CONFIRMED'))
);

CREATE TRIGGER trg_bookings_updated_at
BEFORE UPDATE ON bookings
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE INDEX idx_bookings_advisor_start_time
ON bookings (organization_id, advisor_membership_id, lower(slot_range))
WHERE status IN ('HELD', 'CONFIRMED');

CREATE INDEX idx_bookings_expired_holds
ON bookings (hold_expires_at)
WHERE status = 'HELD';

CREATE INDEX idx_bookings_client
ON bookings (organization_id, subscription_id, client_id)
WHERE client_id IS NOT NULL;

CREATE INDEX idx_bookings_prospect
ON bookings (organization_id, subscription_id, prospect_id)
WHERE prospect_id IS NOT NULL;

CREATE INDEX idx_bookings_internal_meeting
ON bookings (organization_id, subscription_id, internal_meeting_id)
WHERE internal_meeting_id IS NOT NULL;

-- Cross-table schedule serialization (Bookings <-> Meetings)
CREATE OR REPLACE FUNCTION lock_advisor_schedule_keys(p_keys TEXT[])
RETURNS VOID AS $$
DECLARE
    v_lock_id BIGINT;
BEGIN
    FOR v_lock_id IN
        SELECT DISTINCT hashtextextended(k, 0)
        FROM unnest(p_keys) AS u(k)
        ORDER BY 1
    LOOP
        PERFORM pg_advisory_xact_lock(v_lock_id);
    END LOOP;
END;
$$ LANGUAGE plpgsql;

-- expire stale holds during booking writes to reclaim capacity without relying solely on a worker
-- check internal meetings too: the booking exclusion constraint cannot see another table.
CREATE OR REPLACE FUNCTION enforce_booking_availability_and_evict_holds()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        PERFORM lock_advisor_schedule_keys(ARRAY[
            OLD.organization_id::TEXT || ':' || OLD.advisor_membership_id::TEXT,
            NEW.organization_id::TEXT || ':' || NEW.advisor_membership_id::TEXT
        ]);
    ELSE
        PERFORM lock_advisor_schedule_keys(ARRAY[
            NEW.organization_id::TEXT || ':' || NEW.advisor_membership_id::TEXT
        ]);
    END IF;

    IF NEW.status IN ('HELD', 'CONFIRMED') THEN
        -- evict expired holds
        UPDATE bookings
        SET status = 'EXPIRED', updated_at = now(), version = version + 1
        WHERE organization_id = NEW.organization_id
          AND advisor_membership_id = NEW.advisor_membership_id
          AND status = 'HELD'
          AND hold_expires_at <= now()
          AND reserved_range && NEW.reserved_range
          AND id != NEW.id;

        -- prevent conflict against internal busy meetings (excluding the meeting linked to this booking)
        IF EXISTS (
            SELECT 1 FROM meetings m
            WHERE m.organization_id = NEW.organization_id
              AND m.advisor_membership_id = NEW.advisor_membership_id
              AND m.completion_status IN ('scheduled', 'rescheduled')
              AND m.is_busy = TRUE
              AND m.deleted_at IS NULL
              AND m.scheduled_range && NEW.reserved_range
              AND (NEW.internal_meeting_id IS NULL OR m.id != NEW.internal_meeting_id)
        ) THEN
            RAISE EXCEPTION 'Advisor % has a conflicting busy internal meeting during %',
                NEW.advisor_membership_id, NEW.reserved_range
                USING ERRCODE = '23P01';
        END IF;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Prevent recursive trigger execution when evicting expired booking holds:
CREATE TRIGGER trg_bookings_jit_evict_and_check_meetings
BEFORE INSERT OR UPDATE OF
    organization_id, advisor_membership_id, subscription_id, meeting_type_id,
    slot_range, reserved_range, status, hold_expires_at, internal_meeting_id
ON bookings
FOR EACH ROW
WHEN (NEW.status IN ('HELD', 'CONFIRMED'))
EXECUTE FUNCTION enforce_booking_availability_and_evict_holds();

-- inverse check on `meetings` so inserting/updating a busy internal meeting cannot double-book over an active booking
CREATE OR REPLACE FUNCTION prevent_meeting_overlap_with_bookings()
RETURNS TRIGGER AS $$
BEGIN
    PERFORM lock_advisor_schedule_keys(
        array_remove(
            ARRAY[
                CASE
                    WHEN TG_OP = 'UPDATE' AND OLD.advisor_membership_id IS NOT NULL
                    THEN OLD.organization_id::TEXT || ':' || OLD.advisor_membership_id::TEXT
                END,
                CASE
                    WHEN NEW.advisor_membership_id IS NOT NULL
                    THEN NEW.organization_id::TEXT || ':' || NEW.advisor_membership_id::TEXT
                END
            ],
            NULL
        )
    );

    IF NEW.completion_status IN ('scheduled', 'rescheduled')
       AND NEW.is_busy = TRUE
       AND NEW.deleted_at IS NULL
       AND NEW.advisor_membership_id IS NOT NULL
    THEN
        UPDATE bookings
        SET status = 'EXPIRED', updated_at = now(), version = version + 1
        WHERE organization_id = NEW.organization_id
          AND advisor_membership_id = NEW.advisor_membership_id
          AND status = 'HELD'
          AND hold_expires_at <= now()
          AND reserved_range && NEW.scheduled_range;

        IF EXISTS (
            SELECT 1 FROM bookings b
            WHERE b.organization_id = NEW.organization_id
              AND b.advisor_membership_id = NEW.advisor_membership_id
              AND (
                  b.status = 'CONFIRMED'
                  OR (b.status = 'HELD' AND b.hold_expires_at > now())
              )
              AND b.reserved_range && NEW.scheduled_range
              AND (b.internal_meeting_id IS NULL OR b.internal_meeting_id != NEW.id)
        ) THEN
            RAISE EXCEPTION 'Advisor % has an active booking overlapping meeting window %',
                NEW.advisor_membership_id, NEW.scheduled_range
                USING ERRCODE = '23P01';
        END IF;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_meetings_check_booking_conflicts
BEFORE INSERT OR UPDATE OF
    organization_id, scheduled_range, completion_status, is_busy, deleted_at, advisor_membership_id
ON meetings
FOR EACH ROW
EXECUTE FUNCTION prevent_meeting_overlap_with_bookings();

-- ============================================================================
-- groups, role definitions & role assignments; source of truth for openfga
-- ============================================================================
CREATE TABLE groups (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL
        REFERENCES organizations(id),
    name TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'inactive', 'deleted')),
    created_by_membership_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_groups_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    UNIQUE (organization_id, id),
    UNIQUE (organization_id, name),
    FOREIGN KEY (organization_id, created_by_membership_id)
        REFERENCES memberships(organization_id, id)
);

CREATE TRIGGER trg_groups_updated_at
BEFORE UPDATE ON groups
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE group_members (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    group_id UUID NOT NULL,
    membership_id UUID NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'revoked')),
    added_by_membership_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at TIMESTAMPTZ,
    CONSTRAINT chk_group_memberships_revoked
        CHECK ((status = 'revoked') = (revoked_at IS NOT NULL)),
    FOREIGN KEY (organization_id, membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, added_by_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, group_id)
        REFERENCES groups(organization_id, id)
);

CREATE UNIQUE INDEX uq_active_group_member
ON group_members (organization_id, group_id, membership_id)
WHERE status = 'active';

CREATE TABLE role_definitions (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL
        REFERENCES organizations(id),
    name TEXT NOT NULL,
    description TEXT,
    resource_scope_type TEXT NOT NULL
        CHECK (resource_scope_type IN (
            'organization', 'subscription', 'client', 'goal', 'note',
            'folder', 'document', 'task', 'meeting'
        )),
    capabilities TEXT[] NOT NULL,
    is_system_role BOOLEAN NOT NULL DEFAULT FALSE,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'deleted')),
    version INTEGER NOT NULL DEFAULT 1,
    created_by_membership_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT chk_role_definitions_soft_delete
        CHECK ((status = 'deleted') = (deleted_at IS NOT NULL)),
    CONSTRAINT chk_role_definitions_capabilities CHECK (
        cardinality(capabilities) > 0
        AND (
            (resource_scope_type = 'organization' AND capabilities <@ ARRAY[
                'view', 'create', 'edit', 'delete', 'propose', 'manage_access',
                'manage_subscriptions', 'manage_groups', 'manage_agents', 'manage_roles'
            ]::TEXT[])
            OR (resource_scope_type IN ('subscription', 'client', 'folder', 'meeting') AND capabilities <@ ARRAY[
                'view', 'create', 'edit', 'delete', 'manage_access'
            ]::TEXT[])
            OR (resource_scope_type IN ('goal', 'note', 'document', 'task') AND capabilities <@ ARRAY[
                'view', 'edit', 'delete', 'manage_access'
            ]::TEXT[])
        )
    ),
    UNIQUE (organization_id, id, resource_scope_type),
    -- Allows standard role names ('viewer', 'editor', 'admin') per resource type in each org
    UNIQUE (organization_id, resource_scope_type, name),
    FOREIGN KEY (organization_id, created_by_membership_id)
        REFERENCES memberships(organization_id, id)
);

CREATE TRIGGER trg_role_definitions_updated_at
BEFORE UPDATE ON role_definitions
FOR EACH ROW EXECUTE FUNCTION trigger_set_updated_at();

CREATE TABLE role_assignments (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    subscription_id UUID,
    role_definition_id UUID NOT NULL,
    subject_membership_id UUID,
    subject_group_id UUID,
    subject_agent_id UUID,
    scope_type TEXT NOT NULL
        CHECK (scope_type IN (
            'organization', 'subscription', 'client', 'goal', 'note',
            'folder', 'document', 'task', 'meeting'
        )),
    scope_id UUID NOT NULL,
    granted_by_membership_id UUID NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('provisioning', 'active', 'revoked', 'expired')),
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at TIMESTAMPTZ,
    version INTEGER NOT NULL DEFAULT 1,
    CONSTRAINT chk_role_assignments_revoked
        CHECK ((status = 'revoked') = (revoked_at IS NOT NULL)),
    CONSTRAINT chk_role_assignments_single_subject
        CHECK (num_nonnulls(subject_membership_id, subject_group_id, subject_agent_id) = 1),
    FOREIGN KEY (organization_id, role_definition_id, scope_type)
        REFERENCES role_definitions(organization_id, id, resource_scope_type),
    FOREIGN KEY (organization_id, subscription_id)
        REFERENCES subscriptions(organization_id, id),
    FOREIGN KEY (organization_id, subject_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, subject_group_id)
        REFERENCES groups(organization_id, id),
    FOREIGN KEY (organization_id, subject_agent_id)
        REFERENCES agents(organization_id, id),
    FOREIGN KEY (organization_id, granted_by_membership_id)
        REFERENCES memberships(organization_id, id),
    CONSTRAINT chk_role_assignments_subscription_scope CHECK (
        (scope_type = 'organization' AND subscription_id IS NULL AND scope_id = organization_id)
        OR (scope_type = 'subscription' AND subscription_id IS NOT NULL AND scope_id = subscription_id)
        OR (scope_type NOT IN ('organization', 'subscription') AND subscription_id IS NOT NULL)
    )
);

CREATE UNIQUE INDEX uq_role_assignments_active
ON role_assignments (
    organization_id, subject_membership_id, subject_group_id, subject_agent_id,
    scope_type, scope_id, role_definition_id
)
NULLS NOT DISTINCT
WHERE status IN ('provisioning', 'active');

CREATE INDEX idx_role_assignments_target_lookup
ON role_assignments (organization_id, subscription_id, scope_type, scope_id, status);

CREATE INDEX idx_role_assignments_subject_membership
ON role_assignments (organization_id, subject_membership_id, status)
WHERE subject_membership_id IS NOT NULL;

CREATE INDEX idx_role_assignments_subject_group
ON role_assignments (organization_id, subject_group_id, status)
WHERE subject_group_id IS NOT NULL;

CREATE INDEX idx_role_assignments_subject_agent
ON role_assignments (organization_id, subject_agent_id, status)
WHERE subject_agent_id IS NOT NULL;

-- delegation is a bounded grant of agent authority, not an unrestricted identity impersonation
CREATE TABLE agent_delegations (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL,
    agent_id UUID NOT NULL,
    correlation_id TEXT,
    target_subscription_id UUID NOT NULL,
    target_resource_type TEXT
        CHECK (
            target_resource_type IS NULL
            OR target_resource_type IN (
                'client', 'goal', 'note', 'folder', 'document', 'task', 'meeting'
            )
        ),
    target_resource_id UUID,
    capabilities TEXT[] NOT NULL,
    permitted_tools TEXT[] NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'provisioning'
        CHECK (status IN ('provisioning', 'active', 'revoked', 'expired')),
    granted_by_membership_id UUID NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    issued_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    CONSTRAINT chk_delegations_revoked
        CHECK ((status = 'revoked') = (revoked_at IS NOT NULL)),
    -- Strict governance: agents may only be delegated 'view' and 'propose'
    CONSTRAINT chk_agent_delegations_capabilities CHECK (
        cardinality(capabilities) > 0
        AND capabilities <@ ARRAY['view', 'propose']::TEXT[]
    ),
    UNIQUE (organization_id, id),
    FOREIGN KEY (organization_id, granted_by_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, agent_id)
        REFERENCES agents(organization_id, id),
    FOREIGN KEY (organization_id, target_subscription_id)
        REFERENCES subscriptions(organization_id, id),
    CHECK (
        target_subscription_id IS NOT NULL
        AND (
            (target_resource_type IS NULL AND target_resource_id IS NULL)
            OR (target_resource_type IS NOT NULL AND target_resource_id IS NOT NULL)
        )
    )
);

CREATE INDEX idx_agent_delegations_active
    ON agent_delegations (organization_id, agent_id, expires_at)
    WHERE status = 'active';

-- human approval workflow for high-risk agent actions
CREATE TABLE approval_requests (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL
        REFERENCES organizations(id),
    subscription_id UUID NOT NULL,
    requesting_agent_id UUID,
    requesting_membership_id UUID,
    delegation_id UUID,
    action_type TEXT NOT NULL,
    target_resource_type TEXT NOT NULL
        CHECK (target_resource_type IN (
            'client', 'goal', 'note', 'folder', 'document', 'task', 'meeting'
        )),
    target_resource_id UUID NOT NULL,
    action_payload JSONB NOT NULL,
    normalized_action_payload_hash TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    requested_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    approver_membership_id UUID,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected', 'expired', 'executed')),
    approved_at TIMESTAMPTZ,
    executed_at TIMESTAMPTZ,
    execution_result JSONB,
    UNIQUE (organization_id, idempotency_key),
    FOREIGN KEY (organization_id, requesting_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, approver_membership_id)
        REFERENCES memberships(organization_id, id),
    FOREIGN KEY (organization_id, subscription_id)
        REFERENCES subscriptions(organization_id, id),
    FOREIGN KEY (organization_id, requesting_agent_id)
        REFERENCES agents(organization_id, id),
    FOREIGN KEY (organization_id, delegation_id)
        REFERENCES agent_delegations(organization_id, id),

    -- Require at least one requester (agent or human membership)
    CONSTRAINT chk_approval_requests_requester_present CHECK (
        requesting_agent_id IS NOT NULL OR requesting_membership_id IS NOT NULL
    ),
    -- Prevent a human from approving their own request
    CONSTRAINT chk_approval_requests_no_self_approval CHECK (
        requesting_membership_id IS NULL
        OR approver_membership_id IS NULL
        OR requesting_membership_id != approver_membership_id
    ),
    -- Strict lifecycle invariants: 'approved' and 'executed' MUST have a human approver_membership_id
    CONSTRAINT chk_approval_requests_status_invariants CHECK (
        (status = 'pending' AND approver_membership_id IS NULL AND approved_at IS NULL AND executed_at IS NULL)
        OR (status = 'approved' AND approver_membership_id IS NOT NULL AND approved_at IS NOT NULL AND executed_at IS NULL)
        OR (status = 'executed' AND approver_membership_id IS NOT NULL AND approved_at IS NOT NULL AND executed_at IS NOT NULL)
        OR (status = 'rejected' AND approver_membership_id IS NOT NULL AND executed_at IS NULL)
        OR (status = 'expired' AND executed_at IS NULL)
    )
);

CREATE INDEX idx_approval_requests_pending
    ON approval_requests (organization_id, subscription_id, status, expires_at)
    WHERE status = 'pending';


-- ============================================================================
-- OpenFGA transactional outbox & reconciliation projections
-- Excluded from audit_trigger() to avoid internal plumbing noise
-- ============================================================================
CREATE TABLE authorization_projections (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL
        REFERENCES organizations(id),
    tuple_key TEXT NOT NULL,            -- canonical '<user_key>#<relation>@<object_key>'
    user_key TEXT NOT NULL,
    relation TEXT NOT NULL,
    object_key TEXT NOT NULL,
    condition_name TEXT,                -- e.g. 'non_expired_grant'
    condition_context JSONB,            -- e.g. {"expires_at": "..."}
    source_entity_type TEXT NOT NULL,
    source_entity_id UUID NOT NULL,
    source_version INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'active', 'revoked')),
    last_reconciled_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_entity_type, source_entity_id, tuple_key)
);

CREATE INDEX idx_authz_projections_source
ON authorization_projections (source_entity_type, source_entity_id, status);

CREATE INDEX idx_authz_projections_org_status
ON authorization_projections (organization_id, status);

CREATE TABLE outbox_events (
    id UUID PRIMARY KEY DEFAULT uuidv7(),
    organization_id UUID NOT NULL
        REFERENCES organizations(id),
    event_type TEXT NOT NULL,           -- e.g. 'authz.tuples.upsert', 'authz.tuples.delete'
    aggregate_type TEXT NOT NULL,
    aggregate_id UUID NOT NULL,
    aggregate_version INTEGER NOT NULL DEFAULT 1,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'processed', 'failed', 'dead_letter')),
    retry_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    processed_at TIMESTAMPTZ
);

CREATE INDEX idx_outbox_pending
ON outbox_events (available_at ASC, id ASC)
WHERE status IN ('pending', 'failed');

-- ============================================================================
-- Row-Level Security Helpers & Immutable Partitioned Audit Log
-- ============================================================================
CREATE OR REPLACE FUNCTION current_tenant_org_id()
RETURNS UUID LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.current_org_id', true), '')::UUID;
$$;

CREATE OR REPLACE FUNCTION is_rls_bypassed()
RETURNS BOOLEAN LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT current_setting('app.bypass_rls', true) = 'on';
$$;

CREATE TABLE audit_events (
    id UUID DEFAULT uuidv7(),
    organization_id UUID,
    subscription_id UUID,
    actor_type TEXT NOT NULL
        CHECK (actor_type IN ('membership', 'agent', 'prospect', 'platform', 'system')),
    actor_id TEXT, -- UUID of membership, agent, prospect, or identity; NULL only for pure system jobs
    effective_subject_id TEXT, -- Human membership on whose behalf an agent or delegate is acting
    delegation_id UUID,
    approval_request_id UUID,
    event_source TEXT NOT NULL DEFAULT 'db_trigger'
        CHECK (event_source IN ('db_trigger', 'application', 'system_cascade')),
    action_type TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    authorization_decision TEXT NOT NULL DEFAULT 'allow'
        CHECK (authorization_decision IN ('allow', 'deny', 'not_applicable')),
    outcome TEXT NOT NULL DEFAULT 'success'
        CHECK (outcome IN ('success', 'denied', 'error', 'pending_approval')),
    reason_code TEXT NOT NULL DEFAULT 'mutation_recorded',
    correlation_id TEXT,
    request_id TEXT,
    client_ip INET,
    user_agent TEXT,
    changed_fields TEXT[] NOT NULL DEFAULT '{}',
    before_state JSONB,
    after_state JSONB,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (id, occurred_at)
) PARTITION BY RANGE (occurred_at);

CREATE INDEX idx_audit_events_org_time
ON audit_events (organization_id, occurred_at DESC);

CREATE INDEX idx_audit_events_resource_lookup
ON audit_events (organization_id, resource_type, resource_id, occurred_at DESC);

CREATE INDEX idx_audit_events_actor_lookup
ON audit_events (organization_id, actor_type, actor_id, occurred_at DESC);

CREATE INDEX idx_audit_events_platform_time
ON audit_events (occurred_at DESC)
WHERE organization_id IS NULL;

CREATE OR REPLACE FUNCTION ensure_audit_events_partitions(months_ahead INT DEFAULT 12)
RETURNS VOID
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
    i INT;
    start_ts TIMESTAMPTZ;
    end_ts TIMESTAMPTZ;
    part_name TEXT;
    r TEXT;
BEGIN
    FOR i IN 0..months_ahead LOOP
        start_ts := date_trunc('month', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
            + make_interval(months => i);
        end_ts := start_ts + INTERVAL '1 month';
        part_name := 'audit_events_' || to_char(start_ts AT TIME ZONE 'UTC', 'YYYY_MM');

        EXECUTE format(
            'CREATE TABLE IF NOT EXISTS public.%I PARTITION OF public.audit_events
             FOR VALUES FROM (%L) TO (%L)',
            part_name, start_ts, end_ts
        );

        EXECUTE format('REVOKE ALL ON TABLE public.%I FROM PUBLIC', part_name);

        FOREACH r IN ARRAY ARRAY['orbit_app', 'orbit_test'] LOOP
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
                EXECUTE format('REVOKE ALL ON TABLE public.%I FROM %I', part_name, r);
            END IF;
        END LOOP;
    END LOOP;
END;
$$;

SELECT ensure_audit_events_partitions(12);

CREATE TABLE IF NOT EXISTS audit_events_default
PARTITION OF audit_events DEFAULT;

CREATE OR REPLACE FUNCTION audit_trigger()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    new_data JSONB;
    old_data JSONB;
    new_values JSONB := '{}'::jsonb;
    old_values JSONB := '{}'::jsonb;
    v_changed_fields TEXT[] := '{}';
    v_redacted_keys CONSTANT TEXT[] := ARRAY[
        'cancel_token_hash', 'password_hash', 'token', 'token_hash',
        'reschedule_token_hash', 'credentials', 'credentials_ciphertext',
        'refresh_token', 'access_token'
    ];
    user_id TEXT;
    user_type TEXT;
    v_org_id UUID;
    v_sub_id UUID;
    v_resource_id TEXT;
    v_event_source TEXT := 'db_trigger';
BEGIN
    user_id := COALESCE(
        NULLIF(current_setting('app.actor_id', true), ''),
        NULLIF(current_setting('audit.user_id', true), '')
    );
    user_type := COALESCE(
        NULLIF(current_setting('app.actor_type', true), ''),
        NULLIF(current_setting('audit.user_type', true), ''),
        'system'
    );

    user_type := CASE user_type
        WHEN 'Advisor' THEN 'membership'
        WHEN 'Staff'   THEN 'membership'
        WHEN 'User'    THEN 'membership'
        WHEN 'Client'  THEN 'prospect'
        WHEN 'Agent'   THEN 'agent'
        WHEN 'System'  THEN 'system'
        ELSE user_type
    END;

    IF pg_trigger_depth() > 1 THEN
        v_event_source := 'system_cascade';
    END IF;

    IF TG_OP = 'INSERT' THEN
        new_data := to_jsonb(NEW) - v_redacted_keys;
        new_values := new_data;
        SELECT COALESCE(array_agg(k), '{}')
        INTO v_changed_fields
        FROM jsonb_object_keys(new_data) AS k;
    ELSIF TG_OP = 'UPDATE' THEN
        new_data := to_jsonb(NEW) - v_redacted_keys;
        old_data := to_jsonb(OLD) - v_redacted_keys;
        SELECT
            COALESCE(array_agg(n.key), '{}'),
            COALESCE(jsonb_object_agg(n.key, old_data -> n.key), '{}'::jsonb),
            COALESCE(jsonb_object_agg(n.key, n.value), '{}'::jsonb)
        INTO v_changed_fields, old_values, new_values
        FROM jsonb_each(new_data) AS n(key, value)
        WHERE (old_data -> n.key) IS DISTINCT FROM n.value;

        IF cardinality(v_changed_fields) = 0 THEN
            RETURN NEW;
        END IF;
    ELSIF TG_OP = 'DELETE' THEN
        old_data := to_jsonb(OLD) - v_redacted_keys;
        old_values := old_data;
        SELECT COALESCE(array_agg(k), '{}')
        INTO v_changed_fields
        FROM jsonb_object_keys(old_data) AS k;
    END IF;

    IF TG_OP IN ('INSERT', 'UPDATE') THEN
        v_resource_id := COALESCE(new_data ->> 'id', new_data ->> 'name');
        v_org_id := CASE
            WHEN TG_TABLE_NAME = 'organizations' THEN (new_data ->> 'id')::UUID
            WHEN TG_TABLE_NAME IN ('identities', 'feature_flags', 'feature_flag_overrides') THEN NULL
            ELSE COALESCE((new_data ->> 'organization_id')::UUID, current_tenant_org_id())
        END;
        v_sub_id := CASE
            WHEN TG_TABLE_NAME = 'subscriptions' THEN (new_data ->> 'id')::UUID
            ELSE (new_data ->> 'subscription_id')::UUID
        END;
    ELSE
        v_resource_id := COALESCE(old_data ->> 'id', old_data ->> 'name');
        v_org_id := CASE
            WHEN TG_TABLE_NAME = 'organizations' THEN (old_data ->> 'id')::UUID
            WHEN TG_TABLE_NAME IN ('identities', 'feature_flags', 'feature_flag_overrides') THEN NULL
            ELSE COALESCE((old_data ->> 'organization_id')::UUID, current_tenant_org_id())
        END;
        v_sub_id := CASE
            WHEN TG_TABLE_NAME = 'subscriptions' THEN (old_data ->> 'id')::UUID
            ELSE (old_data ->> 'subscription_id')::UUID
        END;
    END IF;

    INSERT INTO audit_events (
        organization_id, subscription_id, resource_type, resource_id,
        action_type, actor_id, actor_type, effective_subject_id,
        event_source, changed_fields, before_state, after_state, occurred_at
    ) VALUES (
        v_org_id, v_sub_id, TG_TABLE_NAME, v_resource_id,
        TG_OP, user_id, user_type,
        COALESCE(NULLIF(current_setting('app.effective_subject_id', true), ''), user_id),
        v_event_source, v_changed_fields, old_values, new_values, now()
    );

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_external_calendar_connections_audit_events ON external_calendar_connections;
CREATE TRIGGER trg_external_calendar_connections_audit_events
    AFTER INSERT OR UPDATE OR DELETE ON external_calendar_connections
    FOR EACH ROW EXECUTE FUNCTION audit_trigger();

DO $$
DECLARE
    t TEXT;
    audited_tables TEXT[] := ARRAY[
        'feature_flags', 'feature_flag_overrides', 'identities', 'organizations', 'memberships',
        'advisor_profiles', 'staff_profiles', 'subscriptions', 'agents',
        'clients', 'client_financial_summaries', 'client_financial_snapshots',
        'client_expenses', 'client_incomes', 'client_assets', 'client_debts',
        'client_protection_needs', 'goals', 'notes', 'folders', 'documents',
        'meeting_types', 'meetings', 'tasks', 'public_booking_links', 
        'availability_rules', 'availability_overrides', 'public_prospects', 
        'bookings', 'groups', 'group_members', 'role_definitions', 
        'role_assignments', 'agent_delegations', 'approval_requests'
    ];
BEGIN
    FOREACH t IN ARRAY audited_tables LOOP
        IF to_regclass(t) IS NOT NULL THEN
            EXECUTE format('DROP TRIGGER IF EXISTS %I ON %I', 'trg_' || t || '_audit_events', t);
            EXECUTE format(
                'CREATE TRIGGER %I
                 AFTER INSERT OR UPDATE OR DELETE ON %I
                 FOR EACH ROW EXECUTE FUNCTION audit_trigger()',
                'trg_' || t || '_audit_events', t
            );
        END IF;
    END LOOP;
END;
$$;

-- ============================================================================
-- thin tenant-isolation row-level security
-- ============================================================================
-- postgresql rls enforces a hard tenant boundary so a query missing a where
-- clause can never leak or mutate data across organizations.
--
-- usage in python middleware per request transaction:
--   set local app.current_org_id = '<uuid>';
--   or for background workers: set local app.bypass_rls = 'on';
DO $$
DECLARE
    t TEXT;
    tenant_tables TEXT[] := ARRAY[
        'memberships', 'advisor_profiles', 'staff_profiles', 'external_calendar_connections',
        'subscriptions', 'agents', 'clients', 'client_financial_summaries',
        'client_financial_snapshots', 'client_expenses', 'client_incomes',
        'client_assets', 'client_debts', 'client_protection_needs',
        'goals', 'notes', 'note_history', 'folders', 'documents',
        'meeting_types', 'meetings', 'tasks', 'public_booking_links', 'availability_rules', 
        'availability_overrides', 'public_prospects', 'bookings', 'groups', 'group_members',
        'role_definitions', 'role_assignments', 'agent_delegations', 'approval_requests',
        'authorization_projections', 'outbox_events'
    ];
BEGIN
    FOREACH t IN ARRAY tenant_tables LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY;', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY;', t);
        EXECUTE format($policy$
            CREATE POLICY tenant_isolation_fence ON %I
            FOR ALL
            USING (
                (SELECT is_rls_bypassed())
                OR organization_id = (SELECT current_tenant_org_id())
            )
            WITH CHECK (
                (SELECT is_rls_bypassed())
                OR organization_id = (SELECT current_tenant_org_id())
            );
        $policy$, t);
    END LOOP;
END;
$$;

-- Preserves FORCE RLS; migration owner MUST have SUPERUSER or BYPASSRLS
ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_events FORCE ROW LEVEL SECURITY;

REVOKE UPDATE, DELETE, TRUNCATE ON audit_events FROM PUBLIC;

-- Tenants read only their own org's logs; bypass workers see all (including NULL org platform logs)
CREATE POLICY audit_events_select_policy ON audit_events
FOR SELECT
USING (
    (SELECT is_rls_bypassed())
    OR (organization_id IS NOT NULL AND organization_id = (SELECT current_tenant_org_id()))
);

-- Application-level inserts must match the active tenant (or run with bypass_rls);
-- DB triggers bypass this policy via SECURITY DEFINER
CREATE POLICY audit_events_insert_policy ON audit_events
FOR INSERT
WITH CHECK (
    (SELECT is_rls_bypassed())
    OR (organization_id IS NOT NULL AND organization_id = (SELECT current_tenant_org_id()))
);

-- Defense-in-depth trigger: block UPDATE, DELETE, and TRUNCATE even when is_rls_bypassed() = true
CREATE OR REPLACE FUNCTION prevent_audit_mutation()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Audit records are immutable: % are prohibited', TG_OP
        USING ERRCODE = '42501';
    RETURN NULL;
END;
$$;

CREATE TRIGGER trg_audit_events_immutable_stmt
BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_events
FOR EACH STATEMENT EXECUTE FUNCTION prevent_audit_mutation();

CREATE TRIGGER trg_audit_events_immutable_row
BEFORE UPDATE OR DELETE ON audit_events
FOR EACH ROW EXECUTE FUNCTION prevent_audit_mutation();
