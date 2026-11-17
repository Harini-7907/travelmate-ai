"""Initial TravelMate AI schema (Users, Destinations, Venues, Trips, Memberships, Invitations, ItineraryItems, Votes, BudgetRecords, Splits, Chat, Interactions)

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-11-17 18:55:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("budget_ceiling", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("dietary_tags", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "role IN ('viewer', 'planner', 'leader', 'admin')",
            name=op.f("ck_users_valid_user_role"),
        ),
        sa.CheckConstraint(
            "budget_ceiling >= 0",
            name=op.f("ck_users_non_negative_user_budget_ceiling"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_index("ix_users_email_role", "users", ["email", "role"], unique=False)
    op.create_index(op.f("ix_users_role"), "users", ["role"], unique=False)

    op.create_table(
        "destinations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("country", sa.String(length=120), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("default_lat", sa.Float(), nullable=False),
        sa.Column("default_lng", sa.Float(), nullable=False),
        sa.Column("weather_metadata", sa.JSON(), nullable=False),
        sa.Column("transit_metadata", sa.JSON(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "default_lat >= -90 AND default_lat <= 90",
            name=op.f("ck_destinations_valid_dest_lat"),
        ),
        sa.CheckConstraint(
            "default_lng >= -180 AND default_lng <= 180",
            name=op.f("ck_destinations_valid_dest_lng"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_destinations")),
        sa.UniqueConstraint("slug", name=op.f("uq_destinations_slug")),
        sa.UniqueConstraint("name", name=op.f("uq_destinations_name")),
    )
    op.create_index(
        "ix_destinations_name_country", "destinations", ["name", "country"], unique=False
    )

    op.create_table(
        "venue_metadata",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("external_id", sa.String(length=64), nullable=True),
        sa.Column("destination_id", sa.String(length=36), nullable=True),
        sa.Column("destination", sa.String(length=160), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("price_per_person", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("hours_open", sa.Time(), nullable=False),
        sa.Column("hours_close", sa.Time(), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lng", sa.Float(), nullable=False),
        sa.Column("rating", sa.Float(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("embedding", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "price_per_person >= 0",
            name=op.f("ck_venue_metadata_non_negative_venue_price"),
        ),
        sa.CheckConstraint(
            "lat >= -90 AND lat <= 90", name=op.f("ck_venue_metadata_valid_venue_lat")
        ),
        sa.CheckConstraint(
            "lng >= -180 AND lng <= 180", name=op.f("ck_venue_metadata_valid_venue_lng")
        ),
        sa.CheckConstraint(
            "rating >= 0 AND rating <= 5",
            name=op.f("ck_venue_metadata_valid_venue_rating"),
        ),
        sa.CheckConstraint(
            "hours_open < hours_close",
            name=op.f("ck_venue_metadata_valid_venue_operating_hours"),
        ),
        sa.ForeignKeyConstraint(
            ["destination_id"],
            ["destinations.id"],
            name=op.f("fk_venue_metadata_destination_id_destinations"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_venue_metadata")),
        sa.UniqueConstraint("external_id", name=op.f("uq_venue_metadata_external_id")),
    )
    op.create_index(
        "idx_venue_dest_coords", "venue_metadata", ["destination", "lat", "lng"], unique=False
    )
    op.create_index(
        "idx_venue_dest_category",
        "venue_metadata",
        ["destination", "category"],
        unique=False,
    )

    op.create_table(
        "venue_dietary_tags",
        sa.Column("venue_id", sa.String(length=36), nullable=False),
        sa.Column("tag", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["venue_id"],
            ["venue_metadata.id"],
            name=op.f("fk_venue_dietary_tags_venue_id_venue_metadata"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("venue_id", "tag", name=op.f("pk_venue_dietary_tags")),
    )

    op.create_table(
        "trips",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("invite_code", sa.String(length=16), nullable=False),
        sa.Column("leader_user_id", sa.String(length=36), nullable=False),
        sa.Column("destination_id", sa.String(length=36), nullable=True),
        sa.Column("destination", sa.String(length=160), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("total_budget", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("max_participants", sa.Integer(), nullable=False),
        sa.Column("is_locked", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('drafting', 'live', 'finalized', 'leader_disconnected')",
            name=op.f("ck_trips_valid_trip_status"),
        ),
        sa.CheckConstraint(
            "total_budget >= 0", name=op.f("ck_trips_non_negative_trip_budget")
        ),
        sa.CheckConstraint(
            "max_participants >= 1 AND max_participants <= 50",
            name=op.f("ck_trips_valid_room_capacity"),
        ),
        sa.CheckConstraint(
            "start_date <= end_date", name=op.f("ck_trips_valid_trip_date_range")
        ),
        sa.ForeignKeyConstraint(
            ["leader_user_id"],
            ["users.id"],
            name=op.f("fk_trips_leader_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["destination_id"],
            ["destinations.id"],
            name=op.f("fk_trips_destination_id_destinations"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trips")),
        sa.UniqueConstraint("invite_code", name=op.f("uq_trips_invite_code")),
    )
    op.create_index(
        "ix_trips_leader_status", "trips", ["leader_user_id", "status"], unique=False
    )

    op.create_table(
        "trip_participants",
        sa.Column("trip_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("room_role", sa.String(length=32), nullable=False),
        sa.Column(
            "personal_budget_ceiling", sa.Numeric(precision=12, scale=2), nullable=True
        ),
        sa.Column("weight_share", sa.Numeric(precision=8, scale=4), nullable=False),
        sa.Column("is_muted", sa.Boolean(), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "room_role IN ('viewer', 'planner', 'leader', 'admin')",
            name=op.f("ck_trip_participants_valid_trip_room_role"),
        ),
        sa.CheckConstraint(
            "weight_share > 0", name=op.f("ck_trip_participants_positive_weight_share")
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.id"],
            name=op.f("fk_trip_participants_trip_id_trips"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_trip_participants_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("trip_id", "user_id", name=op.f("pk_trip_participants")),
    )
    op.create_index(
        "ix_trip_participants_role",
        "trip_participants",
        ["trip_id", "room_role"],
        unique=False,
    )

    op.create_table(
        "trip_invitations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("trip_id", sa.String(length=36), nullable=False),
        sa.Column("invited_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("invitee_email", sa.String(length=255), nullable=True),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("assigned_role", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.id"],
            name=op.f("fk_trip_invitations_trip_id_trips"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"],
            ["users.id"],
            name=op.f("fk_trip_invitations_invited_by_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trip_invitations")),
        sa.UniqueConstraint("token", name=op.f("uq_trip_invitations_token")),
    )

    op.create_table(
        "itinerary_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("trip_id", sa.String(length=36), nullable=False),
        sa.Column("venue_id", sa.String(length=36), nullable=False),
        sa.Column("pinned_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("day_index", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("lifecycle_stage", sa.String(length=32), nullable=False),
        sa.Column("position_version", sa.Integer(), nullable=False),
        sa.Column("split_type", sa.String(length=32), nullable=False),
        sa.Column("custom_cost_override", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("vote_closes_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.id"],
            name=op.f("fk_itinerary_items_trip_id_trips"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["venue_id"],
            ["venue_metadata.id"],
            name=op.f("fk_itinerary_items_venue_id_venue_metadata"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["pinned_by_user_id"],
            ["users.id"],
            name=op.f("fk_itinerary_items_pinned_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_itinerary_items")),
    )
    op.create_index(
        "idx_itinerary_trip_day",
        "itinerary_items",
        ["trip_id", "day_index", "start_time"],
        unique=False,
    )

    op.create_table(
        "item_votes",
        sa.Column("itinerary_item_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("choice_venue_id", sa.String(length=36), nullable=True),
        sa.Column("cast_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["itinerary_item_id"],
            ["itinerary_items.id"],
            name=op.f("fk_item_votes_itinerary_item_id_itinerary_items"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_item_votes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["choice_venue_id"],
            ["venue_metadata.id"],
            name=op.f("fk_item_votes_choice_venue_id_venue_metadata"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("itinerary_item_id", "user_id", name=op.f("pk_item_votes")),
    )

    op.create_table(
        "budget_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("trip_id", sa.String(length=36), nullable=False),
        sa.Column("itinerary_item_id", sa.String(length=36), nullable=True),
        sa.Column("recorded_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("record_type", sa.String(length=32), nullable=False),
        sa.Column("split_type", sa.String(length=32), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.id"],
            name=op.f("fk_budget_records_trip_id_trips"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["itinerary_item_id"],
            ["itinerary_items.id"],
            name=op.f("fk_budget_records_itinerary_item_id_itinerary_items"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_user_id"],
            ["users.id"],
            name=op.f("fk_budget_records_recorded_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budget_records")),
    )

    op.create_table(
        "budget_splits",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("budget_record_id", sa.String(length=36), nullable=True),
        sa.Column("itinerary_item_id", sa.String(length=36), nullable=True),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("allocated_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("weight_used", sa.Numeric(precision=8, scale=4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["budget_record_id"],
            ["budget_records.id"],
            name=op.f("fk_budget_splits_budget_record_id_budget_records"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["itinerary_item_id"],
            ["itinerary_items.id"],
            name=op.f("fk_budget_splits_itinerary_item_id_itinerary_items"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_budget_splits_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budget_splits")),
    )

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("trip_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=True),
        sa.Column("msg_type", sa.String(length=32), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("ts", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.id"],
            name=op.f("fk_chat_messages_trip_id_trips"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_chat_messages_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_messages")),
    )
    op.create_index("idx_chat_trip_ts", "chat_messages", ["trip_id", "ts"], unique=False)

    op.create_table(
        "interactions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("trip_id", sa.String(length=36), nullable=True),
        sa.Column("venue_id", sa.String(length=36), nullable=True),
        sa.Column("destination", sa.String(length=160), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("liked", sa.Boolean(), nullable=False),
        sa.Column("co_traveled_with", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_interactions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.id"],
            name=op.f("fk_interactions_trip_id_trips"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["venue_id"],
            ["venue_metadata.id"],
            name=op.f("fk_interactions_venue_id_venue_metadata"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interactions")),
    )
    op.create_index(
        "idx_interactions_user_dest",
        "interactions",
        ["user_id", "destination", "category"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table("interactions")
    op.drop_table("chat_messages")
    op.drop_table("budget_splits")
    op.drop_table("budget_records")
    op.drop_table("item_votes")
    op.drop_table("itinerary_items")
    op.drop_table("trip_invitations")
    op.drop_table("trip_participants")
    op.drop_table("trips")
    op.drop_table("venue_dietary_tags")
    op.drop_table("venue_metadata")
    op.drop_table("destinations")
    op.drop_table("users")
