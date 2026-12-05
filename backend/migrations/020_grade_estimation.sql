CREATE TABLE altimeter_calibration (
    ref text PRIMARY KEY, expected_prior_cm integer NOT NULL CHECK(expected_prior_cm>=0),
    observed_cm integer NOT NULL CHECK(observed_cm>=0), right_censored boolean NOT NULL
);
CREATE TABLE detour_profiles (
    detour text PRIMARY KEY REFERENCES grade_detours(code),
    method text NOT NULL DEFAULT 'right-censored Tobit',
    fitted_sigma_cm double precision,
    checked_samples integer NOT NULL CHECK(checked_samples>=0),
    training_digest text,
    total_rise_cm integer NOT NULL CHECK(total_rise_cm>=0)
);
CREATE TABLE detour_leg_profiles (
    detour text NOT NULL REFERENCES detour_profiles(detour),
    seq smallint NOT NULL, evaluated_rise_cm integer NOT NULL CHECK(evaluated_rise_cm>=0),
    PRIMARY KEY(detour,seq), FOREIGN KEY(detour,seq) REFERENCES walking_legs(detour,seq)
);
