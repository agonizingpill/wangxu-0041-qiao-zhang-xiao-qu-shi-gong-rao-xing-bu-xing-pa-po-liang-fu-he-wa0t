CREATE TABLE work_closures (
    permit text PRIMARY KEY, street_label text NOT NULL,
    closed_from text NOT NULL, closed_to text NOT NULL, CHECK(closed_from<>closed_to)
);
CREATE TABLE grade_detours (
    code text PRIMARY KEY, permit text NOT NULL REFERENCES work_closures(permit),
    origin text NOT NULL, destination text NOT NULL,
    rise_budget_cm integer NOT NULL CHECK(rise_budget_cm>0),
    phase text NOT NULL DEFAULT 'mapping' CHECK(phase IN ('mapping','scoring','scored','announced')),
    CHECK(origin<>destination)
);
CREATE TABLE walking_legs (
    detour text NOT NULL REFERENCES grade_detours(code), seq smallint NOT NULL CHECK(seq>0),
    first_junction text NOT NULL, last_junction text NOT NULL,
    distance_m integer NOT NULL CHECK(distance_m>0),
    drawing_grade_bp integer NOT NULL CHECK(drawing_grade_bp BETWEEN 0 AND 3000),
    read_rise_cm integer NOT NULL CHECK(read_rise_cm>=0),
    right_censored boolean NOT NULL,
    PRIMARY KEY(detour,seq), CHECK(first_junction<>last_junction)
);
