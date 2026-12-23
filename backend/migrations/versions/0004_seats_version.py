"""a version number for seat counts, for live updates

Additive: the previous release keeps working on this schema. Postgres adds a column with a constant default
without rewriting the table.

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('departures', sa.Column('seats_version', sa.Integer(), server_default='0', nullable=False))


def downgrade() -> None:
    op.drop_column('departures', 'seats_version')
