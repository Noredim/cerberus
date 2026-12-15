"""Add Apuracao Assistida Gerencial tables (RFB CBS & CGIBS IBS)

Revision ID: a1b2c3d4e621
Revises: a1b2c3d4e620
Create Date: 2026-12-14 17:20:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a1b2c3d4e621"
down_revision = "a1b2c3d4e620"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ibscbs_assisted_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fiscal_document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nfe_analysis_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("access_key", sa.String(length=44), nullable=False),
        sa.Column("numero_nf", sa.String(length=20), nullable=True),
        sa.Column("serie", sa.String(length=10), nullable=True),
        sa.Column("dh_emi", sa.DateTime(timezone=True), nullable=True),
        sa.Column("competencia", sa.String(length=7), nullable=True),
        sa.Column("perspectiva", sa.String(length=10), nullable=False),
        sa.Column("estabelecimento_cnpj", sa.String(length=14), nullable=False),
        sa.Column("contraparte_cnpj", sa.String(length=14), nullable=True),
        sa.Column("contraparte_nome", sa.String(length=255), nullable=True),
        sa.Column("supplier_profile_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("perfil_tributario_codigo", sa.String(length=40), nullable=True),
        sa.Column("xml_cbs", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("xml_ibs", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("cerberus_cbs", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("cerberus_ibs", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("credito_estimado_cbs", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("credito_estimado_ibs", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("cbs_oficial_a_apropriar", sa.Numeric(18, 2), nullable=True),
        sa.Column("cbs_oficial_disponivel", sa.Numeric(18, 2), nullable=True),
        sa.Column("cbs_oficial_utilizado", sa.Numeric(18, 2), nullable=True),
        sa.Column("cbs_debito_aberto", sa.Numeric(18, 2), nullable=True),
        sa.Column("cbs_debito_extinto", sa.Numeric(18, 2), nullable=True),
        sa.Column("ibs_oficial_a_apropriar", sa.Numeric(18, 2), nullable=True),
        sa.Column("ibs_oficial_disponivel", sa.Numeric(18, 2), nullable=True),
        sa.Column("ibs_oficial_utilizado", sa.Numeric(18, 2), nullable=True),
        sa.Column("ibs_debito_aberto", sa.Numeric(18, 2), nullable=True),
        sa.Column("ibs_debito_extinto", sa.Numeric(18, 2), nullable=True),
        sa.Column("sync_status", sa.String(length=25), nullable=False, server_default="AGUARDANDO"),
        sa.Column("cbs_situacao_oficial", sa.String(length=40), nullable=False, server_default="AGUARDANDO_RETORNO"),
        sa.Column("ibs_situacao_oficial", sa.String(length=40), nullable=False, server_default="AGUARDANDO_RETORNO"),
        sa.Column("conciliacao_status", sa.String(length=30), nullable=False, server_default="AGUARDANDO_RETORNO"),
        sa.Column("valor_divergente_cbs", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("valor_divergente_ibs", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("cobertura_incompleta", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("ultima_atualizacao_oficial_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ultima_sincronizacao_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ultimo_erro_sync", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["fiscal_document_id"], ["fiscal_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "company_id", "access_key", name="uq_ibscbs_assisted_doc_company_key"),
    )
    op.create_index("ix_ibscbs_assisted_docs_comp", "ibscbs_assisted_documents", ["company_id", "competencia"])
    op.create_index("ix_ibscbs_assisted_docs_key", "ibscbs_assisted_documents", ["access_key"])

    op.create_table(
        "ibscbs_sync_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("esfera", sa.String(length=20), nullable=False),
        sa.Column("ambiente", sa.String(length=20), nullable=False, server_default="HOMOLOGACAO"),
        sa.Column("operacao", sa.String(length=40), nullable=False),
        sa.Column("ticket_rfb", sa.String(length=150), nullable=True),
        sa.Column("correlation_id_cgibs", sa.String(length=150), nullable=True),
        sa.Column("status", sa.String(length=25), nullable=False, server_default="PENDENTE"),
        sa.Column("partes_esperadas", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("partes_baixadas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("partes_importadas", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("partes_com_falha", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("parts_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("data_inicio_janela", sa.DateTime(timezone=True), nullable=True),
        sa.Column("data_fim_janela", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("mensagem_erro", sa.Text(), nullable=True),
        sa.Column("iniciado_por", sa.String(length=150), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "ibscbs_official_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sync_job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("esfera", sa.String(length=20), nullable=False),
        sa.Column("origem", sa.String(length=30), nullable=False),
        sa.Column("nome_arquivo", sa.String(length=255), nullable=False),
        sa.Column("parte_numero", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("tamanho_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("conteudo_raw", sa.Text(), nullable=False),
        sa.Column("status_processamento", sa.String(length=25), nullable=False, server_default="PENDENTE"),
        sa.Column("erro_detalhe", sa.Text(), nullable=True),
        sa.Column("importado_por", sa.String(length=150), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sync_job_id"], ["ibscbs_sync_jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "ibscbs_assisted_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assisted_document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("access_key", sa.String(length=44), nullable=True),
        sa.Column("tributo_esfera", sa.String(length=10), nullable=False),
        sa.Column("origem", sa.String(length=40), nullable=False),
        sa.Column("tipo_movimento", sa.String(length=40), nullable=False),
        sa.Column("competencia", sa.String(length=7), nullable=True),
        sa.Column("data_evento", sa.DateTime(timezone=True), nullable=True),
        sa.Column("data_referencia_saldo", sa.Date(), nullable=True),
        sa.Column("valor", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("identificador_oficial", sa.String(length=120), nullable=False),
        sa.Column("arquivo_origem_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("contraparte_cnpj", sa.String(length=14), nullable=True),
        sa.Column("contraparte_nome", sa.String(length=255), nullable=True),
        sa.Column("payload_resumo", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("vinculado_manual_por", sa.String(length=150), nullable=True),
        sa.Column("vinculado_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["arquivo_origem_id"], ["ibscbs_official_files.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["assisted_document_id"], ["ibscbs_assisted_documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "company_id", "tributo_esfera", "identificador_oficial", name="uq_ibscbs_assisted_ev_id"),
    )

    op.create_table(
        "ibscbs_assisted_guides",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tributo_esfera", sa.String(length=10), nullable=False),
        sa.Column("modalidade", sa.String(length=20), nullable=False),
        sa.Column("numero_guia", sa.String(length=80), nullable=True),
        sa.Column("identificador_oficial", sa.String(length=120), nullable=False),
        sa.Column("competencia", sa.String(length=7), nullable=True),
        sa.Column("vencimento", sa.Date(), nullable=True),
        sa.Column("valor_principal", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("juros", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("multa", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("valor_total", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("data_arrecadacao", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status_guia", sa.String(length=35), nullable=False, server_default="AGUARDANDO_CONFIRMACAO"),
        sa.Column("arquivo_origem_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["arquivo_origem_id"], ["ibscbs_official_files.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "company_id", "tributo_esfera", "identificador_oficial", name="uq_ibscbs_guide_id"),
    )

    op.create_table(
        "ibscbs_assisted_guide_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("guide_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("assisted_document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("access_key", sa.String(length=44), nullable=True),
        sa.Column("valor_vinculado", sa.Numeric(18, 2), nullable=False, server_default="0"),
        sa.Column("perspectiva", sa.String(length=20), nullable=True),
        sa.ForeignKeyConstraint(["assisted_document_id"], ["ibscbs_assisted_documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["guide_id"], ["ibscbs_assisted_guides.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "ibscbs_connector_configs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("esfera", sa.String(length=20), nullable=False),
        sa.Column("ambiente", sa.String(length=20), nullable=False, server_default="HOMOLOGACAO"),
        sa.Column("cnpj_base", sa.String(length=8), nullable=True),
        sa.Column("client_id", sa.String(length=255), nullable=True),
        sa.Column("client_secret_enc", sa.Text(), nullable=True),
        sa.Column("token_contrib_enc", sa.Text(), nullable=True),
        sa.Column("certificado_pfx_enc", sa.Text(), nullable=True),
        sa.Column("certificado_senha_enc", sa.Text(), nullable=True),
        sa.Column("ativo", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("configuracao_pendente", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("ultimo_sucesso_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ultimo_erro", sa.Text(), nullable=True),
        sa.Column("updated_by", sa.String(length=150), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "company_id", "esfera", "ambiente", name="uq_ibscbs_connector_cfg"),
    )


def downgrade() -> None:
    op.drop_table("ibscbs_connector_configs")
    op.drop_table("ibscbs_assisted_guide_items")
    op.drop_table("ibscbs_assisted_guides")
    op.drop_table("ibscbs_assisted_events")
    op.drop_table("ibscbs_official_files")
    op.drop_table("ibscbs_sync_jobs")
    op.drop_index("ix_ibscbs_assisted_docs_key", table_name="ibscbs_assisted_documents")
    op.drop_index("ix_ibscbs_assisted_docs_comp", table_name="ibscbs_assisted_documents")
    op.drop_table("ibscbs_assisted_documents")
