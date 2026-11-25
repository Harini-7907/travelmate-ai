from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import verify_trip_room_access
from app.core.exceptions import PermissionDeniedException
from app.core.security import (
    UserRole,
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
)
from app.models.trip import Trip, TripMembership
from app.models.user import User


def _register_user(
    client: TestClient,
    email: str = "traveler@example.com",
    password: str = "SecurePass!2026",
    display_name: str = "Alex Traveler",
    role: str | None = None,
    budget_ceiling: float = 450.0,
    dietary_tags: list[str] | None = None,
):
    payload = {
        "email": email,
        "password": password,
        "displayName": display_name,
        "budgetCeiling": budget_ceiling,
        "dietaryTags": dietary_tags or ["vegetarian"],
    }
    if role is not None:
        payload["role"] = role
    return client.post("/api/v1/auth/register", json=payload)


def test_user_registration_and_password_hashing(
    client: TestClient, db_session: Session
) -> None:
    """Verify registration creates a user, hashes the password securely, and returns JWTs."""
    response = _register_user(
        client,
        email="Sofia@TravelMate.ai",
        password="MySecretPassword!99",
        display_name="Sofia Martins",
        budget_ceiling=800.0,
        dietary_tags=["vegetarian", "gluten-free"],
    )
    assert response.status_code == 201
    body = response.json()

    assert "accessToken" in body and len(body["accessToken"]) > 20
    assert "refreshToken" in body and len(body["refreshToken"]) > 20
    assert body["tokenType"] == "bearer"
    assert body["expiresIn"] <= 3600

    user_data = body["user"]
    assert user_data["email"] == "sofia@travelmate.ai"
    assert user_data["displayName"] == "Sofia Martins"
    assert user_data["role"] == "planner"
    assert user_data["budgetCeiling"] == 800.0
    assert user_data["dietaryTags"] == ["vegetarian", "gluten-free"]

    # Confirm password is stored hashed in DB and never equals plaintext
    db_user = db_session.get(User, user_data["id"])
    assert db_user is not None
    assert db_user.password_hash != "MySecretPassword!99"
    assert db_user.password_hash.startswith("pbkdf2_sha256$")
    assert verify_password("MySecretPassword!99", db_user.password_hash) is True
    assert verify_password("WrongPassword", db_user.password_hash) is False


def test_duplicate_email_registration_rejected(client: TestClient) -> None:
    """Verify registering the same email address twice returns HTTP 409 Conflict."""
    first = _register_user(client, email="dup@travelmate.ai")
    assert first.status_code == 201

    second = _register_user(client, email="DUP@travelmate.ai")
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"


def test_registration_invalid_dietary_tag_rejected(client: TestClient) -> None:
    """Verify unsupported dietary tags are rejected with HTTP 422."""
    response = _register_user(
        client,
        email="badtag@travelmate.ai",
        dietary_tags=["invalid-unknown-tag"],
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_user_login_and_refresh_flow(client: TestClient) -> None:
    """Verify login with valid credentials and refreshing access tokens."""
    _register_user(
        client,
        email="loginuser@travelmate.ai",
        password="CorrectHorseBatteryStaple1!",
        role="planner",
    )

    login_res = client.post(
        "/api/v1/auth/login",
        json={
            "email": "LOGINUSER@travelmate.ai",
            "password": "CorrectHorseBatteryStaple1!",
        },
    )
    assert login_res.status_code == 200
    tokens = login_res.json()
    assert tokens["user"]["email"] == "loginuser@travelmate.ai"

    refresh_res = client.post(
        "/api/v1/auth/refresh",
        json={"refreshToken": tokens["refreshToken"]},
    )
    assert refresh_res.status_code == 200
    refreshed = refresh_res.json()
    assert "accessToken" in refreshed
    assert refreshed["user"]["email"] == "loginuser@travelmate.ai"


def test_login_invalid_credentials_rejected(
    client: TestClient, db_session: Session
) -> None:
    """Verify wrong password, unknown email, and inactive account return HTTP 401."""
    reg = _register_user(
        client,
        email="active@travelmate.ai",
        password="ValidPassword123!",
    )
    user_id = reg.json()["user"]["id"]

    # Wrong password
    wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "active@travelmate.ai", "password": "WrongPassword999!"},
    )
    assert wrong_pw.status_code == 401
    assert wrong_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Non-existent email
    unknown_email = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@travelmate.ai", "password": "ValidPassword123!"},
    )
    assert unknown_email.status_code == 401
    assert unknown_email.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Deactivated account
    user = db_session.get(User, user_id)
    assert user is not None
    user.is_active = False
    db_session.commit()

    inactive_res = client.post(
        "/api/v1/auth/login",
        json={"email": "active@travelmate.ai", "password": "ValidPassword123!"},
    )
    assert inactive_res.status_code == 401
    assert inactive_res.json()["error"]["code"] == "INACTIVE_USER"


def test_jwt_validation_and_current_user_dependency(client: TestClient) -> None:
    """Verify valid JWT resolves /auth/me, while malformed or wrong-type tokens return 401."""
    reg = _register_user(client, email="jwt@travelmate.ai", role="planner")
    access_token = reg.json()["accessToken"]
    refresh_token = reg.json()["refreshToken"]

    # Valid token
    me_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "jwt@travelmate.ai"

    # Malformed token
    malformed_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-valid-jwt-token"},
    )
    assert malformed_res.status_code == 401
    assert malformed_res.json()["error"]["code"] == "INVALID_TOKEN"

    # Refresh token used where access token is required
    wrong_type_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )
    assert wrong_type_res.status_code == 401
    assert wrong_type_res.json()["error"]["code"] == "INVALID_TOKEN_TYPE"


def test_expired_tokens_rejected(client: TestClient) -> None:
    """Verify expired access and refresh tokens are rejected with 401 TOKEN_EXPIRED."""
    reg = _register_user(client, email="expired@travelmate.ai", role="planner")
    user_id = reg.json()["user"]["id"]

    expired_access = create_access_token(
        subject=user_id,
        email="expired@travelmate.ai",
        role=UserRole.PLANNER,
        expires_delta=timedelta(minutes=-5),
    )
    res_access = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_access}"},
    )
    assert res_access.status_code == 401
    assert res_access.json()["error"]["code"] == "TOKEN_EXPIRED"

    expired_refresh = create_refresh_token(
        subject=user_id,
        email="expired@travelmate.ai",
        role=UserRole.PLANNER,
        expires_delta=timedelta(minutes=-5),
    )
    res_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refreshToken": expired_refresh},
    )
    assert res_refresh.status_code == 401
    assert res_refresh.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_unauthorized_requests_missing_token_rejected(client: TestClient) -> None:
    """Verify protected endpoints reject unauthenticated requests with 401 MISSING_TOKEN."""
    for path in [
        "/api/v1/auth/me",
        "/api/v1/auth/permissions",
        "/api/v1/auth/roles/planner-access",
        "/api/v1/auth/roles/leader-access",
        "/api/v1/auth/roles/admin-access",
    ]:
        res = client.get(path)
        assert res.status_code == 401
        assert res.json()["error"]["code"] == "MISSING_TOKEN"
        assert res.headers.get("WWW-Authenticate") == "Bearer"


def test_four_tier_rbac_role_permissions_matrix(
    client: TestClient, db_session: Session
) -> None:
    """Verify server-side enforcement across Viewer, Planner, Leader, and Admin roles."""
    tokens: dict[str, str] = {}
    user_ids: dict[str, str] = {}

    for role in ["viewer", "planner", "leader", "admin"]:
        res = _register_user(
            client,
            email=f"{role}@travelmate.ai",
            display_name=f"{role.title()} User",
        )
        assert res.status_code == 201
        uid = res.json()["user"]["id"]
        user_ids[role] = uid

        if role != "planner":
            # Legitimate administrative/server role assignment in DB
            db_u = db_session.get(User, uid)
            assert db_u is not None
            db_u.role = role
            db_session.commit()

            login_res = client.post(
                "/api/v1/auth/login",
                json={"email": f"{role}@travelmate.ai", "password": "SecurePass!2026"},
            )
            assert login_res.status_code == 200
            tokens[role] = login_res.json()["accessToken"]
        else:
            tokens[role] = res.json()["accessToken"]

    # 1. Viewer: can read permissions, blocked from planner, leader, and admin endpoints
    viewer_headers = {"Authorization": f"Bearer {tokens['viewer']}"}
    perm_viewer = client.get("/api/v1/auth/permissions", headers=viewer_headers)
    assert perm_viewer.status_code == 200
    assert perm_viewer.json()["permissions"]["can_view_board"] is True
    assert perm_viewer.json()["permissions"]["can_pin_or_move_items"] is False
    assert (
        client.get("/api/v1/auth/roles/planner-access", headers=viewer_headers).status_code
        == 403
    )
    assert (
        client.get("/api/v1/auth/roles/leader-access", headers=viewer_headers).status_code
        == 403
    )
    assert (
        client.get("/api/v1/auth/roles/admin-access", headers=viewer_headers).status_code
        == 403
    )

    # 2. Planner: can access planner endpoint, blocked from leader and admin endpoints
    planner_headers = {"Authorization": f"Bearer {tokens['planner']}"}
    assert (
        client.get("/api/v1/auth/roles/planner-access", headers=planner_headers).status_code
        == 200
    )
    assert (
        client.get("/api/v1/auth/roles/leader-access", headers=planner_headers).status_code
        == 403
    )
    assert (
        client.get("/api/v1/auth/roles/admin-access", headers=planner_headers).status_code
        == 403
    )

    # 3. Trip Leader: can access planner & leader endpoints, blocked from admin endpoints
    leader_headers = {"Authorization": f"Bearer {tokens['leader']}"}
    assert (
        client.get("/api/v1/auth/roles/planner-access", headers=leader_headers).status_code
        == 200
    )
    assert (
        client.get("/api/v1/auth/roles/leader-access", headers=leader_headers).status_code
        == 200
    )
    assert (
        client.get("/api/v1/auth/roles/admin-access", headers=leader_headers).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/auth/users/{user_ids['viewer']}/role",
            json={"role": "planner"},
            headers=leader_headers,
        ).status_code
        == 403
    )

    # 4. Admin: can access all endpoints and promote/demote user roles
    admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}
    assert (
        client.get("/api/v1/auth/roles/planner-access", headers=admin_headers).status_code
        == 200
    )
    assert (
        client.get("/api/v1/auth/roles/leader-access", headers=admin_headers).status_code
        == 200
    )
    assert (
        client.get("/api/v1/auth/roles/admin-access", headers=admin_headers).status_code
        == 200
    )
    role_update = client.patch(
        f"/api/v1/auth/users/{user_ids['viewer']}/role",
        json={"role": "leader"},
        headers=admin_headers,
    )
    assert role_update.status_code == 200
    assert role_update.json()["role"] == "leader"


def test_trip_room_scoped_rbac_enforcement(db_session: Session) -> None:
    """Verify room-level RBAC enforces Viewer, Planner, Leader, Admin, and non-member rules."""
    leader = User(
        email="host@travelmate.ai",
        password_hash=hash_password("Pass1234!"),
        display_name="Host",
        role=UserRole.LEADER.value,
    )
    viewer = User(
        email="roomviewer@travelmate.ai",
        password_hash=hash_password("Pass1234!"),
        display_name="Viewer",
        role=UserRole.PLANNER.value,
    )
    outsider = User(
        email="outsider@travelmate.ai",
        password_hash=hash_password("Pass1234!"),
        display_name="Outsider",
        role=UserRole.PLANNER.value,
    )
    admin = User(
        email="sysadmin@travelmate.ai",
        password_hash=hash_password("Pass1234!"),
        display_name="Admin",
        role=UserRole.ADMIN.value,
    )
    db_session.add_all([leader, viewer, outsider, admin])
    db_session.flush()

    trip = Trip(
        leader_user_id=leader.id,
        destination="Lisbon, Portugal",
        start_date=date(2026, 11, 10),
        end_date=date(2026, 11, 14),
        total_budget=Decimal("1200.00"),
    )
    db_session.add(trip)
    db_session.flush()

    membership = TripMembership(
        trip_id=trip.id,
        user_id=viewer.id,
        room_role=UserRole.VIEWER.value,
    )
    db_session.add(membership)
    db_session.commit()

    # Leader has LEADER access
    assert (
        verify_trip_room_access(db_session, trip.id, leader, UserRole.LEADER)
        == UserRole.LEADER
    )

    # Room Viewer can view, but cannot perform Planner actions inside the room
    assert (
        verify_trip_room_access(db_session, trip.id, viewer, UserRole.VIEWER)
        == UserRole.VIEWER
    )
    with pytest.raises(PermissionDeniedException):
        verify_trip_room_access(db_session, trip.id, viewer, UserRole.PLANNER)

    # Non-participant is rejected
    with pytest.raises(PermissionDeniedException):
        verify_trip_room_access(db_session, trip.id, outsider, UserRole.VIEWER)

    # System Admin can access any room
    assert (
        verify_trip_room_access(db_session, trip.id, admin, UserRole.LEADER)
        == UserRole.ADMIN
    )


def test_public_registration_privilege_escalation_prevention(
    client: TestClient, db_session: Session
) -> None:
    """Verify that public registration rejects privileged role self-assignment and creates planner accounts."""
    # 1. Normal registration without role creates a planner account
    res_normal = _register_user(
        client,
        email="normal_planner@travelmate.ai",
        display_name="Normal Planner",
    )
    assert res_normal.status_code == 201
    assert res_normal.json()["user"]["role"] == "planner"
    db_u = db_session.get(User, res_normal.json()["user"]["id"])
    assert db_u is not None
    assert db_u.role == "planner"

    # 2. Registration explicitly passing role: "planner" succeeds and creates planner
    res_explicit = _register_user(
        client,
        email="explicit_planner@travelmate.ai",
        display_name="Explicit Planner",
        role="planner",
    )
    assert res_explicit.status_code == 201
    assert res_explicit.json()["user"]["role"] == "planner"

    # 3. Attempting to self-assign role: "admin" is rejected with HTTP 422
    res_admin = _register_user(
        client,
        email="hacker_admin@travelmate.ai",
        display_name="Hacker Admin",
        role="admin",
    )
    assert res_admin.status_code == 422
    err_detail = str(res_admin.json())
    assert "privileged role" in err_detail or "forbidden" in err_detail

    # 4. Attempting to self-assign role: "leader" is rejected with HTTP 422
    res_leader = _register_user(
        client,
        email="hacker_leader@travelmate.ai",
        display_name="Hacker Leader",
        role="leader",
    )
    assert res_leader.status_code == 422
    err_detail = str(res_leader.json())
    assert "privileged role" in err_detail or "forbidden" in err_detail

    # 5. Attempting unknown or non-standard roles is rejected with HTTP 422
    res_viewer = _register_user(
        client,
        email="self_viewer@travelmate.ai",
        display_name="Self Viewer",
        role="viewer",
    )
    assert res_viewer.status_code == 422

    # 6. Existing authorized admin role-management functionality still works
    # Create legitimate admin by DB assignment
    admin_res = _register_user(
        client,
        email="authorized_admin@travelmate.ai",
        display_name="Authorized Admin",
    )
    admin_id = admin_res.json()["user"]["id"]
    db_admin = db_session.get(User, admin_id)
    assert db_admin is not None
    db_admin.role = "admin"
    db_session.commit()

    admin_login = client.post(
        "/api/v1/auth/login",
        json={"email": "authorized_admin@travelmate.ai", "password": "SecurePass!2026"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['accessToken']}"}

    # Admin promotes normal user to leader via PATCH /api/v1/auth/users/{user_id}/role
    promote_res = client.patch(
        f"/api/v1/auth/users/{res_normal.json()['user']['id']}/role",
        headers=admin_headers,
        json={"role": "leader"},
    )
    assert promote_res.status_code == 200
    assert promote_res.json()["role"] == "leader"
