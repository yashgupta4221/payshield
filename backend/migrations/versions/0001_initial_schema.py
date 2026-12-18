"""Initial schema: payments, chargebacks, evidence files and approvals.

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("customer_id", sa.String(64), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("payment_method", sa.String(32), nullable=False),
        sa.Column("features", sa.JSON(), nullable=False),
        sa.Column("risk_score", sa.Float(), nullable=False),
        sa.Column("model_decision", sa.String(16), nullable=False),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("rules_fired", sa.JSON(), nullable=False),
        sa.Column("top_reasons", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("review_outcome", sa.String(16), nullable=True),
        sa.Column("reviewed_by", sa.String(64), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("simulated_is_fraud", sa.Integer(), nullable=True),
    )
    for column in ("created_at", "customer_id", "decision", "risk_score", "status"):
        op.create_index(f"ix_payments_{column}", "payments", [column])

    op.create_table(
        "chargebacks",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("payment_id", sa.String(32), sa.ForeignKey("payments.id"), nullable=False),
        sa.Column("reason", sa.String(32), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_by", sa.DateTime(timezone=True), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("response_text", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_chargebacks_payment_id", "chargebacks", ["payment_id"])
    op.create_index("ix_chargebacks_status", "chargebacks", ["status"])

    op.create_table(
        "chargeback_files",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("chargeback_id", sa.String(32), sa.ForeignKey("chargebacks.id"), nullable=False),
        sa.Column("evidence_item", sa.String(48), nullable=False),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.String(400), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_chargeback_files_chargeback_id", "chargeback_files", ["chargeback_id"])

    op.create_table(
        "chargeback_approvals",
        sa.Column("chargeback_id", sa.String(32), sa.ForeignKey("chargebacks.id"), primary_key=True),
        sa.Column("response_text", sa.Text(), nullable=False),
        sa.Column("approved_by", sa.String(60), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("chargeback_approvals")
    op.drop_index("ix_chargeback_files_chargeback_id", table_name="chargeback_files")
    op.drop_table("chargeback_files")
    op.drop_index("ix_chargebacks_status", table_name="chargebacks")
    op.drop_index("ix_chargebacks_payment_id", table_name="chargebacks")
    op.drop_table("chargebacks")
    for column in ("created_at", "customer_id", "decision", "risk_score", "status"):
        op.drop_index(f"ix_payments_{column}", table_name="payments")
    op.drop_table("payments")
