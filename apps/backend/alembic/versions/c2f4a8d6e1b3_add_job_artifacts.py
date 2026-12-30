"""add job artifacts

Revision ID: c2f4a8d6e1b3
Revises: b7d3e1a9c4f2
Create Date: 2026-12-23 11:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c2f4a8d6e1b3"
down_revision: str | Sequence[str] | None = "b7d3e1a9c4f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.add_column(
            sa.Column("artifact_name", sa.String(length=255), nullable=True)
        )
        batch_op.add_column(sa.Column("artifact_size", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column("artifact_sha256", sa.String(length=64), nullable=True)
        )
        batch_op.add_column(sa.Column("artifact_data", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.drop_column("artifact_data")
        batch_op.drop_column("artifact_sha256")
        batch_op.drop_column("artifact_size")
        batch_op.drop_column("artifact_name")
