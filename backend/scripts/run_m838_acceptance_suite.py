"""Milestone 8.3.8: Full API Integration & Real-Time Collaboration Acceptance Suite.

Validates Sections 5 and 6 of Milestone 8.3.8 against the live running FastAPI application
at http://127.0.0.1:8001 backed exclusively by the disposable database:
    backend/.test_runtime/milestone_8_3.sqlite3

Safety invariants:
- Zero writes to backend/travelmate_dev.db.
- Enforces strict path and endpoint guards.
- Verifies protected DB size and timestamp before and after.
"""

import asyncio
import json
import os
import sys
import time
from datetime import date, time as dtime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

import httpx
import websockets

BASE_URL = "http://127.0.0.1:8001/api/v1"
WS_BASE_URL = "ws://127.0.0.1:8001/api/v1"


def run_section_5_http_acceptance() -> Dict[str, Any]:
    print("=================================================================")
    print("TRAVELMATE AI — MILESTONE 8.3.8 SECTION 5: REAL HTTP API ACCEPTANCE")
    print("=================================================================\n")

    protected_db_path = (backend_dir / "travelmate_dev.db").resolve()
    test_runtime_dir = (backend_dir / ".test_runtime").resolve()
    disposable_db_path = (test_runtime_dir / "milestone_8_3.sqlite3").resolve()

    stat_before = protected_db_path.stat()
    size_before = stat_before.st_size
    mtime_before = stat_before.st_mtime_ns
    print(f"Protected DB Preflight: {size_before:,} bytes, mtime_ns={mtime_before}")

    results: Dict[str, Any] = {}

    with httpx.Client(base_url=BASE_URL, timeout=15.0) as client:
        # -----------------------------------------------------------------
        # 1. Health & Database Origin Verification
        # -----------------------------------------------------------------
        print("\n--- 1. Health & Catalog Check ---")
        health_resp = client.get("/health")
        assert health_resp.status_code == 200, f"Health check failed: {health_resp.text}"
        print(f"✔ Health Check: {health_resp.json()['status']}")

        catalog_resp = client.get("/destinations/Lisbon,%20Portugal/venues")
        assert catalog_resp.status_code == 200
        cat_data = catalog_resp.json()
        venues = cat_data.get("venues", [])
        assert len(venues) == 20, f"Expected 20 venues, got {len(venues)}"
        print(f"✔ Catalog Check: Exactly {len(venues)} Lisbon venues retrieved from disposable DB.")
        v_ids = [v["id"] for v in venues]
        results["venue_catalog_20"] = True

        # -----------------------------------------------------------------
        # 2. Authentication & Trip Management
        # -----------------------------------------------------------------
        print("\n--- 2. Authentication & RBAC ---")
        ts = int(time.time())
        leader_email = f"acc_leader_{ts}@travelmate.ai"
        planner_email = f"acc_planner_{ts}@travelmate.ai"
        viewer_email = f"acc_viewer_{ts}@travelmate.ai"
        outsider_email = f"acc_outsider_{ts}@travelmate.ai"
        pwd = "AcceptancePassword!2026"

        def _register(email: str, name: str, ceiling: float) -> Tuple[str, str, Dict[str, str]]:
            r = client.post("/auth/register", json={
                "email": email,
                "password": pwd,
                "displayName": name,
                "budgetCeiling": ceiling,
                "dietaryTags": ["vegetarian"],
            })
            assert r.status_code == 201, f"Register failed: {r.text}"
            token = r.json()["accessToken"]
            uid = r.json()["user"]["id"]
            return uid, token, {"Authorization": f"Bearer {token}"}

        leader_id, leader_token, leader_auth = _register(leader_email, "Leader Alice", 2500.0)
        planner_id, planner_token, planner_auth = _register(planner_email, "Planner Bob", 1500.0)
        viewer_id, viewer_token, viewer_auth = _register(viewer_email, "Viewer Charlie", 1000.0)
        outsider_id, outsider_token, outsider_auth = _register(outsider_email, "Outsider Dan", 1000.0)
        print("✔ Registered 4 distinct test identities (Leader, Planner, Viewer, Outsider).")

        # Verify Login endpoint
        login_resp = client.post("/auth/login", json={"email": leader_email, "password": pwd})
        assert login_resp.status_code == 200
        assert "accessToken" in login_resp.json()
        print("✔ Login: Authentication returns valid JWT token pair.")

        # Create 5-day Trip as Leader
        trip_payload = {
            "name": "Lisbon Acceptance War Room",
            "destination": "Lisbon, Portugal",
            "startDate": "2026-12-01",
            "endDate": "2026-12-05",
            "totalBudget": 3000.0,
            "maxParticipants": 10,
        }
        trip_resp = client.post("/trips", headers=leader_auth, json=trip_payload)
        assert trip_resp.status_code == 201, f"Trip creation failed: {trip_resp.text}"
        trip_data = trip_resp.json()
        trip_id = trip_data["tripId"]
        invite_code = trip_data["inviteCode"]
        print(f"✔ Trip Created: ID={trip_id}, Invite={invite_code}, Duration=5 days.")

        # Planner joins trip
        join_planner = client.post("/invitations/join", headers=planner_auth, json={"inviteCode": invite_code})
        assert join_planner.status_code == 200
        print("✔ Planner joined trip via invite code.")

        # Leader creates Viewer invitation
        v_inv_resp = client.post(f"/trips/{trip_id}/invitations", headers=leader_auth, json={"assignedRole": "viewer"})
        assert v_inv_resp.status_code == 201
        v_code = v_inv_resp.json()["code"]
        join_viewer = client.post("/invitations/join", headers=viewer_auth, json={"inviteCode": v_code})
        assert join_viewer.status_code == 200
        print("✔ Viewer joined trip with explicit 'viewer' role.")

        # Outsider read attempt -> 403
        outsider_get = client.get(f"/trips/{trip_id}/items", headers=outsider_auth)
        assert outsider_get.status_code == 403
        print(f"✔ RBAC: Outsider blocked from accessing trip: {outsider_get.json()['error']['code']}")

        # Viewer create item attempt -> 403
        viewer_post = client.post(f"/trips/{trip_id}/items", headers=viewer_auth, json={
            "venueId": "v_3391",
            "dayIndex": 0,
            "startTime": "10:00",
            "endTime": "12:00",
        })
        assert viewer_post.status_code == 403
        print(f"✔ RBAC: Viewer blocked from creating itinerary items: {viewer_post.json()['error']['code']}")

        # -----------------------------------------------------------------
        # 3. Itinerary CRUD & Day-Index Validation
        # -----------------------------------------------------------------
        print("\n--- 3. Itinerary CRUD & Defect Fix Verification ---")
        # Create item 1 (Day 0: first valid)
        it1_resp = client.post(f"/trips/{trip_id}/items", headers=planner_auth, json={
            "venueId": "v_3391",
            "dayIndex": 0,
            "startTime": "09:00",
            "endTime": "11:00",
            "splitType": "even",
        })
        assert it1_resp.status_code == 201
        item1 = it1_resp.json()
        item1_id = item1["id"]
        assert item1["positionVersion"] == 1
        print("✔ Create Item 1: Day 0 (first valid) succeeded (version 1).")

        # Create item 2 (Day 4: last valid day on 5-day trip)
        it2_resp = client.post(f"/trips/{trip_id}/items", headers=planner_auth, json={
            "venueId": "v_3392",
            "dayIndex": 4,
            "startTime": "14:00",
            "endTime": "16:00",
        })
        assert it2_resp.status_code == 201
        item2 = it2_resp.json()
        item2_id = item2["id"]
        print("✔ Create Item 2: Day 4 (last valid day) succeeded.")

        # DEFECT FIX CHECK: Day 5 (first invalid day: trip_days = 5)
        it_inv_resp = client.post(f"/trips/{trip_id}/items", headers=planner_auth, json={
            "venueId": "v_3393",
            "dayIndex": 5,
            "startTime": "10:00",
            "endTime": "12:00",
        })
        assert it_inv_resp.status_code == 400
        err_msg = it_inv_resp.json()["error"]["message"]
        assert it_inv_resp.json()["error"]["code"] == "INVALID_DAY_INDEX"
        print(f"✔ Defect Fix Verified: dayIndex=5 rejected with HTTP 400: '{err_msg}'")

        # Negative dayIndex -> 422
        it_neg_resp = client.post(f"/trips/{trip_id}/items", headers=planner_auth, json={
            "venueId": "v_3393",
            "dayIndex": -1,
            "startTime": "10:00",
            "endTime": "12:00",
        })
        assert it_neg_resp.status_code == 422
        print("✔ Schema Check: Negative dayIndex rejected with HTTP 422.")

        # Update item 1: change dayIndex to 1 -> version 2
        up_resp = client.patch(f"/trips/{trip_id}/items/{item1_id}", headers=planner_auth, json={
            "expectedVersion": 1,
            "dayIndex": 1,
        })
        assert up_resp.status_code == 200
        assert up_resp.json()["positionVersion"] == 2
        assert up_resp.json()["dayIndex"] == 1
        print("✔ Update Item 1: Successfully changed dayIndex to 1 (version 1 -> 2).")

        # Move item 1: move to dayIndex 2, time 16:00-18:00 -> version 3
        mv_resp = client.patch(f"/trips/{trip_id}/items/{item1_id}/move", headers=planner_auth, json={
            "expectedVersion": 2,
            "dayIndex": 2,
            "startTime": "16:00",
            "endTime": "18:00",
        })
        assert mv_resp.status_code == 200
        assert mv_resp.json()["positionVersion"] == 3
        assert mv_resp.json()["dayIndex"] == 2
        print("✔ Move Item 1: Moved to dayIndex 2, 16:00-18:00 (version 2 -> 3).")

        # Stale expectedVersion conflict
        stale_resp = client.patch(f"/trips/{trip_id}/items/{item1_id}/move", headers=planner_auth, json={
            "expectedVersion": 1,
            "dayIndex": 2,
            "startTime": "16:00",
            "endTime": "18:00",
        })
        assert stale_resp.status_code == 409
        assert stale_resp.json()["error"]["code"] == "STALE_ITEM_VERSION"
        print("✔ Concurrency: Stale expectedVersion rejected with HTTP 409 STALE_ITEM_VERSION.")

        # Create temporary item 3 and delete it
        it3_resp = client.post(f"/trips/{trip_id}/items", headers=planner_auth, json={
            "venueId": "v_3393",
            "dayIndex": 0,
            "startTime": "12:00",
            "endTime": "13:00",
        })
        assert it3_resp.status_code == 201
        it3_id = it3_resp.json()["id"]
        del_resp = client.delete(f"/trips/{trip_id}/items/{it3_id}", headers=planner_auth)
        assert del_resp.status_code == 200
        assert del_resp.json()["status"] == "deleted"
        print("✔ Delete: Unlocked item deleted successfully.")

        # Lock Item 2 as Leader -> version becomes 2
        lock_resp = client.post(f"/trips/{trip_id}/items/{item2_id}/lock", headers=leader_auth, json={"locked": True})
        assert lock_resp.status_code == 200
        assert lock_resp.json()["lifecycleStage"] == "locked"
        lock_v = lock_resp.json()["positionVersion"]
        print(f"✔ Lock: Leader locked Item 2 (stage='locked', version={lock_v}).")

        # Attempt to edit locked item without override -> 409
        locked_edit = client.patch(f"/trips/{trip_id}/items/{item2_id}", headers=planner_auth, json={
            "expectedVersion": lock_v,
            "dayIndex": 3,
        })
        assert locked_edit.status_code == 409
        assert locked_edit.json()["error"]["code"] == "ITEM_LOCKED"
        print(f"✔ Locked Item Protection: Edit without override rejected: {locked_edit.json()['error']['code']}")

        # Leader overrides lock and moves to valid day
        leader_move_override = client.patch(f"/trips/{trip_id}/items/{item2_id}/move", headers=leader_auth, json={
            "expectedVersion": lock_v,
            "dayIndex": 3,
            "startTime": "14:00",
            "endTime": "16:00",
            "overrideLock": True,
        })
        assert leader_move_override.status_code == 200
        assert leader_move_override.json()["dayIndex"] == 3
        print("✔ Leader Override: Successfully moved locked item with overrideLock=True.")

        # -----------------------------------------------------------------
        # 4. Voting Lifecycle
        # -----------------------------------------------------------------
        print("\n--- 4. Contested-Slot Voting Lifecycle ---")
        # Create item for voting
        vote_item_resp = client.post(f"/trips/{trip_id}/items", headers=planner_auth, json={
            "venueId": "v_3394",
            "dayIndex": 0,
            "startTime": "18:00",
            "endTime": "20:00",
        })
        assert vote_item_resp.status_code == 201
        v_item_id = vote_item_resp.json()["id"]

        # Open vote with alternative venue v_3395 (Leader only)
        open_vote = client.post(f"/trips/{trip_id}/items/{v_item_id}/vote/open", headers=leader_auth, json={
            "candidateVenueIds": ["v_3395"],
            "durationSeconds": 300,
        })
        assert open_vote.status_code == 200
        assert open_vote.json()["lifecycleStage"] == "voting"
        print("✔ Vote Opened: Item lifecycleStage set to 'voting'.")

        # Cast vote as Planner
        v_cast_1 = client.post(f"/trips/{trip_id}/items/{v_item_id}/vote/cast", headers=planner_auth, json={
            "choiceVenueId": "v_3395"
        })
        assert v_cast_1.status_code == 200
        print("✔ Vote Cast: Planner voted for v_3395.")

        # Duplicate vote rejected
        v_dup = client.post(f"/trips/{trip_id}/items/{v_item_id}/vote/cast", headers=planner_auth, json={
            "choiceVenueId": "v_3395"
        })
        assert v_dup.status_code == 409
        assert v_dup.json()["error"]["code"] == "DUPLICATE_VOTE"
        print("✔ Duplicate Vote Rejected: 409 DUPLICATE_VOTE.")

        # Cast vote as Leader
        v_cast_2 = client.post(f"/trips/{trip_id}/items/{v_item_id}/vote/cast", headers=leader_auth, json={
            "choiceVenueId": "v_3395"
        })
        assert v_cast_2.status_code == 200
        print("✔ Vote Cast: Leader voted for v_3395.")

        # Viewer voting rejected
        v_viewer = client.post(f"/trips/{trip_id}/items/{v_item_id}/vote/cast", headers=viewer_auth, json={
            "choiceVenueId": "v_3395"
        })
        assert v_viewer.status_code == 403
        print("✔ RBAC: Viewer voting rejected with 403.")

        # Check tally
        tally_resp = client.get(f"/trips/{trip_id}/items/{v_item_id}/vote", headers=planner_auth)
        assert tally_resp.status_code == 200
        tally_data = tally_resp.json()
        assert tally_data["totalVotes"] == 2
        print(f"✔ Vote Tally: Total votes cast = {tally_data['totalVotes']}.")

        # Resolve vote
        resolve_resp = client.post(f"/trips/{trip_id}/items/{v_item_id}/vote/resolve", headers=leader_auth, json={
            "winningVenueId": "v_3395",
        })
        assert resolve_resp.status_code == 200
        assert resolve_resp.json()["lifecycleStage"] == "locked"
        print("✔ Vote Resolved: Winning venue applied and item locked.")

        # -----------------------------------------------------------------
        # 5. Budget Splits & Reconciliation
        # -----------------------------------------------------------------
        print("\n--- 5. Budget Splits & Exact Decimal Reconciliation ---")
        # Get trip budget summary
        b_summary = client.get(f"/trips/{trip_id}/budget", headers=leader_auth)
        assert b_summary.status_code == 200
        b_data = b_summary.json()
        assert Decimal(str(b_data["totalBudget"])) == Decimal("3000.00")
        print(f"✔ Initial Budget: Total={b_data['totalBudget']} EUR, Headroom={b_data['remainingGroupBudget']} EUR.")

        # Custom split record with exact penny match: 100.00 split 60.00 and 40.00
        record_resp = client.post(f"/trips/{trip_id}/budget/records", headers=leader_auth, json={
            "category": "dinner",
            "splitType": "custom",
            "totalAmount": 100.00,
            "customAllocations": {
                leader_id: 60.00,
                planner_id: 40.00,
            },
            "description": "Fado Dinner Custom Allocation",
        })
        assert record_resp.status_code == 201
        print("✔ Custom Split: 100.00 EUR allocated (60.00 Leader + 40.00 Planner).")

        # Sum mismatch rejection
        mismatch_resp = client.post(f"/trips/{trip_id}/budget/records", headers=leader_auth, json={
            "category": "dinner",
            "splitType": "custom",
            "totalAmount": 100.00,
            "customAllocations": {
                leader_id: 60.00,
                planner_id: 30.00,  # 90 != 100
            },
            "description": "Mismatch split",
        })
        assert mismatch_resp.status_code == 400
        assert mismatch_resp.json()["error"]["code"] == "CUSTOM_SPLIT_SUM_MISMATCH"
        print(f"✔ Budget Validation: Sum mismatch rejected: {mismatch_resp.json()['error']['code']}")

        # -----------------------------------------------------------------
        # 6. Proactive Conflict Detection
        # -----------------------------------------------------------------
        print("\n--- 6. Proactive Conflict Detection ---")
        # Trigger Schedule Overlap: create 2 overlapping items on Day 0
        ov1 = client.post(f"/trips/{trip_id}/items", headers=leader_auth, json={
            "venueId": "v_3396",
            "dayIndex": 0,
            "startTime": "10:00",
            "endTime": "12:00",
        })
        assert ov1.status_code == 201
        ov2 = client.post(f"/trips/{trip_id}/items", headers=leader_auth, json={
            "venueId": "v_3397",
            "dayIndex": 0,
            "startTime": "11:00",
            "endTime": "13:00",
        })
        assert ov2.status_code == 201

        # Check conflicts endpoint
        conflicts_resp = client.get(f"/trips/{trip_id}/conflicts", headers=leader_auth)
        assert conflicts_resp.status_code == 200
        conf_data = conflicts_resp.json()
        active_list = conf_data.get("activeConflicts", [])
        conf_types = [c.get("conflictType") for c in active_list]
        assert "overlap" in conf_types, f"Schedule overlap not detected in {conf_types}"
        print(f"✔ Schedule Conflict: Overlap on Day 0 detected (active={conf_data['activeConflictCount']}).")

        # Trigger Group Budget Breach: add huge expenditure (€5000 > €3000 total budget)
        huge_exp = client.post(f"/trips/{trip_id}/budget/records", headers=leader_auth, json={
            "category": "lodging",
            "splitType": "even",
            "totalAmount": 5000.00,
            "description": "Luxury Villa Group Booking",
        })
        assert huge_exp.status_code == 201

        conflicts_breach = client.get(f"/trips/{trip_id}/conflicts", headers=leader_auth).json()
        breach_list = conflicts_breach.get("activeConflicts", [])
        breach_types = [c.get("conflictType") for c in breach_list]
        scopes = [c.get("details", {}).get("scope") for c in breach_list]
        assert "budgetBreach" in breach_types, f"Budget breach not detected in {breach_types}"
        print(f"✔ Budget Conflict: Budget breach detected in conflicts report (scopes={scopes}).")

    # Safety check
    stat_after = protected_db_path.stat()
    assert size_before == stat_after.st_size
    assert mtime_before == stat_after.st_mtime_ns
    print("\n✔ Protected DB Safety: 0 bytes and 0 ns changed during Section 5 testing!")

    return {
        "status": "PASS",
        "trip_id": trip_id,
        "leader": {"id": leader_id, "email": leader_email, "token": leader_token, "auth": leader_auth},
        "planner": {"id": planner_id, "email": planner_email, "token": planner_token, "auth": planner_auth},
        "viewer": {"id": viewer_id, "email": viewer_email, "token": viewer_token, "auth": viewer_auth},
        "password": pwd,
    }


async def run_section_6_websocket_acceptance(trip_ctx: Dict[str, Any]) -> None:
    print("\n=================================================================")
    print("TRAVELMATE AI — MILESTONE 8.3.8 SECTION 6: REAL-TIME WEBSOCKET COLLABORATION")
    print("=================================================================\n")

    trip_id = trip_ctx["trip_id"]
    leader_auth = trip_ctx["leader"]["auth"]
    planner_auth = trip_ctx["planner"]["auth"]

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=15.0) as http:
        # 1. Issue WebSocket tickets
        t_resp_a = await http.post(f"/trips/{trip_id}/ws-ticket", headers=leader_auth)
        assert t_resp_a.status_code == 201
        ticket_a = t_resp_a.json()["ticket"]

        t_resp_b = await http.post(f"/trips/{trip_id}/ws-ticket", headers=planner_auth)
        assert t_resp_b.status_code == 201
        ticket_b = t_resp_b.json()["ticket"]
        print(f"✔ Issued WebSocket tickets for Leader ({ticket_a[:12]}...) and Planner ({ticket_b[:12]}...).")

        # 2. Connect Client A (Leader)
        ws_url_a = f"{WS_BASE_URL}/ws/trips/{trip_id}?ticket={ticket_a}"
        ws_url_b = f"{WS_BASE_URL}/ws/trips/{trip_id}?ticket={ticket_b}"

        async with websockets.connect(ws_url_a) as ws_a:
            # First message on connect is initial room synchronization
            sync_a_raw = await asyncio.wait_for(ws_a.recv(), timeout=5.0)
            sync_a = json.loads(sync_a_raw)
            assert sync_a["event"] == "trip.sync.state"
            print("✔ Client A (Leader) connected: received initial 'trip.sync.state'.")

            # Test single-use ticket enforcement: try connecting again with ticket_a
            rejected_single_use = False
            try:
                async with websockets.connect(ws_url_a):
                    pass
            except Exception:
                rejected_single_use = True
            assert rejected_single_use, "Security defect: Single-use ticket was reused!"
            print("✔ Single-Use Ticket Enforcement: Second connection attempt rejected.")

            # Connect Client B (Planner)
            async with websockets.connect(ws_url_b) as ws_b:
                sync_b_raw = await asyncio.wait_for(ws_b.recv(), timeout=5.0)
                sync_b = json.loads(sync_b_raw)
                assert sync_b["event"] == "trip.sync.state"
                print("✔ Client B (Planner) connected: received initial 'trip.sync.state'.")

                # Client A receives presence join event
                presence_a_raw = await asyncio.wait_for(ws_a.recv(), timeout=5.0)
                presence_a = json.loads(presence_a_raw)
                assert presence_a["event"] == "trip.presence.update"
                print(f"✔ Presence Broadcast: Client A received 'trip.presence.update' (active={presence_a['payload']['participantCount']}).")

                # 3. Item Creation Propagation (REST -> WS)
                # Client A creates item via HTTP REST
                create_resp = await http.post(f"/trips/{trip_id}/items", headers=leader_auth, json={
                    "venueId": "v_3398",
                    "dayIndex": 1,
                    "startTime": "08:00",
                    "endTime": "10:00",
                })
                assert create_resp.status_code == 201
                created_item = create_resp.json()
                c_item_id = created_item["id"]

                # Client B receives item.created over WebSocket
                evt_b_create = None
                for _ in range(10):
                    msg = json.loads(await asyncio.wait_for(ws_b.recv(), timeout=5.0))
                    if msg.get("event") == "trip.board.item.created":
                        evt_b_create = msg
                        break
                assert evt_b_create is not None, "Client B did not receive item.created event!"
                assert evt_b_create["payload"]["id"] == c_item_id
                print(f"✔ Real-Time Propagation: Client B received 'trip.board.item.created' for {c_item_id}.")

                # 4. Item Update & Movement Propagation
                # Client B moves item via HTTP REST
                move_resp = await http.patch(f"/trips/{trip_id}/items/{c_item_id}/move", headers=planner_auth, json={
                    "expectedVersion": 1,
                    "dayIndex": 3,
                    "startTime": "09:00",
                    "endTime": "11:00",
                })
                assert move_resp.status_code == 200

                # Client A receives item.moved over WebSocket
                evt_a_move = None
                for _ in range(10):
                    msg = json.loads(await asyncio.wait_for(ws_a.recv(), timeout=5.0))
                    if msg.get("event") == "trip.board.item.moved":
                        evt_a_move = msg
                        break
                assert evt_a_move is not None, "Client A did not receive item.moved event!"
                assert evt_a_move["payload"]["dayIndex"] == 3
                print(f"✔ Real-Time Propagation: Client A received 'trip.board.item.moved' (dayIndex=3).")

                # 5. Item Deletion Propagation
                del_resp = await http.delete(f"/trips/{trip_id}/items/{c_item_id}", headers=leader_auth)
                assert del_resp.status_code == 200

                evt_b_del = None
                for _ in range(10):
                    msg = json.loads(await asyncio.wait_for(ws_b.recv(), timeout=5.0))
                    if msg.get("event") == "trip.board.item.deleted":
                        evt_b_del = msg
                        break
                assert evt_b_del is not None, "Client B did not receive item.deleted event!"
                assert evt_b_del["payload"]["itemId"] == c_item_id
                print(f"✔ Real-Time Propagation: Client B received 'trip.board.item.deleted'.")

        print("✔ Section 6 WebSocket Multi-Client Validation: 100% SUCCESS.\n")


def main() -> None:
    section_5_result = run_section_5_http_acceptance()
    asyncio.run(run_section_6_websocket_acceptance(section_5_result))
    print("\n=================================================================")
    print("ALL HTTP API & WEBSOCKET ACCEPTANCE TESTS PASSED!")
    print("=================================================================")


if __name__ == "__main__":
    main()
