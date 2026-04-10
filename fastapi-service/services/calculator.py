def calculate_treadmill_metrics(
    speed_kmh: float,
    incline_pct: float,
    duration_mins: float,
    weight_kg: float = 70.0,
) -> dict:
    """
    Steps:
      stride_length_m = 0.75 (base) + 0.01 per km/h above 5
      steps = (speed_kmh * duration_mins * 1000) / (60 * stride_length_m)

    MET:
      base_met = 6.0 for 8 km/h
      adjust by speed: +0.3 per km/h above/below 8
      adjust by incline: +0.5 per 5% incline

    Calories:
      calories = MET * weight_kg * (duration_mins / 60)
    """
    stride_length_m = 0.75 + max(0, (speed_kmh - 5) * 0.01)
    steps = int((speed_kmh * duration_mins * 1000) / (60 * stride_length_m))

    base_met = 6.0
    speed_adjustment = (speed_kmh - 8.0) * 0.3
    incline_adjustment = (incline_pct / 5.0) * 0.5
    met = max(1.0, base_met + speed_adjustment + incline_adjustment)

    calories = int(met * weight_kg * (duration_mins / 60))

    return {"estimated_steps": steps, "estimated_calories": calories}
