"""Add IBS/CBS Phase 1 tables and fiscal profile columns

Revision ID: a1b2c3d4e617
Revises: a1b2c3d4e616
Create Date: 2026-12-14 15:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a1b2c3d4e617"
down_revision = "a1b2c3d4e616"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Tabelas oficiais versionadas e Matriz Fiscal IBS/CBS
    op.create_table(
        "ibscbs_calendario_aliquotas",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("ano", sa.Integer(), nullable=False, index=True),
        sa.Column("esfera_ou_tributo", sa.String(30), nullable=False),
        sa.Column("aliquota_referencia", sa.Numeric(8, 4), nullable=False, server_default="0"),
        sa.Column("aliquota_aplicacao", sa.Numeric(8, 4), nullable=False, server_default="0"),
        sa.Column("redutor_legal_pp", sa.Numeric(8, 4), nullable=False, server_default="0"),
        sa.Column("fator_transicao_vigente", sa.Numeric(8, 4), nullable=False, server_default="1"),
        sa.Column("dispensa_recolhimento_2026", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("ato_legal", sa.String(255)),
        sa.Column("versao", sa.String(50), nullable=False, server_default="1.0"),
        sa.Column("fonte", sa.String(150)),
        sa.Column("data_importacao", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("vigencia_inicio", sa.Date(), nullable=False),
        sa.Column("vigencia_fim", sa.Date(), nullable=True),
        sa.Column("ativo", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("observacoes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "ibscbs_cst",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("codigo", sa.String(10), nullable=False, index=True),
        sa.Column("descricao", sa.String(300), nullable=False),
        sa.Column("exige_g_ibscbs", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("exige_g_red", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("exige_g_dif", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("versao", sa.String(50), nullable=False, server_default="1.0"),
        sa.Column("fonte", sa.String(150)),
        sa.Column("data_importacao", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("vigencia_inicio", sa.Date(), nullable=False),
        sa.Column("vigencia_fim", sa.Date(), nullable=True),
        sa.Column("ativo", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "ibscbs_cclasstrib",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("cst_codigo", sa.String(10), nullable=False, index=True),
        sa.Column("codigo", sa.String(20), nullable=False, index=True),
        sa.Column("descricao", sa.String(500), nullable=False),
        sa.Column("dispositivo_legal", sa.String(255)),
        sa.Column("anexo", sa.String(100)),
        sa.Column("tipo_aliquota", sa.String(30), nullable=False, server_default="INTEGRAL"),
        sa.Column("perc_reducao_cbs", sa.Numeric(8, 4), nullable=False, server_default="0"),
        sa.Column("perc_reducao_ibs", sa.Numeric(8, 4), nullable=False, server_default="0"),
        sa.Column("permite_credito", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("grupos_xml_esperados", postgresql.JSONB(), nullable=True),
        sa.Column("versao", sa.String(50), nullable=False, server_default="1.0"),
        sa.Column("fonte", sa.String(150)),
        sa.Column("data_importacao", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("vigencia_inicio", sa.Date(), nullable=False),
        sa.Column("vigencia_fim", sa.Date(), nullable=True),
        sa.Column("ativo", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "ibscbs_cred_pres",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("codigo", sa.String(20), nullable=False, index=True),
        sa.Column("descricao", sa.String(400), nullable=False),
        sa.Column("dispositivo_legal", sa.String(255)),
        sa.Column("aliquota_ou_percentual", sa.Numeric(8, 4), nullable=False, server_default="0"),
        sa.Column("condicoes_json", postgresql.JSONB(), nullable=True),
        sa.Column("versao", sa.String(50), nullable=False, server_default="1.0"),
        sa.Column("fonte", sa.String(150)),
        sa.Column("data_importacao", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("vigencia_inicio", sa.Date(), nullable=False),
        sa.Column("vigencia_fim", sa.Date(), nullable=True),
        sa.Column("ativo", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "ibscbs_schema_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("documento_modelo", sa.String(20), nullable=False, server_default="NFE"),
        sa.Column("nota_tecnica", sa.String(100), nullable=False),
        sa.Column("versao_schema", sa.String(50), nullable=False),
        sa.Column("regra_validacao", sa.String(100)),
        sa.Column("vigencia_homologacao", sa.Date(), nullable=True),
        sa.Column("vigencia_producao", sa.Date(), nullable=True),
        sa.Column("ativo", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("observacoes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "ibscbs_fiscal_matrix",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("nome_regra", sa.String(255), nullable=False),
        sa.Column("ncm_padrao", sa.String(20), index=True),
        sa.Column("ncm_exclusoes", postgresql.JSONB(), nullable=True),
        sa.Column("nbs_codigo", sa.String(20), index=True),
        sa.Column("descricao_legal", sa.Text()),
        sa.Column("dispositivo_legal", sa.String(255)),
        sa.Column("anexo", sa.String(100)),
        sa.Column("direcao", sa.String(20), nullable=False, server_default="AMBAS"),
        sa.Column("natureza_operacao", sa.String(100)),
        sa.Column("finalidade", sa.String(50)),
        sa.Column("regime_emitente", sa.String(50)),
        sa.Column("condicao_adquirente", sa.String(80)),
        sa.Column("cst_codigo", sa.String(10), nullable=False),
        sa.Column("cclasstrib_codigo", sa.String(20), nullable=False),
        sa.Column("tratamento", sa.String(40), nullable=False, server_default="INTEGRAL"),
        sa.Column("perc_reducao_cbs", sa.Numeric(8, 4), nullable=False, server_default="0"),
        sa.Column("perc_reducao_ibs", sa.Numeric(8, 4), nullable=False, server_default="0"),
        sa.Column("c_cred_pres", sa.String(20)),
        sa.Column("exige_estorno", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("prioridade", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("versao", sa.String(50), nullable=False, server_default="1.0"),
        sa.Column("vigencia_inicio", sa.Date(), nullable=False),
        sa.Column("vigencia_fim", sa.Date(), nullable=True),
        sa.Column("ativo", sa.Boolean(), server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # 2. Extensão de CompanyTaxProfile
    op.add_column("company_tax_profiles", sa.Column("contribuinte_ibscbs", sa.Boolean(), server_default=sa.text("false")))
    op.add_column("company_tax_profiles", sa.Column("regime_apuracao_ibscbs", sa.String(40), server_default="REGULAR"))
    op.add_column("company_tax_profiles", sa.Column("optante_simples_regular_ibscbs", sa.Boolean(), server_default=sa.text("false")))
    op.add_column("company_tax_profiles", sa.Column("vigencia_opcao_ibscbs_inicio", sa.Date(), nullable=True))
    op.add_column("company_tax_profiles", sa.Column("vigencia_opcao_ibscbs_fim", sa.Date(), nullable=True))
    op.add_column("company_tax_profiles", sa.Column("municipio_ibge", sa.String(10), nullable=True))
    op.add_column("company_tax_profiles", sa.Column("cnpj_matriz_vinculo", sa.String(20), nullable=True))

    # 3. Extensão de Supplier + SupplierTaxProfile
    op.add_column("suppliers", sa.Column("crt", sa.String(5), nullable=True))
    op.add_column("suppliers", sa.Column("inscricao_estadual", sa.String(50), nullable=True))
    op.add_column("suppliers", sa.Column("municipio_ibge", sa.String(10), nullable=True))
    op.add_column("suppliers", sa.Column("contribuinte_ibscbs", sa.Boolean(), server_default=sa.text("false")))
    op.add_column("suppliers", sa.Column("forma_apuracao_ibscbs", sa.String(40), server_default="PENDENTE_COMPROVACAO"))
    op.add_column("suppliers", sa.Column("status_comprovacao_ibscbs", sa.String(30), server_default="PENDENTE_COMPROVACAO"))
    op.add_column("suppliers", sa.Column("semestre_opcao_regular", sa.String(10), nullable=True))
    op.add_column("suppliers", sa.Column("fonte_confirmacao_ibscbs", sa.String(100), nullable=True))
    op.add_column("suppliers", sa.Column("data_consulta_ibscbs", sa.DateTime(timezone=True), nullable=True))
    op.add_column("suppliers", sa.Column("cnpj_matriz_vinculo", sa.String(20), nullable=True))

    op.create_table(
        "supplier_tax_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("supplier_id", sa.String(), sa.ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("vigencia_inicio", sa.Date(), nullable=False),
        sa.Column("vigencia_fim", sa.Date(), nullable=True),
        sa.Column("crt", sa.String(5), nullable=True),
        sa.Column("regime_geral", sa.String(40), nullable=False, server_default="REGULAR"),
        sa.Column("contribuinte_ibscbs", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("forma_apuracao_ibscbs", sa.String(40), nullable=False, server_default="PENDENTE_COMPROVACAO"),
        sa.Column("semestre_opcao_regular", sa.String(10), nullable=True),
        sa.Column("status_comprovacao", sa.String(30), nullable=False, server_default="PENDENTE_COMPROVACAO"),
        sa.Column("fonte_confirmacao", sa.String(100), nullable=True),
        sa.Column("data_consulta", sa.DateTime(timezone=True), nullable=True),
        sa.Column("observacoes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )

    # 4. Extensão de Customer
    op.add_column("customers", sa.Column("inscricao_estadual", sa.String(50), nullable=True))
    op.add_column("customers", sa.Column("municipio_ibge", sa.String(10), nullable=True))
    op.add_column("customers", sa.Column("contribuinte_ibscbs", sa.Boolean(), server_default=sa.text("false")))
    op.add_column("customers", sa.Column("natureza_juridica_codigo", sa.String(20), nullable=True))
    op.add_column("customers", sa.Column("esfera_ente_publico", sa.String(30), nullable=True))
    op.add_column("customers", sa.Column("elegivel_art_144_ii", sa.Boolean(), server_default=sa.text("false")))

    # 5. Extensão de Product + ProductFiscalEvidence
    op.add_column("products", sa.Column("nbs_codigo", sa.String(20), nullable=True))
    op.create_index("ix_products_nbs_codigo", "products", ["nbs_codigo"])
    op.add_column("products", sa.Column("gtin", sa.String(20), nullable=True))
    op.add_column("products", sa.Column("unidade_tributavel", sa.String(20), nullable=True))
    op.add_column("products", sa.Column("fator_conversao_tributavel", sa.Numeric(15, 6), server_default="1"))

    op.create_table(
        "product_fiscal_evidences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("ncm_codigo", sa.String(20), nullable=True),
        sa.Column("nbs_codigo", sa.String(20), nullable=True),
        sa.Column("composicao", sa.Text(), nullable=True),
        sa.Column("aplicacao", sa.Text(), nullable=True),
        sa.Column("apresentacao", sa.String(200), nullable=True),
        sa.Column("modelo", sa.String(150), nullable=True),
        sa.Column("ficha_tecnica_url", sa.String(500), nullable=True),
        sa.Column("ato_solucao_consulta", sa.String(255), nullable=True),
        sa.Column("responsavel_validacao", sa.String(150), nullable=True),
        sa.Column("data_validacao", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="VALIDADO"),
        sa.Column("vigencia_inicio", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("vigencia_fim", sa.DateTime(timezone=True), nullable=True),
        sa.Column("observacoes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("product_fiscal_evidences")
    op.drop_column("products", "fator_conversao_tributavel")
    op.drop_column("products", "unidade_tributavel")
    op.drop_column("products", "gtin")
    op.drop_index("ix_products_nbs_codigo", table_name="products")
    op.drop_column("products", "nbs_codigo")

    op.drop_column("customers", "elegivel_art_144_ii")
    op.drop_column("customers", "esfera_ente_publico")
    op.drop_column("customers", "natureza_juridica_codigo")
    op.drop_column("customers", "contribuinte_ibscbs")
    op.drop_column("customers", "municipio_ibge")
    op.drop_column("customers", "inscricao_estadual")

    op.drop_table("supplier_tax_profiles")
    op.drop_column("suppliers", "cnpj_matriz_vinculo")
    op.drop_column("suppliers", "data_consulta_ibscbs")
    op.drop_column("suppliers", "fonte_confirmacao_ibscbs")
    op.drop_column("suppliers", "semestre_opcao_regular")
    op.drop_column("suppliers", "status_comprovacao_ibscbs")
    op.drop_column("suppliers", "forma_apuracao_ibscbs")
    op.drop_column("suppliers", "contribuinte_ibscbs")
    op.drop_column("suppliers", "municipio_ibge")
    op.drop_column("suppliers", "inscricao_estadual")
    op.drop_column("suppliers", "crt")

    op.drop_column("company_tax_profiles", "cnpj_matriz_vinculo")
    op.drop_column("company_tax_profiles", "municipio_ibge")
    op.drop_column("company_tax_profiles", "vigencia_opcao_ibscbs_fim")
    op.drop_column("company_tax_profiles", "vigencia_opcao_ibscbs_inicio")
    op.drop_column("company_tax_profiles", "optante_simples_regular_ibscbs")
    op.drop_column("company_tax_profiles", "regime_apuracao_ibscbs")
    op.drop_column("company_tax_profiles", "contribuinte_ibscbs")

    op.drop_table("ibscbs_fiscal_matrix")
    op.drop_table("ibscbs_schema_versions")
    op.drop_table("ibscbs_cred_pres")
    op.drop_table("ibscbs_cclasstrib")
    op.drop_table("ibscbs_cst")
    op.drop_table("ibscbs_calendario_aliquotas")
