"""
InNova Vitta+ — Application Factory
Clínica Vida+ | InNovaIdeia Assessoria em Tecnologia
"""

import json
import os
from datetime import date, datetime, timedelta, timezone

from flask import Flask, jsonify, redirect, render_template, request, url_for, abort, g
import click
from flask_login import current_user

from auth import auth_bp
from core.models import Atendimento, AuditLog, ClinicMembership, Consulta, Exame, Medico, Paciente, Pagamento, Receita, Tenant, User, db
from extensions import csrf, limiter, login_manager, migrate
from auth.permissions import role_allowed
from sqlalchemy.exc import IntegrityError
from core import tenancy as _tenancy
from routes.atendimentos import atendimentos_bp
from routes.consultas import consultas_bp
from routes.exames import exames_bp
from routes.medicos import medicos_bp
from routes.pacientes import pacientes_bp
from routes.receitas import receitas_bp
from routes.relatorios import relatorios_bp
from routes.servicos import servicos_bp
from core.time import local_now, local_day_bounds


def create_app(config_object="config.Config"):
    app = Flask(__name__)
    app.config.from_object(config_object)

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "SECRET_KEY não configurada. Defina uma chave forte nas variáveis de ambiente."
        )

    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Faça login para acessar o InNova Vitta+."
    login_manager.login_message_category = "warning"

    app.register_blueprint(auth_bp)
    app.register_blueprint(pacientes_bp)
    app.register_blueprint(medicos_bp)
    app.register_blueprint(atendimentos_bp)
    app.register_blueprint(consultas_bp)
    app.register_blueprint(exames_bp)
    app.register_blueprint(relatorios_bp)
    app.register_blueprint(receitas_bp)
    app.register_blueprint(servicos_bp)

    @app.before_request
    def require_authentication():
        allowed = {"auth.login", "auth.logout", "static"}
        endpoint = request.endpoint

        if endpoint is None or endpoint in allowed:
            return None

        if current_user.is_authenticated:
            tenant_id = getattr(current_user, "tenant_id", None)
            if tenant_id is None:
                abort(403)
            g.active_tenant_id = tenant_id
            if not role_allowed(endpoint, request.method, getattr(current_user, "role", None)):
                abort(403)
            return None

        if request.path.startswith("/api/"):
            return jsonify({"error": "authentication_required"}), 401

        return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))

    @app.errorhandler(PermissionError)
    def handle_tenant_permission_error(error):
        # Violação de isolamento multitenant (ex.: FK de outra clínica) é
        # recusa de autorização, não erro interno: 403 sem vazar detalhe.
        db.session.rollback()
        app.logger.warning("Acesso entre clínicas recusado: %s", error)
        if request.path.startswith("/api/"):
            return jsonify({"error": "forbidden"}), 403
        return "Acesso não permitido para esta clínica.", 403

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "font-src 'self' https://cdn.jsdelivr.net; "
            "img-src 'self' data:; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'",
        )
        if request.is_secure:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        return response

    @app.after_request
    def audit_sensitive_access(response):
        if not current_user.is_authenticated:
            return response
        endpoint = request.endpoint or ""
        resource = "pacientes" if endpoint == "api_busca_paciente" else endpoint.split(".", 1)[0]
        if resource not in {"pacientes", "atendimentos", "consultas", "exames", "receitas", "relatorios"}:
            return response
        tenant_id = getattr(current_user, "tenant_id", None)
        if tenant_id is None:
            return response
        view_args = request.view_args or {}
        resource_id = next((str(view_args[k]) for k in ("id", "pid", "aid", "cid") if k in view_args), None)
        action = "read" if request.method in {"GET", "HEAD"} else "write"
        try:
            # Independent transaction: audit logging must not commit or roll back
            # business changes left by the view.
            with db.engine.begin() as connection:
                connection.execute(AuditLog.__table__.insert().values(
                    tenant_id=tenant_id, user_id=current_user.id, action=action,
                    resource_type=resource, resource_id=resource_id,
                    endpoint=endpoint[:160], http_method=request.method[:10],
                    status_code=response.status_code,
                    ip_address=(request.remote_addr or "")[:45],
                    user_agent=(request.user_agent.string or "")[:255],
                ))
        except Exception:
            app.logger.exception("Falha ao registrar evento de auditoria")
        return response

    @app.template_filter("load_json")
    def load_json_filter(value):
        try:
            return json.loads(value) if value else []
        except Exception:
            return []

    @app.context_processor
    def inject_template_context():
        return {"now": datetime.now(timezone.utc)}

    @app.route("/")
    def index():
        hoje = local_now().date()
        now_utc = datetime.now(timezone.utc)
        inicio_hoje, fim_hoje_exclusivo = local_day_bounds(hoje)

        total_pacientes = Paciente.query.count()
        total_medicos = Medico.query.count()

        consultas_hoje = (
            Consulta.query.filter(
                Consulta.data_hora >= inicio_hoje,
                Consulta.data_hora < fim_hoje_exclusivo,
                Consulta.status != "cancelada",
            ).count()
        )

        atendimentos_hoje = (
            Atendimento.query.filter(
                Atendimento.data >= inicio_hoje,
                Atendimento.data < fim_hoje_exclusivo,
            ).count()
        )

        urgencias = Atendimento.query.filter(Atendimento.tipo.ilike("%urg%")).count()
        consultas_pendentes = Consulta.query.filter(Consulta.status == "agendada").count()
        exames_pendentes = Exame.query.filter(Exame.status == "agendado").count()

        pagamentos_atrasados = (
            Pagamento.query.filter(
                Pagamento.data_vencimento < hoje,
                Pagamento.status != "pago",
            ).count()
        )

        ultimos_atendimentos = Atendimento.query.order_by(Atendimento.data.desc()).limit(5).all()

        proximas_consultas = (
            Consulta.query.filter(
                Consulta.data_hora >= now_utc,
                Consulta.status.in_(["agendada", "confirmada"]),
            )
            .order_by(Consulta.data_hora.asc())
            .limit(5)
            .all()
        )

        return render_template(
            "dashboard.html",
            total_pacientes=total_pacientes,
            total_medicos=total_medicos,
            consultas_hoje=consultas_hoje,
            atendimentos_hoje=atendimentos_hoje,
            urgencias=urgencias,
            consultas_pendentes=consultas_pendentes,
            exames_pendentes=exames_pendentes,
            pagamentos_atrasados=pagamentos_atrasados,
            ultimos_atendimentos=ultimos_atendimentos,
            proximas_consultas=proximas_consultas,
        )

    @app.route("/api/estatisticas")
    def api_estatisticas():
        from core.utils import estatisticas_gerais
        return jsonify(estatisticas_gerais())

    @app.route("/api/busca-paciente")
    def api_busca_paciente():
        q = request.args.get("q", "")
        if len(q) < 2:
            return jsonify([])

        pacientes = (
            Paciente.query.filter(Paciente.nome.ilike(f"%{q}%"))
            .limit(10)
            .all()
        )
        return jsonify([p.to_dict_resumo() for p in pacientes])

    @app.route("/api/horarios-disponiveis")
    def api_horarios_disponiveis():
        medico_id = request.args.get("medico_id", type=int)
        data_str = request.args.get("data")

        if not medico_id or not data_str:
            return jsonify({"error": "Parâmetros obrigatórios"}), 400

        try:
            data_consulta = datetime.strptime(data_str, "%Y-%m-%d").date()
        except ValueError:
            return jsonify({"error": "Data inválida"}), 400

        medico = db.session.get(Medico, medico_id)
        if medico is None:
            return jsonify({"error": "Médico não encontrado"}), 404

        ocupados = medico.horarios_ocupados(data_consulta)
        todos_horarios = [f"{h:02d}:00" for h in range(8, 19)]
        disponiveis = []

        for horario in todos_horarios:
            inicio_h = datetime.strptime(horario, "%H:%M").time()
            fim_h = (
                datetime.combine(date.today(), inicio_h) + timedelta(hours=1)
            ).time()

            conflito = any(
                inicio_h < datetime.strptime(ocup_fim, "%H:%M").time()
                and fim_h > datetime.strptime(ocup_inicio, "%H:%M").time()
                for ocup_inicio, ocup_fim in ocupados
            )

            if not conflito:
                disponiveis.append(horario)

        return jsonify(
            {
                "medico": medico.nome,
                "data": data_str,
                "disponiveis": disponiveis,
                "ocupados": ocupados,
            }
        )

    @app.route("/admin/auditoria")
    def admin_auditoria():
        """Consulta paginada dos eventos de auditoria da clínica ativa."""
        tenant_id = getattr(current_user, "tenant_id", None)
        eventos = (
            AuditLog.query.filter_by(tenant_id=tenant_id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(200)
            .all()
        )
        return jsonify([
            {
                "id": item.id,
                "timestamp": item.created_at.isoformat() if item.created_at else None,
                "user_id": item.user_id,
                "action": item.action,
                "resource_type": item.resource_type,
                "resource_id": item.resource_id,
                "endpoint": item.endpoint,
                "method": item.http_method,
                "status_code": item.status_code,
                "ip_address": item.ip_address,
            }
            for item in eventos
        ])

    @app.cli.command("create-user")
    @click.option("--username", required=True)
    @click.option("--email", required=True)
    @click.option("--role", type=click.Choice(["admin", "medico", "recepcao", "financeiro", "auditor"]), required=True)
    @click.option("--password-hash", required=True, help="Hash Werkzeug; nunca informe senha em texto puro.")
    def create_user_command(username, email, role, password_hash):
        """Cria usuário persistente na clínica padrão."""
        if not password_hash.startswith(("scrypt:", "pbkdf2:")):
            raise click.ClickException("Informe um hash Werkzeug válido em --password-hash.")
        try:
            slug = os.environ.get("DEFAULT_TENANT_SLUG", "clinica-vida-plus")
            tenant = Tenant.query.filter_by(slug=slug).first()
            if tenant is None:
                tenant = Tenant(nome=os.environ.get("DEFAULT_TENANT_NAME", "Clínica Vida+"), slug=slug)
                db.session.add(tenant)
                db.session.flush()
            user = User(username=username, email=email.lower(), password_hash=password_hash, ativo=True)
            user.memberships.append(ClinicMembership(tenant=tenant, role=role, padrao=True, ativo=True))
            db.session.add(user)
            db.session.commit()
        except IntegrityError as exc:
            db.session.rollback()
            raise click.ClickException("Usuário ou e-mail já cadastrado.") from exc
        click.echo(f"Usuário {username} criado com perfil {role} na clínica {tenant.slug}.")

    @app.cli.command("populate-medicamentos")
    def populate_command():
        from populate_medicamentos_neon import popular_do_csv
        popular_do_csv()

    return app


app = create_app()


if __name__ == "__main__":
    with app.app_context():
        try:
            with db.engine.connect() as conn:
                conn.exec_driver_sql("SELECT 1")
            print("✅ Banco de dados conectado")
        except Exception as exc:
            print("❌ Erro na conexão com o banco:")
            print(exc)

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=app.config.get("DEBUG", False),
    )
