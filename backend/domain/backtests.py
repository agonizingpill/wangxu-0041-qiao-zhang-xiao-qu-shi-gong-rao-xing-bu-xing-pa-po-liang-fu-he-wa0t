"""Backtest whether a censored-slope estimate can call an entire detour over budget.

A batch freezes, at a cutoff, every detour of one closure permit together with
its raw survey legs and the patrol walks eligible as ground truth.  Scoring
re-reads only those frozen rows, so a late walk cannot slip into an older batch
and rescoring always yields the same samples and the same exceedance verdicts.

For each detour a fresh model is fitted on the raw readings of *other* detours
under the same permit.  Legs whose junction pair is the same as one of the
detour being validated are dropped from that fit: a slope must never be used
both to fit and to judge the same model, however many detours it crosses.
"""
from hashlib import sha256
import json

from core.errors import DomainError
from domain import closures, tobit_grade


def leg_signature(first_junction, last_junction):
    """Order-independent junction pair: the same ramp walked either way."""
    return "|".join(sorted((first_junction, last_junction)))


MIN_TRAINING_ROWS = 12
MIN_CENSORED_ROWS = 2
MIN_COMPLETE_ROWS = 6


# ---------------------------------------------------------------- opening a batch

def open_batch(conn, data, actor):
    permit = closures.permit(conn, data.permit)
    now = conn.execute("SELECT now() AS now").fetchone()["now"]
    cutoff = data.cutoff_at if data.cutoff_at is not None else now
    if cutoff.tzinfo is None:
        raise DomainError(422, "Batch cutoff must carry a timezone")
    if cutoff > now:
        raise DomainError(422, "Batch cutoff cannot be in the future")
    if conn.execute(
        "SELECT 1 FROM backtest_batches WHERE permit=%s AND cutoff_at=%s",
        (permit["permit"], cutoff),
    ).fetchone():
        raise DomainError(409, "A backtest batch already exists for this permit and cutoff")

    detours = conn.execute(
        "SELECT * FROM grade_detours WHERE permit=%s ORDER BY code", (permit["permit"],)
    ).fetchall()
    if not detours:
        raise DomainError(409, "No detours are registered under this closure permit")

    batch = conn.execute(
        "INSERT INTO backtest_batches(permit,cutoff_at,snapshot_digest,opened_by) "
        "VALUES (%s,%s,%s,%s) RETURNING *",
        (permit["permit"], cutoff, "-", actor),
    ).fetchone()
    batch_id = batch["id"]

    frozen_legs = {}
    frozen_walks = []
    for detour in detours:
        conn.execute(
            "INSERT INTO backtest_detours(batch_id,detour,origin,destination,rise_budget_cm) "
            "VALUES (%s,%s,%s,%s,%s)",
            (batch_id, detour["code"], detour["origin"], detour["destination"], detour["rise_budget_cm"]),
        )
        legs = conn.execute(
            "SELECT * FROM walking_legs WHERE detour=%s ORDER BY seq", (detour["code"],)
        ).fetchall()
        frozen_legs[detour["code"]] = legs
        for leg in legs:
            conn.execute(
                "INSERT INTO backtest_leg_observations(batch_id,detour,seq,first_junction,last_junction,"
                "signature,distance_m,drawing_grade_bp,read_rise_cm,right_censored) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (batch_id, detour["code"], leg["seq"], leg["first_junction"], leg["last_junction"],
                 leg_signature(leg["first_junction"], leg["last_junction"]),
                 leg["distance_m"], leg["drawing_grade_bp"], leg["read_rise_cm"], leg["right_censored"]),
            )
        walks = conn.execute(
            "SELECT w.* FROM closure_walks w WHERE w.detour=%s AND w.recorded_at<=%s "
            "AND NOT EXISTS (SELECT 1 FROM backtest_samples s WHERE s.walk_ref=w.ref) "
            "ORDER BY w.recorded_at,w.ref",
            (detour["code"], cutoff),
        ).fetchall()
        for walk in walks:
            sample = _freeze_sample(conn, batch_id, detour, legs, walk)
            frozen_walks.append(sample)

    digest = _snapshot_digest(detours, frozen_legs, frozen_walks)
    conn.execute("UPDATE backtest_batches SET snapshot_digest=%s WHERE id=%s", (digest, batch_id))
    score(conn, batch_id)
    return conn.execute("SELECT * FROM backtest_batches WHERE id=%s", (batch_id,)).fetchone()


def _freeze_sample(conn, batch_id, detour, legs, walk):
    recaptured = {
        row["seq"]: row["measured_cm"] for row in conn.execute(
            "SELECT seq,measured_cm FROM recaptured_rises WHERE walk_ref=%s", (walk["ref"],)
        ).fetchall()
    }
    clipped = [leg["seq"] for leg in legs if leg["right_censored"]]
    partial = walk["observed_through"] < len(legs)
    missing = [seq for seq in clipped if seq not in recaptured]
    trusted = bool(walk["barrier_clear"]) and not partial and not missing
    if partial:
        trust_reason = "The walk stopped before covering every detour leg"
    elif not walk["barrier_clear"]:
        trust_reason = "The walk did not clear the closed edge"
    elif missing:
        trust_reason = "Clipped readings were not replaced with long-range measurements"
    else:
        trust_reason = None

    actual = 0
    for leg in legs:
        if leg["right_censored"]:
            actual += recaptured.get(leg["seq"], leg["read_rise_cm"])
        else:
            actual += leg["read_rise_cm"]
    exceeded = actual > detour["rise_budget_cm"]
    row = conn.execute(
        "INSERT INTO backtest_samples(batch_id,detour,walk_ref,observed_through,recorded_at,"
        "actual_rise_cm,exceeded,trusted,trust_reason) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (batch_id, detour["code"], walk["ref"], walk["observed_through"], walk["recorded_at"],
         actual, exceeded, trusted, trust_reason),
    ).fetchone()
    return {key: row[key] for key in
            ("detour", "walk_ref", "observed_through", "recorded_at", "actual_rise_cm", "exceeded",
             "trusted", "trust_reason")}


def _snapshot_digest(detours, legs, walks):
    frozen = []
    for detour in sorted(detours, key=lambda d: d["code"]):
        frozen.append(["detour", detour["code"], detour["origin"], detour["destination"],
                       detour["rise_budget_cm"]])
        for leg in legs[detour["code"]]:
            frozen.append(["leg", detour["code"], leg["seq"], leg["first_junction"], leg["last_junction"],
                           leg["distance_m"], leg["drawing_grade_bp"], leg["read_rise_cm"],
                           leg["right_censored"]])
    for walk in sorted(walks, key=lambda w: (w["detour"], w["walk_ref"])):
        frozen.append(["walk", walk["detour"], walk["walk_ref"], walk["observed_through"],
                       str(walk["recorded_at"]), walk["actual_rise_cm"], walk["exceeded"],
                       walk["trusted"], walk["trust_reason"]])
    return sha256(json.dumps(frozen, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


# ---------------------------------------------------------------- scoring a batch

def score(conn, batch_id):
    """(Re)score a frozen batch.  Only frozen rows are read, so reruns agree."""
    batch = conn.execute(
        "SELECT * FROM backtest_batches WHERE id=%s FOR UPDATE", (batch_id,)
    ).fetchone()
    if batch is None:
        raise DomainError(404, "Backtest batch is not registered")

    detours = conn.execute(
        "SELECT * FROM backtest_detours WHERE batch_id=%s ORDER BY detour", (batch_id,)
    ).fetchall()
    legs = conn.execute(
        "SELECT * FROM backtest_leg_observations WHERE batch_id=%s ORDER BY detour,seq", (batch_id,)
    ).fetchall()
    samples = conn.execute(
        "SELECT * FROM backtest_samples WHERE batch_id=%s ORDER BY detour,walk_ref", (batch_id,)
    ).fetchall()
    by_detour_legs = {d["detour"]: [leg for leg in legs if leg["detour"] == d["detour"]] for d in detours}
    by_detour_samples = {d["detour"]: [s for s in samples if s["detour"] == d["detour"]] for d in detours}

    conn.execute("DELETE FROM backtest_detour_results WHERE batch_id=%s", (batch_id,))
    for detour in detours:
        result = evaluate(
            detour,
            by_detour_legs[detour["detour"]],
            [leg for leg in legs if leg["detour"] != detour["detour"]],
            by_detour_samples[detour["detour"]],
        )
        conn.execute(
            "INSERT INTO backtest_detour_results(batch_id,detour,status,reason_code,reason,rise_budget_cm,"
            "predicted_total_cm,predicted_exceeded,ground_truth_exceeded,training_rows,excluded_legs,"
            "sample_count,walk_count,matching_samples) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (batch_id, detour["detour"], result["status"], result["reason_code"], result["reason"],
             result["rise_budget_cm"], result["predicted_total_cm"], result["predicted_exceeded"],
             result["ground_truth_exceeded"], result["training_rows"], result["excluded_legs"],
             result["sample_count"], result["walk_count"], result["matching_samples"]),
        )
    conn.execute(
        "UPDATE backtest_batches SET status='scored', scored_at=COALESCE(scored_at,now()) WHERE id=%s",
        (batch_id,),
    )
    return conn.execute("SELECT * FROM backtest_batches WHERE id=%s", (batch_id,)).fetchone()


def evaluate(detour, legs, peer_legs, samples):
    """Pure verdict for one detour from frozen rows.

    ``peer_legs`` are raw observations of the other detours in the batch; any
    whose signature equals a leg of ``detour`` are barred from the fit.
    """
    budget = detour["rise_budget_cm"]
    trusted = [s for s in samples if s["trusted"]]
    result = {
        "status": "unverified", "reason_code": None, "reason": None,
        "rise_budget_cm": budget, "predicted_total_cm": None, "predicted_exceeded": None,
        "ground_truth_exceeded": None, "training_rows": 0, "excluded_legs": 0,
        "sample_count": len(trusted), "walk_count": len(samples), "matching_samples": 0,
    }

    def unverified(code, reason):
        result["status"] = "unverified"
        result["reason_code"] = code
        result["reason"] = reason
        return result

    if not legs:
        return unverified("no_survey_legs", "The detour has not been surveyed in connected legs")
    if legs[0]["first_junction"] != detour["origin"] or legs[-1]["last_junction"] != detour["destination"]:
        return unverified("route_incomplete", "The surveyed legs do not trace the detour from origin to destination")

    if trusted:
        verdicts = {s["exceeded"] for s in trusted}
        if len(verdicts) > 1:
            totals = sorted(s["actual_rise_cm"] for s in trusted)
            return unverified(
                "ground_truth_conflict",
                f"Trusted walks disagree on the climb budget ({totals[0]}..{totals[-1]} cm against {budget} cm)",
            )
        result["ground_truth_exceeded"] = next(iter(verdicts))
    else:
        if samples:
            return unverified(
                "no_trusted_walk",
                "No patrol walk covered every leg with long-range readings for all clipped segments",
            )
        return unverified("no_trusted_walk", "No patrol walk is recorded for this detour")

    signatures = {leg_signature(leg["first_junction"], leg["last_junction"]) for leg in legs}
    training = [leg for leg in peer_legs if leg["signature"] not in signatures]
    result["excluded_legs"] = len(peer_legs) - len(training)
    result["training_rows"] = len(training)

    if any(leg["right_censored"] for leg in legs):
        censored = sum(1 for leg in training if leg["right_censored"])
        complete = sum(1 for leg in training if not leg["right_censored"])
        if len(training) < MIN_TRAINING_ROWS or censored < MIN_CENSORED_ROWS or complete < MIN_COMPLETE_ROWS:
            return unverified(
                "insufficient_training_samples",
                f"Only {len(training)} usable survey legs remain after excluding overlapping slopes "
                f"({censored} clipped, {complete} complete; need {MIN_TRAINING_ROWS}, "
                f"{MIN_CENSORED_ROWS} and {MIN_COMPLETE_ROWS})",
            )
        rows = [_training_row(leg) for leg in training]
        try:
            model = tobit_grade.fit(rows)
        except DomainError:
            return unverified("fit_failed", "The clipped survey readings did not converge to a usable fit")
        predicted = sum(
            tobit_grade.censored_rise(
                model, leg["distance_m"] * leg["drawing_grade_bp"] / 100, leg["distance_m"] * 30
            ) if leg["right_censored"] else leg["read_rise_cm"]
            for leg in legs
        )
    else:
        predicted = sum(leg["read_rise_cm"] for leg in legs)

    result["predicted_total_cm"] = predicted
    result["predicted_exceeded"] = predicted > budget
    if result["predicted_exceeded"] == result["ground_truth_exceeded"]:
        result["status"] = "accurate"
        result["matching_samples"] = len(trusted)
    else:
        result["status"] = "inaccurate"
        result["matching_samples"] = 0
    return result


def _training_row(leg):
    return {
        "expected_prior_cm": leg["distance_m"] * leg["drawing_grade_bp"] / 100,
        "observed_cm": leg["read_rise_cm"],
        "right_censored": leg["right_censored"],
    }


# ---------------------------------------------------------------- reading results

def batch_row(conn, batch_id):
    row = conn.execute("SELECT * FROM backtest_batches WHERE id=%s", (batch_id,)).fetchone()
    if row is None:
        raise DomainError(404, "Backtest batch is not registered")
    return row


def results(conn, batch_id):
    return conn.execute(
        "SELECT * FROM backtest_detour_results WHERE batch_id=%s ORDER BY detour", (batch_id,)
    ).fetchall()


def samples(conn, batch_id, detour=None):
    if detour is None:
        return conn.execute(
            "SELECT * FROM backtest_samples WHERE batch_id=%s ORDER BY detour,walk_ref", (batch_id,)
        ).fetchall()
    return conn.execute(
        "SELECT * FROM backtest_samples WHERE batch_id=%s AND detour=%s ORDER BY walk_ref",
        (batch_id, detour),
    ).fetchall()


def summary(conn, batch_id):
    batch = batch_row(conn, batch_id)
    rows = results(conn, batch_id)
    counts = {"accurate": 0, "inaccurate": 0, "unverified": 0}
    for row in rows:
        counts[row["status"]] += 1
    judged = counts["accurate"] + counts["inaccurate"]
    return {
        "batch": batch,
        "aggregate": {
            "detours": len(rows),
            "accurate": counts["accurate"],
            "inaccurate": counts["inaccurate"],
            "unverified": counts["unverified"],
            "accuracy": counts["accurate"] / judged if judged else None,
        },
        "detours": rows,
    }
