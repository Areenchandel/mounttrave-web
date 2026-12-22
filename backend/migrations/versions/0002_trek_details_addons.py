"""trek details, add-ons and catalogue regions

Additive only: existing journeys, departures (seat counts) and bookings are kept.
Run `python -m app.seed` afterwards to fill the new catalogue columns.

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

EMPTY_LIST, EMPTY_OBJ = sa.text("'[]'"), sa.text("'{}'")
JOURNEY_COLUMNS = ('tagline', 'duration_label', 'best_season', 'seasons', 'distance_km', 'effort', 'excludes', 'packing')


def upgrade() -> None:
    op.add_column('destinations', sa.Column('featured', sa.Boolean(), server_default=sa.text('true'), nullable=False))

    op.add_column('journeys', sa.Column('tagline', sa.String(length=80), server_default='', nullable=False))
    op.add_column('journeys', sa.Column('duration_label', sa.String(length=20), nullable=True))
    op.add_column('journeys', sa.Column('best_season', sa.String(length=60), server_default='', nullable=False))
    op.add_column('journeys', sa.Column('seasons', JSONB(), server_default=EMPTY_LIST, nullable=False))
    op.add_column('journeys', sa.Column('distance_km', sa.Integer(), nullable=True))
    op.add_column('journeys', sa.Column('effort', JSONB(), server_default=EMPTY_OBJ, nullable=False))
    op.add_column('journeys', sa.Column('excludes', JSONB(), server_default=EMPTY_LIST, nullable=False))
    op.add_column('journeys', sa.Column('packing', JSONB(), server_default=EMPTY_LIST, nullable=False))
    op.execute("UPDATE journeys SET difficulty = 'Challenging' WHERE difficulty = 'Hard'")

    op.create_table('addons',
        sa.Column('slug', sa.String(length=40), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('blurb', sa.String(length=200), nullable=False),
        sa.Column('price', sa.Integer(), nullable=False),
        sa.Column('unit', sa.String(length=16), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.CheckConstraint("unit IN ('guest','guest_day')", name='ck_addons_unit'),
        sa.CheckConstraint('price >= 0', name='ck_addons_price_nonneg'),
        sa.PrimaryKeyConstraint('slug'),
    )
    op.add_column('bookings', sa.Column('addons', JSONB(), server_default=EMPTY_LIST, nullable=False))


def downgrade() -> None:
    op.drop_column('bookings', 'addons')
    op.drop_table('addons')
    op.execute("UPDATE journeys SET difficulty = 'Hard' WHERE difficulty = 'Challenging'")
    for name in reversed(JOURNEY_COLUMNS):
        op.drop_column('journeys', name)
    op.drop_column('destinations', 'featured')
