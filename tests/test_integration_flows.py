"""Testes de integração dos fluxos clínicos completos (HTTP, via test_client).

Cobrem login, RBAC por perfil, isolamento multitenant, agendamento com
conflito, atendimento + receita automática, auditoria append-only e rate
limit de login. Usuários e clínicas são criados no próprio teste, com senha
de teste; nenhuma credencial real é usada.

Banco: TEST_DATABASE_URL quando definido (job PostgreSQL do CI), senão um
SQLite temporário em arquivo (arquivo, e não memória, porque a auditoria
grava em conexão independente).
"""

import os
from datetime import timedelta

os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-not-used-in-production")

import pytest
from flask import g
from sqlalchemy.pool import NullPool
from werkzeug.security import generate_password_hash

from config import normalize_database_url
from core.models import (
    Atendimento,
    AuditLog,
    ClinicMembership,
    Consulta,
    Medico,
    Paciente,
    Receita,
    Servico,
    Tenant,
    User,
    db,
)
from core.time import local_now

PASSWORD = "senha-de-teste-123"
ROLES = ["admin", "medico", "recepcao", "financeiro", "auditor"]


def _database_uri(tmp_path):
    return normalize_database_url(os.environ.get("TEST_DATABASE_URL")) or f"sqlite:///{tmp_path / 'vitta-test.db'}"


def _make_app(tmp_path, csrf=False):
    from app import create_app

    class TestConfig:
        SECRET_KEY = "test-secret-key-that-is-not-used-in-production"
        SQLALCHEMY_DATABASE_URI = _database_uri(tmp_path)
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        RATELIMIT_STORAGE_URI = "memory://"
        WTF_CSRF_ENABLED = csrf
        TESTING = True
        SESSION_COOKIE_SECURE = False
        # Sem pool: no PostgreSQL, conexões ociosas de requests anteriores
        # seguram locks e o drop_all do teardown trava esperando.
        SQLALCHEMY_ENGINE_OPTIONS = {"poolclass": NullPool}

    return create_app(TestConfig)


def _seed(app):
    """Duas clínicas, um usuário por perfil na A, admin na B, dados clínicos."""
    with app.app_context():
        db.drop_all()
        db.create_all()
        clinic_a = Tenant(nome="Clínica A", slug="clinica-a")
        clinic_b = Tenant(nome="Clínica B", slug="clinica-b")
        db.session.add_all([clinic_a, clinic_b])
        db.session.flush()

        password_hash = generate_password_hash(PASSWORD, method="pbkdf2:sha256:1000")
        users = {}
        for role in ROLES:
            user = User(
                username=f"{role}_a",
                email=f"{role}@clinica-a.test",
                password_hash=password_hash,
                ativo=True,
            )
            user.memberships.append(
                ClinicMembership(tenant=clinic_a, role=role, padrao=True, ativo=True)
            )
            db.session.add(user)
            users[role] = user
        admin_b = User(
            username="admin_b",
            email="admin@clinica-b.test",
            password_hash=password_hash,
            ativo=True,
        )
        admin_b.memberships.append(
            ClinicMembership(tenant=clinic_b, role="admin", padrao=True, ativo=True)
        )
        db.session.add(admin_b)

        patient_a = Paciente(nome="Paciente Alfa", tenant_id=clinic_a.id)
        patient_b = Paciente(nome="Paciente Beta", tenant_id=clinic_b.id)
        doctor_a = Medico(nome="Dra. Alfa", especialidade="Clínica geral",
                          crm="CRM-A1", ativo=True, tenant_id=clinic_a.id)
        doctor_b = Medico(nome="Dr. Beta", especialidade="Clínica geral",
                          crm="CRM-B1", ativo=True, tenant_id=clinic_b.id)
        service_a = Servico(nome="Consulta clínica", categoria="consulta",
                            valor=200, ativo=True, tenant_id=clinic_a.id)
        db.session.add_all([patient_a, patient_b, doctor_a, doctor_b, service_a])
        db.session.commit()
        return {
            "clinic_a": clinic_a.id,
            "clinic_b": clinic_b.id,
            "patient_a": patient_a.id,
            "patient_b": patient_b.id,
            "doctor_a": doctor_a.id,
            "doctor_b": doctor_b.id,
            "service_a": service_a.id,
        }


@pytest.fixture()
def seeded(tmp_path):
    app = _make_app(tmp_path)
    ids = _seed(app)
    yield app, ids
    with app.app_context():
        db.session.remove()
        db.engine.dispose()
        db.drop_all()
        db.engine.dispose()


def _login(app, username, password=PASSWORD):
    client = app.test_client()
    response = client.post(
        "/auth/login", data={"username": username, "password": password}
    )
    return client, response


def _future_date(days=7):
    return (local_now().date() + timedelta(days=days)).isoformat()


# ---------------------------------------------------------------- login


def test_unauthenticated_redirects_to_login_and_api_returns_401(seeded):
    app, _ = seeded
    client = app.test_client()
    response = client.get("/pacientes/")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]
    assert client.get("/api/busca-paciente?q=Paciente").status_code == 401


def test_login_wrong_password_then_valid(seeded):
    app, _ = seeded
    client, response = _login(app, "recepcao_a", password="senha-errada")
    assert response.status_code == 200  # volta ao formulário, sem revelar o motivo
    assert client.get("/").status_code == 302

    client, response = _login(app, "recepcao_a")
    assert response.status_code == 302
    assert client.get("/").status_code == 200


def test_login_rate_limit_blocks_after_five_failures(seeded):
    app, _ = seeded
    client = app.test_client()
    for _ in range(5):
        response = client.post(
            "/auth/login",
            data={"username": "admin_a", "password": "senha-errada"},
        )
        assert response.status_code == 200
    response = client.post(
        "/auth/login", data={"username": "admin_a", "password": "senha-errada"}
    )
    assert response.status_code == 429


def test_csrf_protects_login_post(tmp_path):
    app = _make_app(tmp_path, csrf=True)
    _seed(app)
    try:
        client = app.test_client()
        response = client.post(
            "/auth/login",
            data={"username": "admin_a", "password": PASSWORD},
        )
        assert response.status_code == 400
    finally:
        with app.app_context():
            db.session.remove()
            db.engine.dispose()
            db.drop_all()
            db.engine.dispose()


# ------------------------------------------------------------------ RBAC


def test_rbac_matrix_by_role(seeded):
    app, ids = seeded
    expectations = {
        # role: (GET permitido, GET negado, POST negado)
        "medico": ("/atendimentos/", "/relatorios/", "/pacientes/novo"),
        "recepcao": ("/consultas/", "/atendimentos/", "/atendimentos/novo"),
        "financeiro": ("/relatorios/", "/pacientes/", "/consultas/novo"),
        "auditor": ("/pacientes/", "/api/busca-paciente?q=Paciente", "/pacientes/novo"),
    }
    for role, (allowed_get, denied_get, denied_post) in expectations.items():
        client, response = _login(app, f"{role}_a")
        assert response.status_code == 302, role
        assert client.get(allowed_get).status_code == 200, (role, allowed_get)
        assert client.get(denied_get).status_code == 403, (role, denied_get)
        assert client.post(denied_post, data={}).status_code == 403, (role, denied_post)

    # Auditoria: só admin e auditor.
    auditor, _ = _login(app, "auditor_a")
    assert auditor.get("/admin/auditoria").status_code == 200
    medico, _ = _login(app, "medico_a")
    assert medico.get("/admin/auditoria").status_code == 403
    admin, _ = _login(app, "admin_a")
    assert admin.get("/admin/auditoria").status_code == 200

    # Excluir paciente: só admin (recepção recebe 403 e nada é excluído).
    recepcao, _ = _login(app, "recepcao_a")
    response = recepcao.post(f"/pacientes/{ids['patient_a']}/remover")
    assert response.status_code == 403
    with app.app_context():
        assert db.session.get(Paciente, ids["patient_a"]) is not None


# ----------------------------------------------------------- multitenant


def test_tenant_isolation_over_http(seeded):
    app, ids = seeded
    admin_a, _ = _login(app, "admin_a")

    # Paciente da clínica B não existe para a clínica A.
    assert admin_a.get(f"/pacientes/{ids['patient_b']}").status_code == 404
    assert admin_a.get(f"/pacientes/{ids['patient_a']}").status_code == 200

    # Busca só enxerga a própria clínica.
    results = admin_a.get("/api/busca-paciente?q=Paciente").get_json()
    assert [item["nome"] for item in results] == ["Paciente Alfa"]


def test_cross_tenant_foreign_key_is_refused(seeded):
    app, ids = seeded
    recepcao, _ = _login(app, "recepcao_a")

    # Agendar com paciente da clínica B: recusado, nenhuma consulta criada.
    response = recepcao.post(
        "/consultas/novo",
        data={
            "paciente_id": ids["patient_b"],
            "medico_id": ids["doctor_a"],
            "servico_id": ids["service_a"],
            "data": _future_date(),
            "hora": "10:00",
            "tipo": "normal",
            "motivo": "teste",
        },
    )
    assert response.status_code == 302
    assert "/consultas/novo" in response.headers["Location"]

    # Atendimento com paciente da clínica B: FK cruzada vira 403, não 500.
    medico, _ = _login(app, "medico_a")
    response = medico.post(
        "/atendimentos/novo",
        data={
            "paciente_id": ids["patient_b"],
            "medico_id": ids["doctor_a"],
            "tipo": "normal",
            "diagnostico": "teste",
        },
    )
    assert response.status_code == 403

    with app.app_context():
        assert Consulta.query.count() == 0
        assert Atendimento.query.count() == 0


# ------------------------------------------------------------ agendamento


def test_scheduling_flow_and_conflict_refused(seeded):
    app, ids = seeded
    recepcao, _ = _login(app, "recepcao_a")
    base = {
        "paciente_id": ids["patient_a"],
        "medico_id": ids["doctor_a"],
        "servico_id": ids["service_a"],
        "data": _future_date(),
        "tipo": "normal",
        "motivo": "retorno",
    }

    response = recepcao.post("/consultas/novo", data={**base, "hora": "10:00"})
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/consultas/")

    # Sobreposição de 30 minutos com a consulta das 10:00: recusada.
    response = recepcao.post("/consultas/novo", data={**base, "hora": "10:30"})
    assert response.status_code == 302
    assert "/consultas/novo" in response.headers["Location"]

    # Horário adjacente (11:00) é livre.
    response = recepcao.post("/consultas/novo", data={**base, "hora": "11:00"})
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/consultas/")

    with app.app_context():
        consultas = Consulta.query.order_by(Consulta.data_hora).all()
        assert len(consultas) == 2
        assert all(c.tenant_id == ids["clinic_a"] for c in consultas)
        assert all(c.status == "agendada" for c in consultas)


# ---------------------------------------------- atendimento, receita, audit


def test_clinical_flow_atendimento_receita_evolucao_and_audit(seeded):
    app, ids = seeded
    medico, _ = _login(app, "medico_a")

    response = medico.post(
        "/atendimentos/novo",
        data={
            "paciente_id": ids["patient_a"],
            "medico_id": ids["doctor_a"],
            "tipo": "normal",
            "sintomas": "febre; tosse",
            "diagnostico": "Quadro viral",
            "prescricao": "Dipirona 500mg\nRepouso",
        },
    )
    assert response.status_code == 302

    with app.app_context():
        atendimento = Atendimento.query.one()
        assert atendimento.tenant_id == ids["clinic_a"]
        receita = Receita.query.one()  # gerada automaticamente da prescrição
        assert receita.atendimento_id == atendimento.id
        assert "Dipirona" in receita.medicamentos
        atendimento_id = atendimento.id

    # Evolução do prontuário.
    response = medico.post(
        f"/atendimentos/{atendimento_id}/evolucao",
        data={"evolucao": "Paciente estável."},
    )
    assert response.status_code == 302
    with app.app_context():
        db.session.expire_all()
        assert "Paciente estável." in db.session.get(Atendimento, atendimento_id).evolucao

    # Receita visível para o médico; auditoria registrou escrita e leitura.
    assert medico.get("/receitas/").status_code == 200
    auditor, _ = _login(app, "auditor_a")
    events = auditor.get("/admin/auditoria").get_json()
    resources = {(event["resource_type"], event["action"]) for event in events}
    assert ("atendimentos", "write") in resources
    assert ("receitas", "read") in resources


def test_audit_log_is_append_only(seeded):
    app, ids = seeded
    medico, _ = _login(app, "medico_a")
    medico.get("/pacientes/")  # gera evento de auditoria

    with app.app_context():
        event = AuditLog.query.first()
        assert event is not None
        with app.test_request_context():
            g.active_tenant_id = ids["clinic_a"]
            event.action = "adulterado"
            with pytest.raises(PermissionError):
                db.session.commit()
            db.session.rollback()
            db.session.delete(event)
            with pytest.raises(PermissionError):
                db.session.commit()
            db.session.rollback()
