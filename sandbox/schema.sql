-- GTM Lab sandbox schema. Apply with:
-- psql postgresql://gtm:gtm@localhost:5432/gtm_lab -f sandbox/schema.sql

CREATE TABLE accounts (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  domain TEXT,
  industry TEXT,
  employee_count INT,
  annual_revenue BIGINT,
  country TEXT,
  state TEXT,
  tech_stack TEXT[],
  owner TEXT,
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);

-- account_id is nullable on purpose: orphan contacts are what lead-to-account matching fixes
CREATE TABLE contacts (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  account_id UUID REFERENCES accounts(id),
  first_name TEXT,
  last_name TEXT,
  email TEXT,
  title TEXT,
  seniority TEXT,
  department TEXT,
  linkedin_url TEXT,
  last_activity_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE opportunities (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  account_id UUID REFERENCES accounts(id),
  name TEXT,
  stage TEXT,
  amount NUMERIC(12,2),
  source TEXT,
  is_closed BOOLEAN DEFAULT false,
  is_won BOOLEAN DEFAULT false,
  close_date DATE,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- signup_domain is separate from accounts.domain: linking product users to CRM accounts is the PQL problem
CREATE TABLE workspaces (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  account_id UUID REFERENCES accounts(id),
  name TEXT,
  signup_domain TEXT,
  plan TEXT,
  seats INT,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE product_events (
  id BIGSERIAL PRIMARY KEY,
  workspace_id UUID REFERENCES workspaces(id),
  user_email TEXT,
  event_name TEXT NOT NULL,
  properties JSONB,
  occurred_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX idx_contacts_account ON contacts(account_id);
CREATE INDEX idx_contacts_email ON contacts(lower(email));
CREATE INDEX idx_accounts_domain ON accounts(lower(domain));
CREATE INDEX idx_opps_account ON opportunities(account_id);
CREATE INDEX idx_events_workspace_time ON product_events(workspace_id, occurred_at);
