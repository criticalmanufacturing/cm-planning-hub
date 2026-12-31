"""release plans must have an owner and can be shared; deleting a user deletes their plans

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-31
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OWNER_FK = "fk_release_plans_owner_id_users"


def upgrade() -> None:
    """Make `release_plans.owner_id` required and cascading, and create
    `release_plan_shares` (empty: existing plans start unshared).

    Raises:
        RuntimeError: some plans have no owner; nothing is changed.
    """
    if not context.is_offline_mode():  # a generated SQL script cannot count rows
        _refuse_unowned_plans()
    op.alter_column("release_plans", "owner_id", existing_type=sa.Integer(), nullable=False)
    _replace_owner_fk("CASCADE")
    _create_shares_table()


def _create_shares_table() -> None:
    op.create_table(
        "release_plan_shares",
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("release_plans.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "access",
            sa.Enum(
                "read",
                "write",
                name="ck_release_plan_shares_access",
                native_enum=False,
                create_constraint=True,
                length=None,
            ),
            nullable=False,
        ),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_release_plan_shares_user_id", "release_plan_shares", ["user_id"])


def _refuse_unowned_plans() -> None:
    count = op.get_bind().execute(sa.text("SELECT count(*) FROM release_plans WHERE owner_id IS NULL")).scalar_one()
    if count:
        raise RuntimeError(
            f"Cannot upgrade the database: {count} release plan(s) have no owner. In the release_plans table, "
            "set owner_id to the id of a user (users table) or delete those rows, then start the server again. "
            "Nothing was changed."
        )


def downgrade() -> None:
    op.drop_table("release_plan_shares")
    _replace_owner_fk("SET NULL")
    op.alter_column("release_plans", "owner_id", existing_type=sa.Integer(), nullable=True)


def _replace_owner_fk(ondelete: str) -> None:
    op.drop_constraint(OWNER_FK, "release_plans", type_="foreignkey")
    op.create_foreign_key(OWNER_FK, "release_plans", "users", ["owner_id"], ["id"], ondelete=ondelete)
