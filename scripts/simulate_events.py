"""
simulate_events.py — generates synthetic store events that match
the exact schema from sample_events.jsonl provided by Purplle.

Generates all 3 event types:
  1. entry / exit         (with demographics)
  2. zone_entered/exited  (shelf and display visits)
  3. queue_completed/abandoned (billing counter)

Events are posted to the API via POST /events so they go through
the full pipeline: DB write + Redis counter update.

Usage:
  python scripts/simulate_events.py              # simulate today
  python scripts/simulate_events.py --date 2026-04-10
  python scripts/simulate_events.py --events 100
"""

import asyncio
import aiohttp
import random
import argparse
import uuid
from datetime import datetime, timedelta, date

# ── Config ───────────────────────────────────────────────────────────────────
API_BASE    = "http://localhost:8000"
STORE_CODE  = "ST1008"
STORE_ID    = "ST1008"

# Realistic store traffic: low morning, peak evening
HOURLY_WEIGHTS = {
    10: 3, 11: 5, 12: 8, 13: 10, 14: 8,
    15: 10, 16: 12, 17: 14, 18: 18, 19: 15,
    20: 10, 21: 6,
}

ZONES = [
    {"zone_id": "Z01", "zone_name": "Left Shelf",       "zone_type": "SHELF",   "is_revenue_zone": "Yes", "camera_id": "CAM2"},
    {"zone_id": "Z02", "zone_name": "Center Display",   "zone_type": "DISPLAY", "is_revenue_zone": "Yes", "camera_id": "CAM3"},
    {"zone_id": "Z03", "zone_name": "Lipstick Aisle",   "zone_type": "SHELF",   "is_revenue_zone": "Yes", "camera_id": "CAM4"},
    {"zone_id": "Z04", "zone_name": "Skincare Section", "zone_type": "SHELF",   "is_revenue_zone": "Yes", "camera_id": "CAM2"},
    {"zone_id": "Z05", "zone_name": "MK Gondola 1",     "zone_type": "DISPLAY", "is_revenue_zone": "Yes", "camera_id": "CAM3"},
]

BILLING_ZONE = {
    "zone_id":   "Z_BILLING_01",
    "zone_name": "Billing Counter Queue",
    "zone_type": "BILLING",
    "camera_id": f"{STORE_ID}_CAM6",
}

AGE_BUCKETS  = ["18-24", "25-34", "35-44", "45-54", "55+"]
AGE_WEIGHTS  = [0.15, 0.40, 0.25, 0.12, 0.08]
GENDER_RATIO = {"F": 0.65, "M": 0.35}   # beauty store skews female


# ── Event generators ─────────────────────────────────────────────────────────

def make_person(person_num: int, sim_date: date) -> dict:
    """Generate a person profile."""
    gender     = random.choices(["F", "M"], weights=[65, 35])[0]
    age_bucket = random.choices(AGE_BUCKETS, weights=AGE_WEIGHTS)[0]
    age_mid    = {"18-24":21, "25-34":29, "35-44":39, "45-54":49, "55+":58}
    age_pred   = age_mid[age_bucket] + random.randint(-3, 3)
    is_staff   = person_num <= 6   # first 6 persons are staff

    # Weighted hour selection
    hours  = list(HOURLY_WEIGHTS.keys())
    wts    = list(HOURLY_WEIGHTS.values())
    hour   = random.choices(hours, weights=wts)[0]
    minute = random.randint(0, 59)
    second = random.randint(0, 59)
    entry_ts = datetime(sim_date.year, sim_date.month, sim_date.day, hour, minute, second)

    # Dwell time: staff longer, browsers shorter
    if is_staff:
        dwell_min = random.randint(240, 480)
    else:
        dwell_min = random.choices(
            [random.randint(1, 3), random.randint(4, 8), random.randint(9, 25), random.randint(26, 60)],
            weights=[20, 35, 35, 10]
        )[0]

    exit_ts   = entry_ts + timedelta(minutes=dwell_min)
    group_id  = f"G_{random.randint(1,30)}" if random.random() < 0.2 else None
    group_size= 2 if group_id else None

    return {
        "id_token":   f"ID_{60000 + person_num}",
        "gender":     gender,
        "age_pred":   age_pred,
        "age_bucket": age_bucket,
        "is_staff":   is_staff,
        "group_id":   group_id,
        "group_size": group_size,
        "entry_ts":   entry_ts,
        "exit_ts":    exit_ts,
        "dwell_min":  dwell_min,
    }


def entry_event(person: dict) -> dict:
    return {
        "event_type":      "entry",
        "id_token":        person["id_token"],
        "store_code":      STORE_CODE,
        "camera_id":       "cam1",
        "event_timestamp": person["entry_ts"].isoformat(),
        "is_staff":        person["is_staff"],
        "gender_pred":     person["gender"],
        "age_pred":        person["age_pred"],
        "age_bucket":      person["age_bucket"],
        "is_face_hidden":  random.random() < 0.05,
        "group_id":        person["group_id"],
        "group_size":      person["group_size"],
        "source":          "simulation",
    }


def exit_event(person: dict) -> dict:
    return {
        "event_type":      "exit",
        "id_token":        person["id_token"],
        "store_code":      STORE_CODE,
        "camera_id":       "cam1",
        "event_timestamp": person["exit_ts"].isoformat(),
        "is_staff":        person["is_staff"],
        "gender_pred":     person["gender"],
        "age_pred":        person["age_pred"],
        "age_bucket":      person["age_bucket"],
        "is_face_hidden":  False,
        "group_id":        person["group_id"],
        "group_size":      person["group_size"],
        "source":          "simulation",
    }


def zone_events(person: dict) -> list[dict]:
    """Generate 1-3 zone visits for a non-staff person."""
    if person["is_staff"] or person["dwell_min"] < 2:
        return []

    events     = []
    track_id   = int(person["id_token"].replace("ID_", "")) - 59900
    num_zones  = random.randint(1, min(3, len(ZONES)))
    visited    = random.sample(ZONES, num_zones)
    current_ts = person["entry_ts"] + timedelta(minutes=1)

    for zone in visited:
        zone_enter_ts = current_ts
        zone_time     = random.randint(20, 120)   # seconds in zone
        zone_exit_ts  = zone_enter_ts + timedelta(seconds=zone_time)

        events.append({
            "event_type":      "zone_entered",
            "track_id":        track_id,
            "store_id":        STORE_ID,
            "camera_id":       zone["camera_id"],
            "zone_id":         f"{STORE_ID}_{zone['zone_id']}",
            "zone_name":       zone["zone_name"],
            "zone_type":       zone["zone_type"],
            "is_revenue_zone": zone["is_revenue_zone"],
            "event_time":      zone_enter_ts.isoformat(),
            "zone_hotspot_x":  round(random.uniform(200, 650), 1),
            "zone_hotspot_y":  round(random.uniform(150, 400), 1),
            "gender":          person["gender"],
            "age":             person["age_pred"],
            "age_bucket":      person["age_bucket"],
        })
        events.append({
            "event_type":      "zone_exited",
            "track_id":        track_id,
            "store_id":        STORE_ID,
            "camera_id":       zone["camera_id"],
            "zone_id":         f"{STORE_ID}_{zone['zone_id']}",
            "zone_name":       zone["zone_name"],
            "zone_type":       zone["zone_type"],
            "is_revenue_zone": zone["is_revenue_zone"],
            "event_time":      zone_exit_ts.isoformat(),
            "zone_hotspot_x":  round(random.uniform(200, 650), 1),
            "zone_hotspot_y":  round(random.uniform(150, 400), 1),
            "gender":          person["gender"],
            "age":             person["age_pred"],
            "age_bucket":      person["age_bucket"],
        })
        current_ts = zone_exit_ts + timedelta(seconds=random.randint(10, 60))

    return events


def queue_event(person: dict, purchased: bool) -> dict | None:
    """Generate billing queue event if dwell time is long enough."""
    if person["is_staff"] or person["dwell_min"] < 5:
        return None
    if not purchased and random.random() < 0.4:
        return None   # not everyone goes to billing

    track_id     = int(person["id_token"].replace("ID_", "")) - 59900
    join_ts      = person["exit_ts"] - timedelta(minutes=random.randint(2, 8))
    wait_seconds = random.randint(5, 90)
    served_ts    = join_ts + timedelta(seconds=random.randint(5, 20))
    abandoned    = (not purchased) and (random.random() < 0.25)
    exit_ts      = join_ts + timedelta(seconds=wait_seconds + random.randint(30, 180))

    return {
        "queue_event_id":       str(uuid.uuid4()),
        "event_type":           "queue_abandoned" if abandoned else "queue_completed",
        "track_id":             track_id,
        "store_id":             STORE_ID,
        "camera_id":            f"{STORE_ID}_CAM6",
        "zone_id":              f"{STORE_ID}_{BILLING_ZONE['zone_id']}",
        "zone_name":            BILLING_ZONE["zone_name"],
        "zone_type":            BILLING_ZONE["zone_type"],
        "is_revenue_zone":      "Yes",
        "queue_join_ts":        join_ts.isoformat(),
        "queue_served_ts":      None if abandoned else served_ts.isoformat(),
        "queue_exit_ts":        exit_ts.isoformat(),
        "wait_seconds":         wait_seconds,
        "queue_position_at_join": random.randint(1, 5),
        "abandoned":            abandoned,
        "gender":               person["gender"],
        "age_bucket":           person["age_bucket"],
    }


# ── HTTP sender ───────────────────────────────────────────────────────────────

async def post_event(session: aiohttp.ClientSession, event: dict) -> bool:
    try:
        async with session.post(
            f"{API_BASE}/events",
            json=event,
            timeout=aiohttp.ClientTimeout(total=5),
        ) as resp:
            return resp.status in (200, 201)
    except Exception as e:
        print(f"  [WARN] Failed to post event: {e}")
        return False


# ── Main simulation ───────────────────────────────────────────────────────────

async def run_simulation(num_persons: int = 80, sim_date: date = None):
    if sim_date is None:
        sim_date = date.today()

    print(f"\n{'='*55}")
    print(f"  Store Intelligence — Event Simulation")
    print(f"  Store   : {STORE_ID}")
    print(f"  Date    : {sim_date}")
    print(f"  Persons : {num_persons}")
    print(f"  API     : {API_BASE}")
    print(f"{'='*55}\n")

    # Wait for API to be ready
    print("Waiting for API to be ready...")
    await asyncio.sleep(3)

    persons    = [make_person(i + 1, sim_date) for i in range(num_persons)]
    # Sort by entry time so events are posted chronologically
    persons.sort(key=lambda p: p["entry_ts"])

    # Determine who purchased (roughly match POS data: ~20 buyers)
    customers   = [p for p in persons if not p["is_staff"]]
    num_buyers  = min(20, len(customers))
    buyers      = set(p["id_token"] for p in random.sample(customers, num_buyers))

    total_posted = 0
    total_failed = 0

    async with aiohttp.ClientSession() as session:
        for i, person in enumerate(persons):
            events_to_post = []

            # 1. Entry event
            events_to_post.append(entry_event(person))

            # 2. Zone events (non-staff with enough dwell time)
            events_to_post.extend(zone_events(person))

            # 3. Queue event (if going to billing)
            purchased = person["id_token"] in buyers
            q_evt = queue_event(person, purchased)
            if q_evt:
                events_to_post.append(q_evt)

            # 4. Exit event
            events_to_post.append(exit_event(person))

            # Post all events for this person
            for evt in events_to_post:
                ok = await post_event(session, evt)
                if ok:
                    total_posted += 1
                else:
                    total_failed += 1

            # Small delay between persons (realistic event spacing)
            await asyncio.sleep(0.05)

            if (i + 1) % 10 == 0:
                print(f"  Progress: {i+1}/{num_persons} persons simulated "
                      f"({total_posted} events posted)")

    print(f"\n{'='*55}")
    print(f"  Simulation complete!")
    print(f"  Persons simulated : {num_persons}")
    print(f"  Events posted     : {total_posted}")
    print(f"  Events failed     : {total_failed}")
    print(f"  Buyers simulated  : {num_buyers}")
    print(f"\n  Check results:")
    print(f"  {API_BASE}/metrics")
    print(f"  {API_BASE}/funnel")
    print(f"  {API_BASE}/docs")
    print(f"{'='*55}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulate store events")
    parser.add_argument("--events", type=int, default=80,   help="Number of persons to simulate")
    parser.add_argument("--date",   type=str, default=None, help="Date YYYY-MM-DD (default: today)")
    args = parser.parse_args()

    sim_date = date.fromisoformat(args.date) if args.date else date.today()
    asyncio.run(run_simulation(args.events, sim_date))