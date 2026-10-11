"""Live wearable simulator.

Finds every connected demo device, creates 30 days of history once, then streams
new readings every TICK seconds. A real ring would send the same JSON to
POST /api/devices/ingest with its own X-Device-Key."""
import math
import os
import random
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

API = os.environ.get("API_URL", "http://backend:5000/api")
SECRET = os.environ["SIMULATOR_SECRET"]
TZ = ZoneInfo(os.environ.get("APP_TZ", "America/New_York"))
TICK = int(os.environ.get("TICK_SECONDS", "10"))
BACKFILL_DAYS = 30


def activity(t):
    """0 = asleep, up to 1 = very active. Peaks: morning, lunch, evening."""
    h = t.hour + t.minute / 60
    if h < 6.5 or h >= 23:
        return 0.0
    bumps = (0.6 * math.exp(-((h - 8) ** 2) / 1.0)
             + 0.4 * math.exp(-((h - 12.5) ** 2) / 1.5)
             + 0.7 * math.exp(-((h - 18) ** 2) / 1.5))
    return min(1.0, 0.25 + bumps)


def to_local(iso):
    return datetime.fromisoformat(iso).astimezone(TZ) if iso else None


def item(metric, value, t):
    return {"metric_type": metric, "value": value,
            "recorded_at": t.astimezone(timezone.utc).isoformat()}


class Person:
    def __init__(self, key, state):
        rng = random.Random(key)  # same device always gets the same personality
        self.rest_hr = rng.randint(54, 70)
        self.sys_base = rng.randint(108, 124)
        self.dia_base = rng.randint(68, 80)
        self.sugar_base = rng.randint(88, 102)
        self.sleep_avg = rng.uniform(6.3, 7.7)
        self.hr = float(self.rest_hr)
        self.day, self.steps, self.calories, self.sleep_day = None, 0.0, 0.0, None

        today = datetime.now(TZ).date()
        s, c, sl = to_local(state.get("last_steps_at")), to_local(state.get("last_calories_at")), to_local(state.get("last_sleep_at"))
        if s and s.date() == today and state.get("last_steps") is not None:
            self.day, self.steps = today, state["last_steps"]
        if c and c.date() == today and state.get("last_calories") is not None:
            self.calories = state["last_calories"]
        if sl and sl.date() == today:
            self.sleep_day = today

    def step(self, t, seconds):
        """Advance the simulated body by `seconds` and return all current values."""
        if t.date() != self.day:
            self.day, self.steps, self.calories = t.date(), 0.0, 0.0
        h = t.hour + t.minute / 60
        act = activity(t)

        alpha = 1 - math.exp(-seconds / 30)
        self.hr += (self.rest_hr + 38 * act - self.hr) * alpha + random.gauss(0, 1.2)
        self.hr = min(max(self.hr, 42), 185)

        d_steps = max(0.0, random.gauss(act * 5, 1.5)) * seconds / 10 if act > 0.05 else 0.0
        self.steps += d_steps
        self.calories += 1.1 * seconds / 60 + d_steps * 0.04

        return {
            "heartbeat": round(self.hr),
            "blood_pressure_systolic": round(self.sys_base + 10 * act + random.gauss(0, 2), 1),
            "blood_pressure_diastolic": round(self.dia_base + 5 * act + random.gauss(0, 1.5), 1),
            "temperature": round(97.9 + 0.5 * math.sin((h - 10) / 24 * 2 * math.pi) + random.gauss(0, 0.1), 1),
            "blood_oxygen": round(min(100, max(94, random.gauss(97.5, 0.6)))),
            "steps": round(self.steps),
            "calories": round(self.calories),
        }

    def sleep_value(self):
        return round(max(4.0, min(10.0, random.gauss(self.sleep_avg, 0.7))), 2)

    def live_batch(self, now, n):
        v = self.step(now, TICK)
        out = [item("heartbeat", v["heartbeat"], now)]
        if n % 3 == 0:
            out += [item(k, v[k], now) for k in ("temperature", "blood_oxygen", "steps", "calories")]
        if n % 6 == 0:
            out += [item(k, v[k], now) for k in ("blood_pressure_systolic", "blood_pressure_diastolic")]
        if now.hour >= 7 and self.sleep_day != now.date():
            out.append(item("sleep_hours", self.sleep_value(), now))
            self.sleep_day = now.date()
        return out


def send(key, items):
    for i in range(0, len(items), 2000):
        r = requests.post(f"{API}/devices/ingest", json=items[i:i + 2000],
                          headers={"X-Device-Key": key}, timeout=60)
        if r.status_code >= 300:
            print("ingest failed:", r.status_code, r.text[:200], flush=True)


def backfill(person, key):
    print("Creating 30 days of history for a new device...", flush=True)
    now = datetime.now(TZ)
    t = (now - timedelta(days=BACKFILL_DAYS)).replace(minute=0, second=0, microsecond=0)
    batch = []
    while t <= now:
        v = person.step(t, 3600)
        batch += [item(k, v[k], t) for k in v]
        if t.hour == 7:
            batch.append(item("sleep_hours", person.sleep_value(), t))
            person.sleep_day = t.date()
        t += timedelta(hours=1)
    send(key, batch)


def main():
    people, tick, known = {}, 0, -1
    print(f"Simulator started (tick {TICK}s, timezone {TZ})", flush=True)
    while True:
        started = time.time()
        try:
            r = requests.get(f"{API}/devices/internal/active",
                             headers={"X-Simulator-Secret": SECRET}, timeout=10)
            r.raise_for_status()
            devices = r.json()
        except Exception as e:
            print("Waiting for backend:", e, flush=True)
            time.sleep(5)
            continue

        if len(devices) != known:
            known = len(devices)
            print(f"Simulating {known} device(s)", flush=True)

        keys = {d["device_key"] for d in devices}
        for gone in set(people) - keys:
            del people[gone]

        now = datetime.now(TZ)
        for d in devices:
            key = d["device_key"]
            if key not in people:
                people[key] = Person(key, d)
                if not d["has_history"]:
                    backfill(people[key], key)
            send(key, people[key].live_batch(now, tick))

        tick += 1
        time.sleep(max(1, TICK - (time.time() - started)))


if __name__ == "__main__":
    main()