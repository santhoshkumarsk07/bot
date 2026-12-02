"""chart desk manual trades: source + auto-exit levels

Revision ID: a1c2e3f4b5d6
Revises: d818bf68a584
Create Date: 2026-12-02 12:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1c2e3f4b5d6'
down_revision: Union[str, Sequence[str], None] = 'd818bf68a584'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('option_trades', schema=None) as batch_op:
        batch_op.add_column(sa.Column('source', sa.String(length=10),
                                      nullable=False, server_default='engine'))
        batch_op.add_column(sa.Column('target_premium', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('stop_premium', sa.Float(), nullable=True))
        batch_op.create_index(batch_op.f('ix_option_trades_source'), ['source'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('option_trades', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_option_trades_source'))
        batch_op.drop_column('stop_premium')
        batch_op.drop_column('target_premium')
        batch_op.drop_column('source')
