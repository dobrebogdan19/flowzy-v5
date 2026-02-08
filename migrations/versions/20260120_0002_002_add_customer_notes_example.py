"""Add customer_notes column to appointments

Revision ID: 002_add_customer_notes
Revises: 001_initial
Create Date: 2026-01-20

EXEMPLU DE MIGRAȚIE - Folosește acest template când vrei să adaugi coloane noi.

Cum să creezi o migrație nouă:
1. Modifică modelul în app/models/
2. Rulează: alembic revision --autogenerate -m "descriere scurtă"
3. Verifică fișierul generat în migrations/versions/
4. Rulează: alembic upgrade head
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '002_add_customer_notes'
down_revision: Union[str, None] = '001_initial'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Adaugă coloana customer_notes la tabelul appointments.
    
    NOTĂ: Aceasta e o migrație exemplu - decomentează dacă vrei să o folosești.
    """
    # op.add_column('appointments', 
    #     sa.Column('customer_notes', sa.Text(), nullable=True)
    # )
    pass


def downgrade() -> None:
    """
    Elimină coloana customer_notes din tabelul appointments.
    """
    # op.drop_column('appointments', 'customer_notes')
    pass
