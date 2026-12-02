"""Reconcile ORM-to-migration schema parity (14 check constraints and 23 non-redundant indexes)

Revision ID: 0004_core_schema_parity
Revises: 0003_add_trip_finalized_at
Create Date: 2026-12-01 09:20:00

Notes:
- Additive-only, non-destructive parity migration reconciling accidental omissions from
  0001_initial_schema against the SQLAlchemy ORM models.
- Intentionally excludes 8 single-column indexes already covered by leftmost prefixes of
  composite B-tree indexes, and preserves the 6 named UniqueConstraints (uq_*) from 0001
  to avoid duplicate B-tree indexes in PostgreSQL.
- Does NOT add PostGIS geometry or pgvector columns (deferred to future milestone).
- Uses batch_alter_table for check constraints so PostgreSQL executes native
  ALTER TABLE ADD/DROP CONSTRAINT while SQLite test runs remain fully compatible.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0004_core_schema_parity"
down_revision: Union[str, None] = "0003_add_trip_finalized_at"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. Restore 14 missing ORM CheckConstraints across 6 tables
    # -------------------------------------------------------------------------
    with op.batch_alter_table("trip_participants") as batch_op:
        batch_op.create_check_constraint(
            op.f("ck_trip_participants_non_negative_personal_ceiling"),
            "personal_budget_ceiling IS NULL OR personal_budget_ceiling >= 0",
        )

    with op.batch_alter_table("trip_invitations") as batch_op:
        batch_op.create_check_constraint(
            op.f("ck_trip_invitations_valid_invitation_assigned_role"),
            "assigned_role IN ('viewer', 'planner', 'leader')",
        )
        batch_op.create_check_constraint(
            op.f("ck_trip_invitations_valid_invitation_status"),
            "status IN ('pending', 'accepted', 'declined', 'expired', 'revoked')",
        )

    with op.batch_alter_table("itinerary_items") as batch_op:
        batch_op.create_check_constraint(
            op.f("ck_itinerary_items_valid_item_lifecycle_stage"),
            "lifecycle_stage IN ('drafting', 'voting', 'locked')",
        )
        batch_op.create_check_constraint(
            op.f("ck_itinerary_items_valid_item_split_type"),
            "split_type IN ('even', 'weighted', 'custom')",
        )
        batch_op.create_check_constraint(
            op.f("ck_itinerary_items_non_negative_day_index"),
            "day_index >= 0",
        )
        batch_op.create_check_constraint(
            op.f("ck_itinerary_items_positive_position_version"),
            "position_version >= 1",
        )
        batch_op.create_check_constraint(
            op.f("ck_itinerary_items_valid_item_time_slot"),
            "start_time < end_time",
        )

    with op.batch_alter_table("budget_records") as batch_op:
        batch_op.create_check_constraint(
            op.f("ck_budget_records_valid_budget_record_type"),
            "record_type IN ('allocation', 'expense', 'adjustment')",
        )
        batch_op.create_check_constraint(
            op.f("ck_budget_records_valid_budget_record_split_type"),
            "split_type IN ('even', 'weighted', 'custom')",
        )
        batch_op.create_check_constraint(
            op.f("ck_budget_records_non_negative_budget_record_amount"),
            "total_amount >= 0",
        )

    with op.batch_alter_table("budget_splits") as batch_op:
        batch_op.create_check_constraint(
            op.f("ck_budget_splits_non_negative_split_amount"),
            "allocated_amount >= 0",
        )
        batch_op.create_check_constraint(
            op.f("ck_budget_splits_positive_split_weight"),
            "weight_used > 0",
        )

    with op.batch_alter_table("chat_messages") as batch_op:
        batch_op.create_check_constraint(
            op.f("ck_chat_messages_valid_chat_msg_type"),
            "msg_type IN ('chat', 'ai_answer', 'system', 'conflict')",
        )

    # -------------------------------------------------------------------------
    # 2. Add 23 non-redundant missing ORM Indexes across 11 tables
    # -------------------------------------------------------------------------
    # venue_metadata
    op.create_index(
        op.f("ix_venue_metadata_destination_id"),
        "venue_metadata",
        ["destination_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_venue_metadata_category"),
        "venue_metadata",
        ["category"],
        unique=False,
    )

    # venue_dietary_tags
    op.create_index(
        op.f("ix_venue_dietary_tags_tag"),
        "venue_dietary_tags",
        ["tag"],
        unique=False,
    )

    # trips
    op.create_index(
        op.f("ix_trips_destination_id"),
        "trips",
        ["destination_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_trips_destination"),
        "trips",
        ["destination"],
        unique=False,
    )
    op.create_index(
        op.f("ix_trips_status"),
        "trips",
        ["status"],
        unique=False,
    )

    # trip_participants
    op.create_index(
        op.f("ix_trip_participants_user_id"),
        "trip_participants",
        ["user_id"],
        unique=False,
    )

    # trip_invitations
    op.create_index(
        "ix_trip_invitations_trip_status",
        "trip_invitations",
        ["trip_id", "status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_trip_invitations_invitee_email"),
        "trip_invitations",
        ["invitee_email"],
        unique=False,
    )

    # itinerary_items
    op.create_index(
        op.f("ix_itinerary_items_venue_id"),
        "itinerary_items",
        ["venue_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_itinerary_items_pinned_by_user_id"),
        "itinerary_items",
        ["pinned_by_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_itinerary_items_lifecycle_stage"),
        "itinerary_items",
        ["lifecycle_stage"],
        unique=False,
    )

    # item_votes
    op.create_index(
        op.f("ix_item_votes_user_id"),
        "item_votes",
        ["user_id"],
        unique=False,
    )

    # budget_records
    op.create_index(
        "ix_budget_records_trip_category",
        "budget_records",
        ["trip_id", "category"],
        unique=False,
    )
    op.create_index(
        op.f("ix_budget_records_itinerary_item_id"),
        "budget_records",
        ["itinerary_item_id"],
        unique=False,
    )

    # budget_splits
    op.create_index(
        "ix_budget_splits_user_item",
        "budget_splits",
        ["user_id", "itinerary_item_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_budget_splits_budget_record_id"),
        "budget_splits",
        ["budget_record_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_budget_splits_itinerary_item_id"),
        "budget_splits",
        ["itinerary_item_id"],
        unique=False,
    )

    # chat_messages
    op.create_index(
        op.f("ix_chat_messages_user_id"),
        "chat_messages",
        ["user_id"],
        unique=False,
    )

    # interactions
    op.create_index(
        op.f("ix_interactions_trip_id"),
        "interactions",
        ["trip_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_interactions_venue_id"),
        "interactions",
        ["venue_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_interactions_destination"),
        "interactions",
        ["destination"],
        unique=False,
    )
    op.create_index(
        op.f("ix_interactions_category"),
        "interactions",
        ["category"],
        unique=False,
    )


def downgrade() -> None:
    # -------------------------------------------------------------------------
    # 1. Drop only the 23 indexes introduced by revision 0004
    # -------------------------------------------------------------------------
    op.drop_index(op.f("ix_interactions_category"), table_name="interactions")
    op.drop_index(op.f("ix_interactions_destination"), table_name="interactions")
    op.drop_index(op.f("ix_interactions_venue_id"), table_name="interactions")
    op.drop_index(op.f("ix_interactions_trip_id"), table_name="interactions")

    op.drop_index(op.f("ix_chat_messages_user_id"), table_name="chat_messages")

    op.drop_index(op.f("ix_budget_splits_itinerary_item_id"), table_name="budget_splits")
    op.drop_index(op.f("ix_budget_splits_budget_record_id"), table_name="budget_splits")
    op.drop_index("ix_budget_splits_user_item", table_name="budget_splits")

    op.drop_index(op.f("ix_budget_records_itinerary_item_id"), table_name="budget_records")
    op.drop_index("ix_budget_records_trip_category", table_name="budget_records")

    op.drop_index(op.f("ix_item_votes_user_id"), table_name="item_votes")

    op.drop_index(op.f("ix_itinerary_items_lifecycle_stage"), table_name="itinerary_items")
    op.drop_index(op.f("ix_itinerary_items_pinned_by_user_id"), table_name="itinerary_items")
    op.drop_index(op.f("ix_itinerary_items_venue_id"), table_name="itinerary_items")

    op.drop_index(op.f("ix_trip_invitations_invitee_email"), table_name="trip_invitations")
    op.drop_index("ix_trip_invitations_trip_status", table_name="trip_invitations")

    op.drop_index(op.f("ix_trip_participants_user_id"), table_name="trip_participants")

    op.drop_index(op.f("ix_trips_status"), table_name="trips")
    op.drop_index(op.f("ix_trips_destination"), table_name="trips")
    op.drop_index(op.f("ix_trips_destination_id"), table_name="trips")

    op.drop_index(op.f("ix_venue_dietary_tags_tag"), table_name="venue_dietary_tags")

    op.drop_index(op.f("ix_venue_metadata_category"), table_name="venue_metadata")
    op.drop_index(op.f("ix_venue_metadata_destination_id"), table_name="venue_metadata")

    # -------------------------------------------------------------------------
    # 2. Drop only the 14 check constraints introduced by revision 0004
    # -------------------------------------------------------------------------
    with op.batch_alter_table("chat_messages") as batch_op:
        batch_op.drop_constraint(
            op.f("ck_chat_messages_valid_chat_msg_type"), type_="check"
        )

    with op.batch_alter_table("budget_splits") as batch_op:
        batch_op.drop_constraint(
            op.f("ck_budget_splits_positive_split_weight"), type_="check"
        )
        batch_op.drop_constraint(
            op.f("ck_budget_splits_non_negative_split_amount"), type_="check"
        )

    with op.batch_alter_table("budget_records") as batch_op:
        batch_op.drop_constraint(
            op.f("ck_budget_records_non_negative_budget_record_amount"), type_="check"
        )
        batch_op.drop_constraint(
            op.f("ck_budget_records_valid_budget_record_split_type"), type_="check"
        )
        batch_op.drop_constraint(
            op.f("ck_budget_records_valid_budget_record_type"), type_="check"
        )

    with op.batch_alter_table("itinerary_items") as batch_op:
        batch_op.drop_constraint(
            op.f("ck_itinerary_items_valid_item_time_slot"), type_="check"
        )
        batch_op.drop_constraint(
            op.f("ck_itinerary_items_positive_position_version"), type_="check"
        )
        batch_op.drop_constraint(
            op.f("ck_itinerary_items_non_negative_day_index"), type_="check"
        )
        batch_op.drop_constraint(
            op.f("ck_itinerary_items_valid_item_split_type"), type_="check"
        )
        batch_op.drop_constraint(
            op.f("ck_itinerary_items_valid_item_lifecycle_stage"), type_="check"
        )

    with op.batch_alter_table("trip_invitations") as batch_op:
        batch_op.drop_constraint(
            op.f("ck_trip_invitations_valid_invitation_status"), type_="check"
        )
        batch_op.drop_constraint(
            op.f("ck_trip_invitations_valid_invitation_assigned_role"), type_="check"
        )

    with op.batch_alter_table("trip_participants") as batch_op:
        batch_op.drop_constraint(
            op.f("ck_trip_participants_non_negative_personal_ceiling"), type_="check"
        )
