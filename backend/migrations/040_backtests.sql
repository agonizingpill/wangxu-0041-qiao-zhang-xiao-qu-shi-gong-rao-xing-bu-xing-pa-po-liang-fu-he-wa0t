-- A backtest batch freezes, at a cutoff, every detour of one closure permit,
-- its untouched survey readings and the patrol walks that can serve as ground
-- truth.  Walks logged after the cutoff are deliberately left out so that a
-- later batch picks them up, and rescoring a frozen batch can never change its
-- sample set or its exceedance verdicts.
ALTER TABLE closure_walks ADD COLUMN recorded_at timestamptz NOT NULL DEFAULT now();

CREATE TABLE backtest_batches (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    permit text NOT NULL REFERENCES work_closures(permit),
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'scored')),
    cutoff_at timestamptz NOT NULL,
    snapshot_digest text NOT NULL,
    opened_by text NOT NULL REFERENCES users(username),
    created_at timestamptz NOT NULL DEFAULT now(),
    scored_at timestamptz,
    UNIQUE (permit, cutoff_at)
);

CREATE TABLE backtest_detours (
    batch_id bigint NOT NULL REFERENCES backtest_batches(id) ON DELETE CASCADE,
    detour text NOT NULL,
    origin text NOT NULL,
    destination text NOT NULL,
    rise_budget_cm integer NOT NULL CHECK (rise_budget_cm > 0),
    PRIMARY KEY (batch_id, detour)
);

-- The untouched field readings.  "signature" normalises the unordered junction
-- pair so the same physical slope can be recognised on another detour.
CREATE TABLE backtest_leg_observations (
    batch_id bigint NOT NULL REFERENCES backtest_batches(id) ON DELETE CASCADE,
    detour text NOT NULL,
    seq smallint NOT NULL CHECK (seq > 0),
    first_junction text NOT NULL,
    last_junction text NOT NULL,
    signature text NOT NULL,
    distance_m integer NOT NULL CHECK (distance_m > 0),
    drawing_grade_bp integer NOT NULL CHECK (drawing_grade_bp BETWEEN 0 AND 3000),
    read_rise_cm integer NOT NULL CHECK (read_rise_cm >= 0),
    right_censored boolean NOT NULL,
    PRIMARY KEY (batch_id, detour, seq),
    FOREIGN KEY (batch_id, detour) REFERENCES backtest_detours(batch_id, detour)
);
CREATE INDEX backtest_legs_by_signature ON backtest_leg_observations(batch_id, signature);

-- Every candidate patrol walk is kept, with trust_reason explaining why an
-- incomplete walk cannot be used as ground truth.
CREATE TABLE backtest_samples (
    batch_id bigint NOT NULL REFERENCES backtest_batches(id) ON DELETE CASCADE,
    detour text NOT NULL,
    walk_ref text NOT NULL UNIQUE,
    observed_through smallint NOT NULL CHECK (observed_through >= 1),
    recorded_at timestamptz NOT NULL,
    actual_rise_cm integer NOT NULL CHECK (actual_rise_cm >= 0),
    exceeded boolean NOT NULL,
    trusted boolean NOT NULL,
    trust_reason text,
    PRIMARY KEY (batch_id, walk_ref),
    FOREIGN KEY (batch_id, detour) REFERENCES backtest_detours(batch_id, detour)
);

CREATE TABLE backtest_detour_results (
    batch_id bigint NOT NULL REFERENCES backtest_batches(id) ON DELETE CASCADE,
    detour text NOT NULL,
    status text NOT NULL CHECK (status IN ('accurate', 'inaccurate', 'unverified')),
    reason_code text,
    reason text,
    rise_budget_cm integer NOT NULL CHECK (rise_budget_cm > 0),
    predicted_total_cm integer,
    predicted_exceeded boolean,
    ground_truth_exceeded boolean,
    training_rows integer NOT NULL CHECK (training_rows >= 0),
    excluded_legs integer NOT NULL CHECK (excluded_legs >= 0),
    sample_count integer NOT NULL CHECK (sample_count >= 0),
    walk_count integer NOT NULL CHECK (walk_count >= 0),
    matching_samples integer NOT NULL CHECK (matching_samples >= 0),
    PRIMARY KEY (batch_id, detour),
    FOREIGN KEY (batch_id, detour) REFERENCES backtest_detours(batch_id, detour)
);
