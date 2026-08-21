"""Add vertical to clients

Revision ID: 009_add_vertical_to_clients
Revises: 008_add_appt_slot_unique
Create Date: 2026-08-21

D42 (S22, professional-advice deflection): the client's vertical decides
which guardrail applies to a request the bot isn't qualified to answer.
D23's medical guardrail (symptom vocabulary) is correct for a dental or
dermatology client but actively wrong for an auto-service or notary
client asking "e grav?" about a clutch or a contract clause - that
message hit D23's own symptom-adjacent phrase list and produced a
medical deflection at a business with no medical staff at all.

Nullable, no server default: a missing/absent value must fail safe to
health-sensitive (a missed medical deflection is a clinic's bot
practising medicine without a licence; a false one only costs an
awkward reply) - see app/services/ai_service.py::is_health_vertical().
Existing rows all migrate to NULL, which is exactly the fail-safe
starting point for every client onboarded before this column existed.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '009_add_vertical_to_clients'
down_revision: Union[str, None] = '008_add_appt_slot_unique'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'clients',
        sa.Column('vertical', sa.String(length=50), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('clients', 'vertical')
