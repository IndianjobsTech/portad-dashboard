"""add job attempts

Revision ID: b7d3e1a9c4f2
Revises: f9bb745051c9
Create Date: 2026-12-23 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7d3e1a9c4f2"
down_revision: str | Sequence[str] | None = "f9bb745051c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.add_column(
            sa.Column(
                "attempts_exhausted",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("attempts", sa.Integer(), server_default="0", nullable=False)
        )
        batch_op.create_check_constraint(
            op.f("ck_jobs_attempts_range"),
            "attempts >= 0 AND attempts <= 3",
        )


def downgrade() -> None:
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.drop_constraint(op.f("ck_jobs_attempts_range"), type_="check")
        batch_op.drop_column("attempts")
        batch_op.drop_column("attempts_exhausted")
