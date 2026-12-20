# InNova Vitta+ 🏥

[![Python](https://img.shields.io/badge/Python-3.12-blue?style=for-the-badge&logo=python)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1-green?style=for-the-badge&logo=flask)](https://flask.palletsprojects.com/)
[![SQLite](https://img.shields.io/badge/Database-SQLite-lightgrey?style=for-the-badge&logo=sqlite)](https://www.sqlite.org/)
[![Bootstrap](https://img.shields.io/badge/Bootstrap-5.3-purple?style=for-the-badge&logo=bootstrap)](https://getbootstrap.com/)
[![License](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](LICENSE)
[![Status](https://img.shields.io/badge/Status-Em%20Desenvolvimento-orange?style=for-the-badge)]()

> Sistema de gestão clínica modular desenvolvido com Python/Flask — do agendamento ao prontuário, tudo em um só lugar.

---

## 📑 Sumário

- [Visão Geral](#-visão-geral)
- [Funcionalidades Principais](#-funcionalidades-principais)
- [Tecnologias](#-tecnologias)
- [Arquitetura](#-arquitetura)
- [Guia de Instalação](#-guia-de-instalação)
- [Segurança](#-segurança)
- [Testes](#-testes)
- [Roadmap](#-roadmap)
- [Licença](#-licença)
- [Autor](#-autor)

---

## 🚀 Visão Geral

O **InNova Vitta+** foi projetado para digitalizar e otimizar processos em clínicas de saúde. Com uma arquitetura modular baseada em *Blueprints*, o sistema garante escalabilidade e facilidade de manutenção — da recepção ao consultório.

Desenvolvido pela **InNovaIdeia Assessoria em Tecnologia**, o projeto segue boas práticas de engenharia de software com foco em clareza de código, separação de responsabilidades e preparação para ambientes de produção.

---

## ✅ Funcionalidades Principais

| Módulo | Descrição |
|:---|:---|
| 📊 **Dashboard** | Indicadores em tempo real: total de pacientes, consultas e urgências |
| 👤 **Cadastro** | Gestão completa de Pacientes, Médicos e Serviços |
| 📅 **Agendamento** | Consultas e exames com verificação automática de conflitos de horário |
| 🩺 **Atendimento Clínico** | Prontuário eletrônico, evolução clínica e geração de receitas |
| 📈 **Relatórios** | Faturamento mensal e controle de acesso por perfil |

---

## 🛠 Tecnologias

| Camada | Tecnologia |
|:---|:---|
| **Backend** | Python 3.12 + Flask 3.1 |
| **ORM** | SQLAlchemy 2.0+ |
| **Banco de Dados** | SQLite para desenvolvimento; PostgreSQL (psycopg v3) para produção |
| **Migrations** | Alembic / Flask-Migrate (baseline + revisão de segurança) |
| **CI** | GitHub Actions: suíte completa em SQLite e PostgreSQL |
| **Frontend** | Bootstrap 5.3 + Jinja2 Templates |
| **Utilitários** | python-dotenv, Bootstrap Icons |

---

## 📂 Arquitetura

O projeto adota o padrão **Application Factory** com *Blueprints* para cada módulo clínico, garantindo isolamento de responsabilidades e facilidade de testes.

```text
innova-vitta-new/
├── app.py                  # Application Factory + hooks de segurança/auditoria
├── config.py               # Configuração por ambiente; normaliza DATABASE_URL
├── extensions.py           # CSRF, rate limiter, login manager, migrations
├── auth/                   # Login, RBAC deny-by-default e segurança de sessão
├── core/
│   ├── models.py           # Modelos SQLAlchemy (clínicas, usuários, prontuário)
│   ├── tenancy.py          # Isolamento multitenant no ORM
│   ├── scheduling.py       # Conflito de agendamento
│   └── time.py             # Fuso horário (America/Sao_Paulo ↔ UTC)
├── routes/                 # Blueprints: pacientes, consultas, atendimentos,
│                           # exames, médicos, receitas, relatórios, serviços
├── migrations/             # Baseline legada + revisão de segurança/tenant
├── templates/              # Views Jinja2 por módulo
├── static/                 # CSS/JS
└── tests/                  # Integração HTTP, segurança, migrations, agendamento
```

---

## ⚙️ Guia de Instalação

### Pré-requisitos

- Python 3.10+
- pip

### Passo a passo

**1. Clone o repositório:**

```bash
git clone <url-do-repositorio>
cd innova-vitta-new
```

**2. Instale as dependências:**

```bash
pip install -r requirements.txt
```

**3. Configure as variáveis de ambiente:**

Crie um arquivo `.env` na raiz do projeto:

```env
SECRET_KEY=sua-chave-secreta-aqui
DEBUG=True
DATABASE_URL=sqlite:///instance/vitta.db
```

**4. Prepare o schema e o primeiro usuário:**

Banco novo (vazio) sobe só com migrations — a baseline
`20261117_baseline` cria as nove tabelas clínicas legadas e a revisão
`20261118_security_tenant` adiciona identidade, memberships, auditoria
e `tenant_id`:

```bash
flask --app app db upgrade
```

Banco legado que já tem as nove tabelas clínicas (sem `alembic_version`):
marque a baseline como aplicada e só então faça o upgrade, com backup e
homologação antes:

```bash
flask --app app db stamp 20261117_baseline
flask --app app db upgrade
```

Gere um hash de senha e crie o administrador persistente:

```bash
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('SENHA-FORTE'))"
flask --app app create-user --username admin --email admin@exemplo.com --role admin --password-hash 'COLE_O_HASH'
```

**Não use `db.create_all()` para atualizar banco de produção.**

**5. Execute a aplicação:**

```bash
flask run
```

Acesse em: [http://localhost:5000](http://localhost:5000)

---

## 🔒 Segurança

Dado clínico é dado sensível (LGPD), então a segurança é parte do desenho, não um complemento:

- **Autenticação persistente** com hash de senha (Werkzeug) e `SECRET_KEY` obrigatória, sem valor padrão — a aplicação não sobe sem ela.
- **RBAC deny-by-default** por endpoint e método: perfis `admin`, `medico`, `recepcao`, `financeiro` e `auditor` (somente leitura); endpoint não mapeado é negado.
- **Isolamento multitenant por clínica** no ORM: consultas são filtradas pela clínica ativa, registro de outra clínica retorna 404 e referência cruzada (FK de outra clínica) é recusada com 403.
- **Auditoria append-only** de acessos clínicos (leitura e escrita), gravada em transação independente; eventos não podem ser alterados nem excluídos pela aplicação. Consulta em `/admin/auditoria` (admin/auditor).
- **Rate limiting de login** (5 tentativas/minuto por usuário+IP) e **CSRF** em todos os formulários (Flask-WTF).
- **Headers de segurança**: CSP, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` e HSTS sob HTTPS; cookies de sessão `HttpOnly`, `SameSite=Lax` e `Secure` fora de desenvolvimento.
- **Migrations versionadas** com baseline: banco vazio sobe com `flask db upgrade`; banco legado usa `stamp` da baseline antes do upgrade (ver Guia de Instalação e `HARDENING_PRODUCTION.md`).
- **Sem segredos no repositório**: `.env`, bancos e credenciais fora do Git; downloads externos (catálogo ANVISA) com verificação TLS.

**Limites declarados:** ainda não é produção clínica. Antes de dado real de pacientes faltam MFA, convite/recuperação de usuário, backup testado, validação de concorrência sob carga, homologação do upgrade no banco real e a avaliação LGPD completa. O roteiro está em `HARDENING_PRODUCTION.md`.

---

## 🧪 Testes

```bash
pip install -r requirements-dev.txt
pytest -q
```

20 testes cobrindo fluxos clínicos completos via HTTP (login, RBAC dos 5 perfis, isolamento entre clínicas, conflito de agendamento, atendimento → receita → evolução, auditoria), rate limit, CSRF, migrations do zero (upgrade/downgrade) e normalização da URL do banco. O CI (GitHub Actions) roda a suíte inteira em **SQLite e PostgreSQL** a cada PR.

---

## 🗺️ Roadmap

- [x] Autenticação persistente com hash de senha e memberships por clínica
- [x] RBAC por endpoint com política deny-by-default
- [x] Isolamento ORM por tenant e auditoria de acessos clínicos
- [x] Rate limiting de login (Redis recomendado em produção)
- [x] Proteção CSRF com Flask-WTF
- [ ] Sistema de notificações por SMS e E-mail
- [ ] Dashboard avançado com Chart.js
- [x] Testes unitários iniciais com pytest e GitHub Actions
- [x] Flask-Migrate com baseline para banco vazio + revisão de tenant/identidade
- [x] Validação final dos testes SQLite/PostgreSQL no CI (20 testes, dois jobs)
- [ ] Validar concorrência sob carga e revisar constraints compostas/RLS
- [ ] Homologação do upgrade no banco real e staging
- [ ] API REST para integração com apps mobile
- [ ] Exportação de prontuários em PDF

---

## 📄 Licença

Distribuído sob a licença [MIT](LICENSE).

---

## 👤 Autor

**Dione Castro Alves**  
Fundador da InNovaIdeia Assessoria em Tecnologia — Franca/SP, Brasil

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Dione%20Castro%20Alves-0077B5?style=flat-square&logo=linkedin)](https://www.linkedin.com/in/dione-castro-alves/)
[![GitHub](https://img.shields.io/badge/GitHub-Foxactive1-181717?style=flat-square&logo=github)](https://github.com/Foxactive1)
[![Portfolio](https://img.shields.io/badge/Portfólio-innovaideia-blueviolet?style=flat-square)](https://innovaideia-github-io.vercel.app)
[![Email](https://img.shields.io/badge/Email-innovaideia2023%40gmail.com-red?style=flat-square&logo=gmail)](mailto:innovaideia2023@gmail.com)

---

> **Versão:** 1.2.0 | **Última atualização:** Dezembro de 2026  
> Desenvolvido com 💙 por [InNovaIdeia](https://innovaideia-github-io.vercel.app) — Transformando ideias em soluções tecnológicas.
