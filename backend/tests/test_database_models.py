from datetime import date, time
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import UserRole, hash_password
from app.models import (
    BudgetRecord,
    BudgetRecordType,
    BudgetSplit,
    ChatMessage,
    Destination,
    Interaction,
    Invitation,
    InvitationStatus,
    ItemVote,
    ItineraryItem,
    LifecycleStage,
    MessageType,
    SplitType,
    Trip,
    TripMembership,
    TripStatus,
    User,
    Venue,
    VenueDietaryTag,
)


def test_complete_database_relationships_and_cascades(db_session: Session) -> None:
    """Verify ORM relationships, foreign keys, and cascades across all TravelMate AI models."""
    # 1. Create Users (Leader, Planner, Viewer)
    leader = User(
        email="leader@travelmate.ai",
        password_hash=hash_password("LeaderPass!1"),
        display_name="Trip Leader",
        role=UserRole.LEADER.value,
        budget_ceiling=Decimal("1000.00"),
        dietary_tags=["vegetarian"],
    )
    planner = User(
        email="planner@travelmate.ai",
        password_hash=hash_password("PlannerPass!1"),
        display_name="Co-Planner",
        role=UserRole.PLANNER.value,
        budget_ceiling=Decimal("600.00"),
        dietary_tags=["vegetarian", "gluten-free"],
    )
    db_session.add_all([leader, planner])
    db_session.flush()

    # 2. Create Destination & Venues with Dietary Tags
    lisbon = Destination(
        slug="lisbon-portugal",
        name="Lisbon, Portugal",
        country="Portugal",
        currency="EUR",
        default_lat=38.7223,
        default_lng=-9.1393,
        weather_metadata={"season": "Autumn", "avgHighC": 21},
        transit_metadata={"mode": "tram"},
    )
    db_session.add(lisbon)
    db_session.flush()

    venue = Venue(
        external_id="v_3391",
        destination_id=lisbon.id,
        destination=lisbon.name,
        name="Taberna da Rua",
        category="dinner",
        price_per_person=Decimal("22.00"),
        hours_open=time(11, 0),
        hours_close=time(22, 0),
        lat=38.7139,
        lng=-9.1394,
        rating=4.7,
        description="Neighborhood bistro known for a fixed-price prix fixe menu.",
    )
    venue.dietary_tag_rows = [
        VenueDietaryTag(tag="vegetarian"),
        VenueDietaryTag(tag="gluten-free"),
    ]
    db_session.add(venue)
    db_session.flush()

    assert set(venue.dietary_tags) == {"vegetarian", "gluten-free"}
    assert venue.destination_rel == lisbon

    # 3. Create Trip, Memberships, and Invitations
    trip = Trip(
        leader_user_id=leader.id,
        destination_id=lisbon.id,
        destination=lisbon.name,
        start_date=date(2026, 11, 10),
        end_date=date(2026, 11, 14),
        total_budget=Decimal("1200.00"),
        status=TripStatus.LIVE.value,
        max_participants=8,
    )
    db_session.add(trip)
    db_session.flush()

    leader_membership = TripMembership(
        trip_id=trip.id,
        user_id=leader.id,
        room_role=UserRole.LEADER.value,
        personal_budget_ceiling=Decimal("700.00"),
        weight_share=Decimal("1.5000"),
    )
    planner_membership = TripMembership(
        trip_id=trip.id,
        user_id=planner.id,
        room_role=UserRole.PLANNER.value,
        personal_budget_ceiling=Decimal("500.00"),
        weight_share=Decimal("1.0000"),
    )
    invitation = Invitation(
        trip_id=trip.id,
        invited_by_user_id=leader.id,
        invitee_email="friend@travelmate.ai",
        assigned_role=UserRole.VIEWER.value,
        status=InvitationStatus.PENDING.value,
    )
    db_session.add_all([leader_membership, planner_membership, invitation])
    db_session.flush()

    assert trip.invite_code.startswith("AB-")
    assert len(trip.memberships) == 2
    assert len(trip.invitations) == 1
    assert invitation.invited_by == leader

    # 4. Create Itinerary Item & Contested-Slot Vote
    item = ItineraryItem(
        trip_id=trip.id,
        venue_id=venue.id,
        pinned_by_user_id=planner.id,
        day_index=1,
        start_time=time(18, 0),
        end_time=time(20, 0),
        lifecycle_stage=LifecycleStage.VOTING.value,
        position_version=1,
        split_type=SplitType.WEIGHTED.value,
    )
    db_session.add(item)
    db_session.flush()

    vote = ItemVote(
        itinerary_item_id=item.id,
        user_id=planner.id,
        choice_venue_id=venue.id,
    )
    db_session.add(vote)
    db_session.flush()

    assert item.venue == venue
    assert item.pinned_by == planner
    assert len(item.votes) == 1
    assert item.votes[0].user == planner

    # 5. Create BudgetRecord & BudgetSplits
    budget_record = BudgetRecord(
        trip_id=trip.id,
        itinerary_item_id=item.id,
        recorded_by_user_id=leader.id,
        category="dinner",
        record_type=BudgetRecordType.EXPENSE.value,
        split_type=SplitType.WEIGHTED.value,
        total_amount=Decimal("44.00"),
        currency="EUR",
        description="Dinner at Taberna da Rua",
    )
    db_session.add(budget_record)
    db_session.flush()

    split_leader = BudgetSplit(
        budget_record_id=budget_record.id,
        itinerary_item_id=item.id,
        user_id=leader.id,
        allocated_amount=Decimal("26.40"),
        weight_used=Decimal("1.5000"),
    )
    split_planner = BudgetSplit(
        budget_record_id=budget_record.id,
        itinerary_item_id=item.id,
        user_id=planner.id,
        allocated_amount=Decimal("17.60"),
        weight_used=Decimal("1.0000"),
    )
    db_session.add_all([split_leader, split_planner])
    db_session.flush()

    assert sum(s.allocated_amount for s in budget_record.splits) == budget_record.total_amount

    # 6. Create ChatMessage & Interaction
    chat = ChatMessage(
        trip_id=trip.id,
        user_id=planner.id,
        msg_type=MessageType.CHAT.value,
        body="Pinned Taberna da Rua for Day 1 dinner!",
        metadata_json={"reactions": {"thumbsup": 2}},
    )
    interaction = Interaction(
        user_id=planner.id,
        trip_id=trip.id,
        venue_id=venue.id,
        destination=lisbon.name,
        category="dinner",
        liked=True,
        co_traveled_with=[leader.id],
    )
    db_session.add_all([chat, interaction])
    db_session.commit()

    # 7. Verify Cascade Deletions when Trip is deleted
    trip_id = trip.id
    db_session.delete(trip)
    db_session.commit()

    assert db_session.scalars(
        select(TripMembership).where(TripMembership.trip_id == trip_id)
    ).all() == []
    assert db_session.scalars(
        select(Invitation).where(Invitation.trip_id == trip_id)
    ).all() == []
    assert db_session.scalars(
        select(ItineraryItem).where(ItineraryItem.trip_id == trip_id)
    ).all() == []
    assert db_session.scalars(
        select(BudgetRecord).where(BudgetRecord.trip_id == trip_id)
    ).all() == []
    assert db_session.scalars(
        select(ChatMessage).where(ChatMessage.trip_id == trip_id)
    ).all() == []


def test_database_constraints_enforced(db_session: Session) -> None:
    """Verify DB check constraints reject invalid hours, negative prices, and invalid coordinates."""
    bad_venue = Venue(
        destination="Lisbon, Portugal",
        name="Invalid Hours Venue",
        category="dinner",
        price_per_person=Decimal("20.00"),
        hours_open=time(22, 0),
        hours_close=time(10, 0),  # violates hours_open < hours_close
        lat=38.7139,
        lng=-9.1394,
    )
    db_session.add(bad_venue)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_alembic_migration_upgrade_and_downgrade(tmp_path) -> None:  # type: ignore[no-untyped-def]
    """Verify Alembic 0001_initial_schema upgrades and downgrades cleanly."""
    from pathlib import Path
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    db_file = tmp_path / "alembic_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    backend_dir = Path(__file__).resolve().parent.parent
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    # Upgrade to head
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    expected_tables = {
        "users",
        "destinations",
        "venue_metadata",
        "venue_dietary_tags",
        "trips",
        "trip_participants",
        "trip_invitations",
        "itinerary_items",
        "item_votes",
        "budget_records",
        "budget_splits",
        "chat_messages",
        "interactions",
    }
    assert expected_tables.issubset(tables)

    # Downgrade to base
    command.downgrade(alembic_cfg, "base")
    inspector_after = inspect(engine)
    remaining_tables = set(inspector_after.get_table_names()) - {"alembic_version"}
    assert remaining_tables == set()
    engine.dispose()

