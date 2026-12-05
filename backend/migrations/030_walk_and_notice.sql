CREATE TABLE closure_walks (
    ref text PRIMARY KEY, detour text NOT NULL REFERENCES detour_profiles(detour),
    observed_through smallint NOT NULL CHECK(observed_through>=1),
    barrier_clear boolean NOT NULL,
    escorted_by text NOT NULL REFERENCES users(username)
);
CREATE TABLE signed_detour_notices (
    detour text PRIMARY KEY REFERENCES detour_profiles(detour),
    notice_ref text NOT NULL UNIQUE, credited_walk text NOT NULL REFERENCES closure_walks(ref),
    total_rise_cm integer NOT NULL,
    notice_note text NOT NULL, signed_by text NOT NULL REFERENCES users(username)
);
CREATE TABLE recaptured_rises (
    walk_ref text NOT NULL REFERENCES closure_walks(ref),
    detour text NOT NULL,
    seq smallint NOT NULL,
    measured_cm integer NOT NULL CHECK(measured_cm>=450),
    PRIMARY KEY(walk_ref,seq),
    FOREIGN KEY(detour,seq) REFERENCES walking_legs(detour,seq)
);
