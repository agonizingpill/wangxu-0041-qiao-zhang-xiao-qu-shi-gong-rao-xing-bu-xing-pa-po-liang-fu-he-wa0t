"""Controlled slope trials with a 450-cm altimeter export ceiling."""
def seed(conn):
    conn.execute(
        "INSERT INTO work_closures(permit,street_label,closed_from,closed_to) "
        "VALUES ('WORK-S6','Sixth Courtyard pedestrian repairs','GATE-SOUTH','HALL-LOW') ON CONFLICT DO NOTHING"
    )
    for i in range(24):
        drawing = 40+i*25
        true_cm = 35+round(drawing*1.17)+(i*23%65-32)
        conn.execute(
            "INSERT INTO altimeter_calibration(ref,expected_prior_cm,observed_cm,right_censored) "
            "VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (f"ALT-{i+1:02}",drawing,min(true_cm,450),true_cm>=450),
        )
