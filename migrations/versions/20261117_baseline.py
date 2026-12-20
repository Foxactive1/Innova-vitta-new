"""Baseline: tabelas clínicas legadas (pré-multitenancy).

Cria as nove tabelas clínicas como existiam antes da revisão
20261118_security_tenant (sem tenant_id), para um banco vazio subir
com `flask db upgrade` do zero. Bancos legados que já têm essas
tabelas devem fazer `flask db stamp 20261117_baseline` antes do
upgrade, em vez de executar esta revisão.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261117_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "paciente",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(120), nullable=False),
        sa.Column("data_nascimento", sa.Date()),
        sa.Column("sexo", sa.String(10)),
        sa.Column("telefone", sa.String(20)),
        sa.Column("cpf", sa.String(14), unique=True),
        sa.Column("rg", sa.String(20)),
        sa.Column("endereco", sa.String()),
        sa.Column("doencas_previas", sa.String()),
        sa.Column("criado_em", sa.DateTime(timezone=True)),
        sa.Column("atualizado_em", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_paciente_cpf", "paciente", ["cpf"], unique=True)
    op.create_index("ix_paciente_nome", "paciente", ["nome"])
    op.create_table(
        "medico",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(120), nullable=False),
        sa.Column("especialidade", sa.String(100)),
        sa.Column("crm", sa.String(50), unique=True),
        sa.Column("telefone", sa.String(20)),
        sa.Column("email", sa.String(120)),
        sa.Column("horarios_disponiveis", sa.String()),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True)),
        sa.Column("atualizado_em", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_medico_ativo", "medico", ["ativo"])
    op.create_index("ix_medico_crm", "medico", ["crm"], unique=True)
    op.create_index("ix_medico_nome", "medico", ["nome"])
    op.create_table(
        "servico",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(150), nullable=False),
        sa.Column("categoria", sa.String(50), nullable=False),
        sa.Column("descricao", sa.String()),
        sa.Column("valor", sa.Numeric(10, 2), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True)),
        sa.Column("atualizado_em", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_servico_ativo", "servico", ["ativo"])
    op.create_index("ix_servico_categoria", "servico", ["categoria"])
    op.create_index("ix_servico_nome", "servico", ["nome"])
    op.create_table(
        "consulta",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tipo", sa.String(50)),
        sa.Column("data_hora", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20)),
        sa.Column("observacoes", sa.String()),
        sa.Column("motivo", sa.String()),
        sa.Column("valor", sa.Numeric(10, 2)),
        sa.Column("paciente_id", sa.Integer(), sa.ForeignKey("paciente.id")),
        sa.Column("medico_id", sa.Integer(), sa.ForeignKey("medico.id")),
        sa.Column("servico_id", sa.Integer(), sa.ForeignKey("servico.id")),
        sa.Column("criado_em", sa.DateTime(timezone=True)),
        sa.Column("atualizado_em", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_consulta_data_hora", "consulta", ["data_hora"])
    op.create_index("ix_consulta_medico_id", "consulta", ["medico_id"])
    op.create_index("ix_consulta_paciente_id", "consulta", ["paciente_id"])
    op.create_index("ix_consulta_servico_id", "consulta", ["servico_id"])
    op.create_index("ix_consulta_status", "consulta", ["status"])
    op.create_table(
        "exame",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tipo", sa.String(100), nullable=False),
        sa.Column("descricao", sa.String()),
        sa.Column("data", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resultado", sa.String()),
        sa.Column("status", sa.String(20)),
        sa.Column("valor", sa.Numeric(10, 2)),
        sa.Column("paciente_id", sa.Integer(), sa.ForeignKey("paciente.id")),
        sa.Column("medico_solicitante_id", sa.Integer(), sa.ForeignKey("medico.id")),
        sa.Column("servico_id", sa.Integer(), sa.ForeignKey("servico.id")),
        sa.Column("criado_em", sa.DateTime(timezone=True)),
        sa.Column("atualizado_em", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_exame_data", "exame", ["data"])
    op.create_index("ix_exame_medico_solicitante_id", "exame", ["medico_solicitante_id"])
    op.create_index("ix_exame_paciente_id", "exame", ["paciente_id"])
    op.create_index("ix_exame_servico_id", "exame", ["servico_id"])
    op.create_index("ix_exame_status", "exame", ["status"])
    op.create_index("ix_exame_tipo", "exame", ["tipo"])
    op.create_table(
        "atendimento",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tipo", sa.String(50)),
        sa.Column("sintomas", sa.String()),
        sa.Column("diagnostico", sa.String()),
        sa.Column("evolucao", sa.String()),
        sa.Column("prescricao", sa.String()),
        sa.Column("data", sa.DateTime(timezone=True)),
        sa.Column("paciente_id", sa.Integer(), sa.ForeignKey("paciente.id")),
        sa.Column("medico_id", sa.Integer(), sa.ForeignKey("medico.id")),
        sa.Column("consulta_id", sa.Integer(), sa.ForeignKey("consulta.id")),
        sa.Column("criado_em", sa.DateTime(timezone=True)),
        sa.Column("atualizado_em", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_atendimento_consulta_id", "atendimento", ["consulta_id"])
    op.create_index("ix_atendimento_data", "atendimento", ["data"])
    op.create_index("ix_atendimento_medico_id", "atendimento", ["medico_id"])
    op.create_index("ix_atendimento_paciente_id", "atendimento", ["paciente_id"])
    op.create_index("ix_atendimento_tipo", "atendimento", ["tipo"])
    op.create_table(
        "pagamento",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("descricao", sa.String(200)),
        sa.Column("valor", sa.Numeric(10, 2), nullable=False),
        sa.Column("data_vencimento", sa.Date()),
        sa.Column("data_pagamento", sa.Date()),
        sa.Column("status", sa.String(20)),
        sa.Column("metodo", sa.String(50)),
        sa.Column("paciente_id", sa.Integer(), sa.ForeignKey("paciente.id")),
        sa.Column("servico_id", sa.Integer(), sa.ForeignKey("servico.id")),
        sa.Column("criado_em", sa.DateTime(timezone=True)),
        sa.Column("atualizado_em", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_pagamento_data_vencimento", "pagamento", ["data_vencimento"])
    op.create_index("ix_pagamento_paciente_id", "pagamento", ["paciente_id"])
    op.create_index("ix_pagamento_servico_id", "pagamento", ["servico_id"])
    op.create_index("ix_pagamento_status", "pagamento", ["status"])
    op.create_table(
        "receita",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("medicamentos", sa.String()),
        sa.Column("observacoes", sa.String()),
        sa.Column("data_emissao", sa.DateTime(timezone=True)),
        sa.Column("paciente_id", sa.Integer(), sa.ForeignKey("paciente.id")),
        sa.Column("medico_id", sa.Integer(), sa.ForeignKey("medico.id")),
        sa.Column("atendimento_id", sa.Integer(), sa.ForeignKey("atendimento.id")),
        sa.Column("criado_em", sa.DateTime(timezone=True)),
        sa.Column("atualizado_em", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_receita_atendimento_id", "receita", ["atendimento_id"])
    op.create_index("ix_receita_data_emissao", "receita", ["data_emissao"])
    op.create_index("ix_receita_medico_id", "receita", ["medico_id"])
    op.create_index("ix_receita_paciente_id", "receita", ["paciente_id"])
    op.create_table(
        "medicamento",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nome", sa.String(200), nullable=False),
        sa.Column("principio_ativo", sa.String(500)),
        sa.Column("dosagem", sa.String(100)),
        sa.Column("forma_farmaceutica", sa.String(100)),
        sa.Column("tipo_produto", sa.String(50)),
        sa.Column("categoria_regulatoria", sa.String(100)),
        sa.Column("numero_registro_produto", sa.String(50), unique=True),
        sa.Column("data_finalizacao_processo", sa.String(20)),
        sa.Column("data_vencimento_registro", sa.String(20)),
        sa.Column("numero_processo", sa.String(50)),
        sa.Column("classe_terapeutica", sa.String(200)),
        sa.Column("fabricante", sa.String(200)),
        sa.Column("situacao_registro", sa.String(50)),
        sa.Column("descricao", sa.String()),
        sa.Column("criado_em", sa.DateTime(timezone=True)),
        sa.Column("atualizado_em", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_medicamento_nome", "medicamento", ["nome"])
    op.create_index("ix_medicamento_numero_registro_produto", "medicamento", ["numero_registro_produto"], unique=True)


def downgrade():
    op.drop_index("ix_medicamento_numero_registro_produto", table_name="medicamento")
    op.drop_index("ix_medicamento_nome", table_name="medicamento")
    op.drop_table("medicamento")
    op.drop_index("ix_receita_paciente_id", table_name="receita")
    op.drop_index("ix_receita_medico_id", table_name="receita")
    op.drop_index("ix_receita_data_emissao", table_name="receita")
    op.drop_index("ix_receita_atendimento_id", table_name="receita")
    op.drop_table("receita")
    op.drop_index("ix_pagamento_status", table_name="pagamento")
    op.drop_index("ix_pagamento_servico_id", table_name="pagamento")
    op.drop_index("ix_pagamento_paciente_id", table_name="pagamento")
    op.drop_index("ix_pagamento_data_vencimento", table_name="pagamento")
    op.drop_table("pagamento")
    op.drop_index("ix_atendimento_tipo", table_name="atendimento")
    op.drop_index("ix_atendimento_paciente_id", table_name="atendimento")
    op.drop_index("ix_atendimento_medico_id", table_name="atendimento")
    op.drop_index("ix_atendimento_data", table_name="atendimento")
    op.drop_index("ix_atendimento_consulta_id", table_name="atendimento")
    op.drop_table("atendimento")
    op.drop_index("ix_exame_tipo", table_name="exame")
    op.drop_index("ix_exame_status", table_name="exame")
    op.drop_index("ix_exame_servico_id", table_name="exame")
    op.drop_index("ix_exame_paciente_id", table_name="exame")
    op.drop_index("ix_exame_medico_solicitante_id", table_name="exame")
    op.drop_index("ix_exame_data", table_name="exame")
    op.drop_table("exame")
    op.drop_index("ix_consulta_status", table_name="consulta")
    op.drop_index("ix_consulta_servico_id", table_name="consulta")
    op.drop_index("ix_consulta_paciente_id", table_name="consulta")
    op.drop_index("ix_consulta_medico_id", table_name="consulta")
    op.drop_index("ix_consulta_data_hora", table_name="consulta")
    op.drop_table("consulta")
    op.drop_index("ix_servico_nome", table_name="servico")
    op.drop_index("ix_servico_categoria", table_name="servico")
    op.drop_index("ix_servico_ativo", table_name="servico")
    op.drop_table("servico")
    op.drop_index("ix_medico_nome", table_name="medico")
    op.drop_index("ix_medico_crm", table_name="medico")
    op.drop_index("ix_medico_ativo", table_name="medico")
    op.drop_table("medico")
    op.drop_index("ix_paciente_nome", table_name="paciente")
    op.drop_index("ix_paciente_cpf", table_name="paciente")
    op.drop_table("paciente")
