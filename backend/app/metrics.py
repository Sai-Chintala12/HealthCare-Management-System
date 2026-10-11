"""The one list of metrics the whole app understands."""
METRICS = {
    "heartbeat":               {"unit": "bpm",   "agg": "avg"},
    "blood_pressure_systolic": {"unit": "mmHg",  "agg": "avg"},
    "blood_pressure_diastolic": {"unit": "mmHg", "agg": "avg"},
    "temperature":             {"unit": "°F",    "agg": "avg"},
    "blood_oxygen":            {"unit": "%",     "agg": "avg"},
    "sugar_level":             {"unit": "mg/dL", "agg": "avg"},
    "steps":                   {"unit": "steps", "agg": "max"},   # cumulative per day
    "calories":                {"unit": "kcal",  "agg": "max"},   # cumulative per day
    "sleep_hours":             {"unit": "h",     "agg": "avg"},   # one record per night
}
# Entered by hand, never streamed by a device
MANUAL_METRICS = {"sugar_level"}
DEVICE_METRICS = {k for k in METRICS if k not in MANUAL_METRICS}