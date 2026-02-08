"""Initial schema - clients, appointments, usages, rate_limits

Revision ID: 001_initial
Revises: 
Create Date: 2026-01-20

This migration creates the initial database schema for FlowzyAI v5.0.
It matches the existing models exactly.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '001_initial'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create all tables for FlowzyAI v5.0"""
    
    # ==========================================================================
    # CLIENTS TABLE
    # ==========================================================================
    op.create_table(
        'clients',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('client_id', sa.String(100), nullable=False),
        sa.Column('business_name', sa.String(255), nullable=False),
        sa.Column('business_type', sa.String(50), nullable=True, server_default='general'),
        sa.Column('bot_name', sa.String(100), nullable=True, server_default='Asistent'),
        sa.Column('plan', sa.String(20), nullable=True, server_default='starter'),
        sa.Column('active', sa.Boolean(), nullable=True, server_default='1'),
        sa.Column('contact', sa.JSON(), nullable=True),
        sa.Column('schedule', sa.JSON(), nullable=True),
        sa.Column('widget_config', sa.JSON(), nullable=True),
        sa.Column('email_config', sa.JSON(), nullable=True),
        sa.Column('email_template', sa.JSON(), nullable=True),
        sa.Column('knowledge_base', sa.Text(), nullable=True, server_default=''),
        sa.Column('google_token', sa.Text(), nullable=True),
        sa.Column('calendar_config', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.Column('last_activity', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_clients_id', 'clients', ['id'], unique=False)
    op.create_index('ix_clients_client_id', 'clients', ['client_id'], unique=True)
    op.create_index('ix_clients_plan', 'clients', ['plan'], unique=False)
    op.create_index('ix_clients_active', 'clients', ['active'], unique=False)
    
    # ==========================================================================
    # APPOINTMENTS TABLE
    # ==========================================================================
    op.create_table(
        'appointments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('appointment_id', sa.String(20), nullable=False),
        sa.Column('client_id', sa.String(100), nullable=False),
        sa.Column('customer_name', sa.String(255), nullable=False),
        sa.Column('customer_email', sa.String(255), nullable=True),
        sa.Column('customer_phone', sa.String(50), nullable=True),
        sa.Column('service', sa.String(255), nullable=False),
        sa.Column('appointment_date', sa.Date(), nullable=False),
        sa.Column('appointment_time', sa.Time(), nullable=False),
        sa.Column('duration_minutes', sa.Integer(), nullable=True, server_default='60'),
        sa.Column('status', sa.String(20), nullable=True, server_default='confirmed'),
        sa.Column('calendar_event_id', sa.String(255), nullable=True),
        sa.Column('confirmation_email_sent', sa.DateTime(), nullable=True),
        sa.Column('reminder_email_sent', sa.DateTime(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('session_id', sa.String(100), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['client_id'], ['clients.client_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_appointments_id', 'appointments', ['id'], unique=False)
    op.create_index('ix_appointments_appointment_id', 'appointments', ['appointment_id'], unique=True)
    op.create_index('ix_appointments_client_id', 'appointments', ['client_id'], unique=False)
    op.create_index('ix_appointments_appointment_date', 'appointments', ['appointment_date'], unique=False)
    op.create_index('ix_appointments_status', 'appointments', ['status'], unique=False)
    op.create_index('ix_apt_client_date', 'appointments', ['client_id', 'appointment_date'], unique=False)
    op.create_index('ix_apt_status_date', 'appointments', ['status', 'appointment_date'], unique=False)
    
    # ==========================================================================
    # USAGES TABLE
    # ==========================================================================
    op.create_table(
        'usages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('client_id', sa.String(100), nullable=False),
        sa.Column('period', sa.String(7), nullable=False),
        sa.Column('messages_count', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('appointments_count', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('emails_count', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['client_id'], ['clients.client_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_usages_id', 'usages', ['id'], unique=False)
    op.create_index('ix_usages_period', 'usages', ['period'], unique=False)
    op.create_index('ix_usage_client_period', 'usages', ['client_id', 'period'], unique=True)
    
    # ==========================================================================
    # RATE LIMITS TABLE
    # ==========================================================================
    op.create_table(
        'rate_limits',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('identifier', sa.String(100), nullable=False),
        sa.Column('identifier_type', sa.String(20), nullable=True, server_default='client'),
        sa.Column('window_start', sa.DateTime(), nullable=False),
        sa.Column('window_type', sa.String(10), nullable=True, server_default='minute'),
        sa.Column('request_count', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('last_message_hash', sa.String(64), nullable=True),
        sa.Column('repeated_message_count', sa.Integer(), nullable=True, server_default='0'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_rate_limits_id', 'rate_limits', ['id'], unique=False)
    op.create_index('ix_rate_limits_identifier', 'rate_limits', ['identifier'], unique=False)
    op.create_index('ix_ratelimit_identifier_window', 'rate_limits', ['identifier', 'window_start', 'window_type'], unique=False)


def downgrade() -> None:
    """Drop all tables"""
    op.drop_table('rate_limits')
    op.drop_table('usages')
    op.drop_table('appointments')
    op.drop_table('clients')
