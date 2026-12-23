"""accounts, booking owners, admin edits and query indexes

Additive: the previous release keeps working on this schema, so a deploy or a rollback needs no downtime.

* idempotency_keys.key is the primary key since 0001, which already is a unique index. No second one is added.
* ix_journeys_destination_difficulty starts with destination_slug, so it replaces ix_journeys_destination_slug.
* The tables are tiny. On a big live table, use CREATE INDEX CONCURRENTLY so bookings aren't blocked meanwhile.

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('users',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('email', sa.String(length=254), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('role', sa.String(length=16), server_default='USER', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("role IN ('USER','ADMIN')", name='ck_users_role'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email'),
    )
    op.create_table('refresh_tokens',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('family_id', sa.Uuid(), nullable=False),
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('token_hash'),
    )
    op.create_index('ix_refresh_tokens_user_id', 'refresh_tokens', ['user_id'])
    op.create_index('ix_refresh_tokens_family_id', 'refresh_tokens', ['family_id'])

    op.add_column('journeys', sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('bookings', sa.Column('user_id', sa.Uuid(), nullable=True))
    op.create_foreign_key('fk_bookings_user_id', 'bookings', 'users', ['user_id'], ['id'], ondelete='SET NULL')

    op.create_index('ix_bookings_user_created', 'bookings', ['user_id', 'created_at'])
    op.create_index('ix_journeys_destination_difficulty', 'journeys', ['destination_slug', 'difficulty'])
    op.drop_index('ix_journeys_destination_slug', table_name='journeys')


def downgrade() -> None:
    op.create_index('ix_journeys_destination_slug', 'journeys', ['destination_slug'])
    op.drop_index('ix_journeys_destination_difficulty', table_name='journeys')
    op.drop_index('ix_bookings_user_created', table_name='bookings')
    op.drop_constraint('fk_bookings_user_id', 'bookings', type_='foreignkey')
    op.drop_column('bookings', 'user_id')
    op.drop_column('journeys', 'edited_at')
    op.drop_table('refresh_tokens')
    op.drop_table('users')
