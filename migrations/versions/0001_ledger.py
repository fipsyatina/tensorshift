"""One private workspace and its USD nanodollar accounting journal."""

from alembic import op

revision = "0001_ledger"
down_revision = None


def upgrade() -> None:
    op.execute("""
        REVOKE CREATE ON SCHEMA public FROM PUBLIC;
        GRANT USAGE ON SCHEMA public TO ts_app;

        CREATE TABLE requests (
            request_id uuid PRIMARY KEY,
            key_hmac bytea UNIQUE NOT NULL CHECK(octet_length(key_hmac)=32),
            payload_hmac bytea NOT NULL CHECK(octet_length(payload_hmac)=32),
            task text NOT NULL CHECK(task IN ('chat','extract_order')),
            privacy text NOT NULL CHECK(privacy IN ('local_only','allowed')),
            strategy varchar(48) NOT NULL,
            policy_version varchar(100) NOT NULL,
            price_version varchar(100) NOT NULL,
            dataset_version varchar(100),
            validator_version varchar(100),
            cap_nusd bigint NOT NULL CHECK(cap_nusd>=0),
            snapshot jsonb NOT NULL,
            result jsonb,
            status varchar(48) NOT NULL DEFAULT 'active',
            outcome text CHECK(outcome IN ('pass','fail')),
            created_at timestamptz NOT NULL DEFAULT now(),
            deadline_at timestamptz NOT NULL,
            finished_at timestamptz,
            elapsed_ms integer CHECK(elapsed_ms>=0),
            CHECK((status='active')=(finished_at IS NULL)),
            CHECK(outcome IS NULL OR status='succeeded')
        );
        CREATE INDEX requests_created ON requests(created_at,request_id);
        CREATE INDEX requests_pending ON requests(deadline_at) WHERE finished_at IS NULL;

        CREATE TABLE budgets (
            budget_day date PRIMARY KEY,
            cap_nusd bigint NOT NULL CHECK(cap_nusd>=0),
            held_nusd bigint NOT NULL DEFAULT 0 CHECK(held_nusd>=0),
            spent_nusd bigint NOT NULL DEFAULT 0 CHECK(spent_nusd>=0),
            blocked boolean NOT NULL DEFAULT false,
            CHECK(blocked OR spent_nusd::numeric + held_nusd <= cap_nusd)
        );

        CREATE TABLE attempts (
            attempt_id uuid PRIMARY KEY,
            request_id uuid NOT NULL REFERENCES requests,
            ordinal smallint NOT NULL CHECK(ordinal IN (1,2)),
            backend varchar(100) NOT NULL,
            external boolean NOT NULL,
            model_revision varchar(150),
            selection_reason varchar(60) NOT NULL,
            snapshot jsonb NOT NULL,
            reason varchar(60),
            state text NOT NULL CHECK(state IN ('reserved','dispatching','unknown','resolved')),
            schema_ok boolean,
            budget_day date NOT NULL REFERENCES budgets,
            reserved_nusd bigint NOT NULL CHECK(reserved_nusd>=0),
            cost_nusd bigint CHECK(cost_nusd>=0),
            usage_source varchar(48),
            prompt_tokens integer CHECK(prompt_tokens>=0),
            completion_tokens integer CHECK(completion_tokens>=0),
            reserved_at timestamptz NOT NULL DEFAULT now(),
            dispatched_at timestamptz,
            completed_at timestamptz,
            elapsed_ms integer CHECK(elapsed_ms>=0),
            ttft_ms integer CHECK(ttft_ms>=0),
            delivered boolean NOT NULL DEFAULT false,
            output_at timestamptz,
            UNIQUE(request_id,ordinal),
            UNIQUE(request_id,backend),
            CHECK((state='resolved')=(cost_nusd IS NOT NULL)),
            CHECK(delivered=(output_at IS NOT NULL)),
            CHECK(NOT delivered OR (dispatched_at IS NOT NULL AND schema_ok IS DISTINCT FROM false))
        );
        CREATE UNIQUE INDEX attempts_delivered ON attempts(request_id) WHERE delivered;
        CREATE INDEX attempts_day_state ON attempts(budget_day,state);

        CREATE TABLE settlements (
            attempt_id uuid PRIMARY KEY REFERENCES attempts,
            cost_nusd bigint NOT NULL CHECK(cost_nusd>=0),
            source varchar(48) NOT NULL,
            resolution varchar(60) NOT NULL,
            recorded_at timestamptz NOT NULL DEFAULT now()
        );

        GRANT SELECT, INSERT ON requests, attempts, budgets, settlements TO ts_app;
        GRANT UPDATE(status, outcome, finished_at, result, elapsed_ms) ON requests TO ts_app;
        GRANT UPDATE(state, reason, schema_ok, cost_nusd, usage_source, prompt_tokens,
                     completion_tokens, dispatched_at, completed_at, elapsed_ms, ttft_ms,
                     delivered, output_at) ON attempts TO ts_app;
        GRANT UPDATE(held_nusd, spent_nusd, blocked) ON budgets TO ts_app;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE settlements, attempts, budgets, requests")
