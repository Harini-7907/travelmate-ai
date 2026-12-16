"""Milestone 8.3.9 Scenario Staging & Verification Script.

Sets up a controlled test trip in the disposable database at http://127.0.0.1:8001
with real itinerary items, real budget calculation, and real schedule/budget conflicts.
"""

import pathlib
import sys
import httpx

BACKEND_DIR = pathlib.Path(__file__).resolve().parent.parent
DEV_DB_PATH = (BACKEND_DIR / "travelmate_dev.db").resolve()
DISP_DB_PATH = (BACKEND_DIR / ".test_runtime" / "milestone_8_3.sqlite3").resolve()

# Strict Safety Guards
assert DEV_DB_PATH.exists(), f"Dev DB not found at {DEV_DB_PATH}"
assert DISP_DB_PATH.exists(), f"Disposable DB not found at {DISP_DB_PATH}"
stat_before = DEV_DB_PATH.stat()
print(f"Safety Preflight: Protected DB size={stat_before.st_size}, mtime_ns={stat_before.st_mtime_ns}")

BASE_URL = "http://127.0.0.1:8001/api/v1"

def stage_scenario():
    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        # 1. Health check
        h_resp = client.get("/health")
        assert h_resp.status_code == 200, f"Health check failed: {h_resp.text}"
        print("✔ Health OK:", h_resp.json()["status"])

        # 2. Register or login test leader
        email = "test_leader_m839@example.com"
        password = "Password123!"
        reg_resp = client.post("/auth/register", json={
            "email": email,
            "password": password,
            "displayName": "Harini Leader",
            "budgetCeiling": 300.0,
            "dietaryTags": ["vegetarian"]
        })
        if reg_resp.status_code == 201:
            print("✔ Registered test leader")
            tokens = reg_resp.json()
        elif reg_resp.status_code == 409:
            print("Leader already exists, logging in...")
            login_resp = client.post("/auth/login", json={"email": email, "password": password})
            assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
            tokens = login_resp.json()
        else:
            raise RuntimeError(f"Registration/login failed: {reg_resp.text}")

        access_token = tokens["accessToken"]
        headers = {"Authorization": f"Bearer {access_token}"}

        # 3. Check existing trips or create Lisbon trip
        trips_resp = client.get("/trips", headers=headers)
        existing_trips = trips_resp.json().get("trips", [])
        if existing_trips:
            trip_data = existing_trips[0]
            trip_id = trip_data["tripId"]
            print(f"✔ Using Existing Trip: {trip_id} - '{trip_data.get('name')}' (Budget: {trip_data.get('totalBudget')})")
        else:
            trip_payload = {
                "name": "Lisbon Spring Getaway 2027",
                "destination": "Lisbon, Portugal",
                "startDate": "2027-05-01",
                "endDate": "2027-05-05",
                "totalBudget": 500.0,
                "notes": "Milestone 8.3.9 War Room UI Acceptance Trip"
            }
            trip_resp = client.post("/trips", json=trip_payload, headers=headers)
            assert trip_resp.status_code == 201, f"Create trip failed: {trip_resp.text}"
            trip_data = trip_resp.json()
            trip_id = trip_data["tripId"]
            print(f"✔ Created Trip: {trip_id} - '{trip_data.get('name')}' (Budget: {trip_data.get('totalBudget')})")

        # 4. Fetch and clean existing items on trip for idempotent scenario
        items_resp = client.get(f"/trips/{trip_id}/items", headers=headers)
        for old_item in items_resp.json().get("items", []):
            client.delete(f"/trips/{trip_id}/items/{old_item['itemId']}?overrideLock=true", headers=headers)

        # Fetch venues in Lisbon
        venues_resp = client.get("/destinations/Lisbon,%20Portugal/venues", headers=headers)
        assert venues_resp.status_code == 200, f"Get venues failed: {venues_resp.text}"
        venues = venues_resp.json()["venues"]
        print(f"✔ Retrieved {len(venues)} venues for Lisbon")
        assert len(venues) >= 2, "Need at least 2 venues for overlap test"
        v1 = venues[0]
        v2 = venues[1]

        # 5. Add Day 1 Item 1: 10:00 - 12:00
        item1_resp = client.post(f"/trips/{trip_id}/items", json={
            "venueId": v1["venueId"],
            "dayIndex": 0,
            "startTime": "10:00",
            "endTime": "12:00",
            "splitType": "even",
            "customCostOverride": 280.0
        }, headers=headers)
        assert item1_resp.status_code == 201, f"Add item 1 failed: {item1_resp.text}"
        item1 = item1_resp.json()
        print(f"✔ Added Item 1: {item1['itemId']} ({v1['name']}, 10:00-12:00, €280.00)")

        # 6. Add Day 1 Item 2 (Overlapping!): 11:00 - 13:00
        item2_resp = client.post(f"/trips/{trip_id}/items", json={
            "venueId": v2["venueId"],
            "dayIndex": 0,
            "startTime": "11:00",
            "endTime": "13:00",
            "splitType": "even",
            "customCostOverride": 270.0
        }, headers=headers)
        assert item2_resp.status_code == 201, f"Add item 2 failed: {item2_resp.text}"
        item2 = item2_resp.json()
        print(f"✔ Added Item 2: {item2['itemId']} ({v2['name']}, 11:00-13:00, €270.00)")

        # 7. Check Budget Summary via API
        budget_resp = client.get(f"/trips/{trip_id}/budget", headers=headers)
        assert budget_resp.status_code == 200, f"Get budget failed: {budget_resp.text}"
        budget_data = budget_resp.json()
        print(f"✔ Budget Summary API: Total={budget_data['totalBudget']}, Spent={budget_data['totalScheduledExpenditure']}, Breached={budget_data['isGroupBudgetBreached']}, Over={budget_data['groupOverBudgetAmount']}")
        assert float(budget_data["totalScheduledExpenditure"]) == 550.0, "Total expenditure should be 550.0"
        assert budget_data["isGroupBudgetBreached"] is True, "Should be breached"
        assert float(budget_data["groupOverBudgetAmount"]) == 50.0, "Over budget by 50.0"

        # 8. Check Conflicts via API
        conflicts_resp = client.get(f"/trips/{trip_id}/conflicts", headers=headers)
        assert conflicts_resp.status_code == 200, f"Get conflicts failed: {conflicts_resp.text}"
        conflicts_data = conflicts_resp.json()
        print(f"✔ Conflicts API: Active={conflicts_data['activeConflictCount']}")
        for c in conflicts_data["activeConflicts"]:
            print(f"   - [{c['conflictType']}] {c['message']}")

        print(f"\nScenario Staging Complete! Trip ID: {trip_id}")
        print(f"Credentials: Email={email}, Password={password}")

if __name__ == "__main__":
    stage_scenario()
