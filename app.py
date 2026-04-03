# -*- coding: utf-8 -*-
from flask import Flask, render_template, request, redirect, flash, session, url_for, jsonify, send_file, make_response, g
import sqlite3
import smtplib
import secrets
import re
import csv
from functools import wraps
from werkzeug.security import generate_password_hash as _werkzeug_generate_password_hash, check_password_hash
from datetime import date, timedelta, datetime
from werkzeug.utils import secure_filename
import time
import os
import uuid
import requests
import threading
import logging
import unicodedata
from io import BytesIO, StringIO
from email.message import EmailMessage
from urllib.parse import urlparse, quote
from werkzeug.serving import WSGIRequestHandler
from werkzeug.exceptions import HTTPException


import payment_service as payments

try:
    from openpyxl import Workbook, load_workbook
except Exception:  # pragma: no cover - fallback quando lib nao instalada
    Workbook = None
    load_workbook = None

try:
    import resend
except Exception:  # pragma: no cover - fallback quando lib nao instalada
    resend = None


def carregar_env_local(caminho=".env"):
    if not os.path.exists(caminho):
        return

    try:
        with open(caminho, "r", encoding="utf-8") as f:
            for linha in f:
                txt = linha.strip()
                if not txt or txt.startswith("#") or "=" not in txt:
                    continue
                chave, valor = txt.split("=", 1)
                chave = chave.strip()
                valor = valor.strip().strip('"').strip("'")
                if chave and os.getenv(chave) is None:
                    os.environ[chave] = valor
    except Exception:
        pass


def gerar_hash_senha(senha):
    metodo = (os.getenv("PASSWORD_HASH_METHOD") or "scrypt").strip()
    return _werkzeug_generate_password_hash(senha, method=metodo)


carregar_env_local()

# Evita exposicao de versao do Werkzeug no header "Server" em ambiente dev.
WSGIRequestHandler.server_version = "Goagendy"
WSGIRequestHandler.sys_version = ""


class DevQuietWSGIRequestHandler(WSGIRequestHandler):
    """
    Reduz ruido no servidor de desenvolvimento quando um cliente envia
    handshake TLS para uma porta HTTP (localhost:5000 sem SSL).
    """

    def _is_tls_on_http_port(self):
        request_line = getattr(self, "requestline", "") or ""
        if isinstance(request_line, bytes):
            request_line = request_line.decode("latin-1", errors="ignore")

        if request_line.startswith("\x16\x03") or request_line.startswith("\\x16\\x03"):
            return True

        # Linhas binarias nao HTTP normalmente comecam com chars de controle.
        return bool(request_line and ord(request_line[0]) < 32 and "HTTP/" not in request_line)

    def log_error(self, fmt, *args):
        try:
            message = fmt % args
        except Exception:
            message = str(fmt)

        is_bad_http_line = any(
            trecho in message
            for trecho in ("Bad request version", "Bad HTTP/0.9 request type", "Bad request syntax")
        )

        if is_bad_http_line and self._is_tls_on_http_port():
            return

        super().log_error(fmt, *args)

    def log_request(self, code="-", size="-"):
        try:
            code_int = int(code)
        except Exception:
            code_int = None

        if code_int == 400 and self._is_tls_on_http_port():
            return

        super().log_request(code, size)





app = Flask(__name__)
APP_ENV = (os.getenv("APP_ENV") or os.getenv("FLASK_ENV") or "development").strip().lower()
IS_PROD = APP_ENV in {"prod", "production"}
APP_SECRET_KEY = os.getenv("APP_SECRET_KEY")
if IS_PROD and not APP_SECRET_KEY:
    raise RuntimeError("APP_SECRET_KEY obrigatorio em producao.")
if APP_SECRET_KEY:
    app.secret_key = APP_SECRET_KEY
else:
    # Em desenvolvimento, chave fixa evita logout a cada autoreload do Flask.
    app.secret_key = "goagendy-dev-secret-key"
DEV_AUTO_BROWSER_RELOAD = os.getenv("DEV_AUTO_BROWSER_RELOAD", "1" if not IS_PROD else "0") == "1"
DEV_AUTO_RELOAD = os.getenv("DEV_AUTO_RELOAD", "1" if not IS_PROD else "0") == "1"
app.config["JSON_AS_ASCII"] = False
app.config["MAX_CONTENT_LENGTH"] = int(os.getenv("MAX_UPLOAD_BYTES", str(16 * 1024 * 1024)))
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
app.config["SESSION_COOKIE_SECURE"] = os.getenv("SESSION_COOKIE_SECURE", "1" if IS_PROD else "0") == "1"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=int(os.getenv("SESSION_HOURS", "8")))
app.config["TEMPLATES_AUTO_RELOAD"] = DEV_AUTO_RELOAD
app.jinja_env.auto_reload = DEV_AUTO_RELOAD
if IS_PROD:
    app.config["PREFERRED_URL_SCHEME"] = "https"

DB_PATH = os.getenv("DB_PATH", "users.db")

# =========================
# USUARIO DEV PADRAO
# =========================
ENABLE_DEV_USER = os.getenv("ENABLE_DEV_USER", "0" if IS_PROD else "1") == "1"
DEV_USER_EMAIL = "goagendy@hotmail.com"
# Em desenvolvimento, mantemos uma senha padrao para facilitar bootstrap local.
# Em producao, a senha deve vir de variavel de ambiente.
DEV_USER_SENHA = os.getenv("DEV_USER_SENHA", "goagendy1302" if not IS_PROD else "")
DEV_USER_EMPRESA = "Goagendy"
DEV_USER_NUMERO = "7500000000"
DEV_USER_NOME = "GO AGENDY SAS"
DEV_USER_PLANO = "DEV"
DEV_EMPRESA_EMAIL = "goagendy@hotmail.com"

# =========================
# LOGIN DONO DO SITE (BACKDOOR CONTROLADO)
# =========================
# Permite que o dono do site sempre consiga entrar com um login fixo,
# mesmo se o usuario nao existir ainda no banco.
# Para producao, recomenda-se definir via variaveis de ambiente:
# OWNER_LOGIN_EMAIL / OWNER_LOGIN_SENHA.
OWNER_LOGIN_EMAIL = (os.getenv("OWNER_LOGIN_EMAIL") or "").strip().lower()
OWNER_LOGIN_SENHA = (os.getenv("OWNER_LOGIN_SENHA") or "").strip()
OWNER_LOGIN_EMPRESA = (os.getenv("OWNER_LOGIN_EMPRESA") or "Goagendy").strip()
OWNER_LOGIN_NUMERO = (os.getenv("OWNER_LOGIN_NUMERO") or "7500000000").strip()
OWNER_LOGIN_NOME = (os.getenv("OWNER_LOGIN_NOME") or "GO AGENDY SAS").strip()
OWNER_LOGIN_PLANO = (os.getenv("OWNER_LOGIN_PLANO") or "OWNER").strip()

# Em producao, o "login do dono" so deve ficar habilitado via variaveis de ambiente
# (nunca com defaults no codigo).
OWNER_LOGIN_ENABLED = bool(OWNER_LOGIN_EMAIL and OWNER_LOGIN_SENHA)
TOKEN_CADASTRO_VALIDADE_HORAS = int(os.getenv("TOKEN_CADASTRO_VALIDADE_HORAS", "168"))
TOKEN_RECUPERACAO_VALIDADE_MIN = int(os.getenv("TOKEN_RECUPERACAO_VALIDADE_MIN", "60"))
SUPORTE_SENHA_TEMP_TAMANHO = max(8, int(os.getenv("SUPORTE_SENHA_TEMP_TAMANHO", "10")))
SUPORTE_SENHA_TEMP_ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"

EXTENSOES_IMAGEM_PERMITIDAS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
EXTENSOES_SUPORTE_PERMITIDAS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif",
    ".pdf", ".txt", ".csv", ".doc", ".docx", ".xls", ".xlsx"
}
SUPORTE_ANEXO_MAX_MB = 8
AUTH_MAX_TENTATIVAS = int(os.getenv("AUTH_MAX_TENTATIVAS", "7"))
AUTH_JANELA_SEGUNDOS = int(os.getenv("AUTH_JANELA_SEGUNDOS", "300"))
_auth_tentativas = {}
_auth_lock = threading.Lock()
AUTH_BLOQUEIO_BASE_SEGUNDOS = int(os.getenv("AUTH_BLOQUEIO_BASE_SEGUNDOS", "300"))
AUTH_BLOQUEIO_MAX_SEGUNDOS = int(os.getenv("AUTH_BLOQUEIO_MAX_SEGUNDOS", "3600"))
CSRF_EXEMPT_PATH_PREFIXES = ("/static/", "/webhooks/")
RATE_LIMIT_MAX = int(os.getenv("RATE_LIMIT_MAX", "300"))
RATE_LIMIT_WINDOW_SEC = int(os.getenv("RATE_LIMIT_WINDOW_SEC", "60"))
RATE_LIMIT_MAX_API = int(os.getenv("RATE_LIMIT_MAX_API", "120"))
RATE_LIMIT_EXEMPT_PATH_PREFIXES = ("/static/", "/webhooks/", "/health", "/__dev_reload_marker")
_rate_limit_hits = {}
_rate_limit_lock = threading.Lock()
PASSWORD_HASH_METHOD = (os.getenv("PASSWORD_HASH_METHOD") or "scrypt").strip()
SRI_RECURSOS_EXTERNOS = {
    "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/7.0.1/css/all.min.css":
        "sha384-rWj9FmWWt3OMqd9vBkWRhFavvVUYalYqGPoMdL1brs/qvvqz88gvLShYa4hKNyqb",
    "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css":
        "sha384-t1nt8BQoYMLFN5p42tRAtuAAFQaCQODekUVeKKZrEnEyp4H2R0RHFz0KWpmj7i8g",
    "https://cdnjs.cloudflare.com/ajax/libs/aos/2.3.4/aos.css":
        "sha384-/rJKQnzOkEo+daG0jMjU1IwwY9unxt1NBw3Ef2fmOJ3PW/TfAg2KXVoWwMZQZtw9",
    "https://cdnjs.cloudflare.com/ajax/libs/aos/2.3.4/aos.js":
        "sha384-n1AULnKdMJlK1oQCLNDL9qZsDgXtH6jRYFCpBtWFc+a9Yve0KSoMn575rk755NJZ",
    "https://cdn.jsdelivr.net/npm/fullcalendar@6.1.11/index.global.min.js":
        "sha384-5JIwZN3kuxX2zKsavvNmbZ3zhZZMUtu/eQiK3BbXukpSXp0Cd2ZP4OAYKx7mrPgI",
}
RECURSOS_EXTERNOS_PARA_LOCAL = {
    "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/7.0.1/css/all.min.css":
        "/static/vendor/fontawesome/7.0.1/css/all.min.css",
    "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css":
        "/static/vendor/fontawesome/6.5.1/css/all.min.css",
    "https://cdnjs.cloudflare.com/ajax/libs/aos/2.3.4/aos.css":
        "/static/vendor/aos/aos.css",
    "https://cdnjs.cloudflare.com/ajax/libs/aos/2.3.4/aos.js":
        "/static/vendor/aos/aos.js",
    "https://cdn.jsdelivr.net/npm/fullcalendar@6.1.11/index.global.min.js":
        "/static/vendor/fullcalendar/index.global.min.js",
}
HOSTS_REDIRECIONAMENTO_EXTERNO_PERMITIDOS = tuple(
    h.strip().lower()
    for h in (os.getenv("CHECKOUT_REDIRECT_ALLOWED_HOSTS") or "checkout.stripe.com").split(",")
    if h.strip()
)
ASSINATURA_DIAS_VALIDADE = int(os.getenv("ASSINATURA_DIAS_VALIDADE", "31"))
TRIAL_DIAS_DEFAULT = int(os.getenv("TRIAL_DIAS_DEFAULT", "7"))
TRIAL_WRITE_EXEMPT_PREFIXES = (
    "/static/",
    "/webhooks/",
    "/checkout",
    "/checkout-plano",
    "/checkout/assinar",
    "/pagamento/",
    "/logout",
    "/configuracao/admin/logout",
)
TRIAL_ACCESS_EXEMPT_PREFIXES = TRIAL_WRITE_EXEMPT_PREFIXES + (
    "/login",
    "/registro-trial",
    "/trial-expirado",
    "/api/trial/status",
)

logger_payments = logging.getLogger("goagendy.payments")
logger_support_ai = logging.getLogger("goagendy.support.ai")
_dev_reload_lock = threading.Lock()
_dev_reload_cache = {"at": 0.0, "marker": "0"}

OPENAI_API_KEY = (os.getenv("OPENAI_API_KEY") or "").strip()
OPENAI_BASE_URL = (os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").strip().rstrip("/")
SUPPORT_CHAT_OPENAI_MODEL = (os.getenv("SUPPORT_CHAT_OPENAI_MODEL") or "gpt-5-mini").strip()
SUPPORT_CHAT_OPENAI_TIMEOUT = float(os.getenv("SUPPORT_CHAT_OPENAI_TIMEOUT", "20"))
SUPPORT_CHAT_OPENAI_MAX_OUTPUT_TOKENS = int(os.getenv("SUPPORT_CHAT_OPENAI_MAX_OUTPUT_TOKENS", "320"))
SUPPORT_CHAT_ENGINE = (os.getenv("SUPPORT_CHAT_ENGINE") or "auto").strip().lower()
OLLAMA_BASE_URL = (os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").strip().rstrip("/")
SUPPORT_CHAT_OLLAMA_MODEL = (os.getenv("SUPPORT_CHAT_OLLAMA_MODEL") or "llama3.1:8b").strip()
SUPPORT_CHAT_OLLAMA_TIMEOUT = float(os.getenv("SUPPORT_CHAT_OLLAMA_TIMEOUT", "25"))
SUPPORT_WHATSAPP_NUMBER = (os.getenv("SUPPORT_WHATSAPP_NUMBER") or "75 99999-9999").strip()
SUPPORT_EMAIL = (os.getenv("SUPPORT_EMAIL") or "goagendysuporte@gmail.com").strip()
RESEND_API_KEY = (os.getenv("RESEND_API_KEY") or "").strip()
RESEND_FROM_EMAIL = (os.getenv("RESEND_FROM_EMAIL") or "onboarding@resend.dev").strip()

CLIENTE_PORTAL_TIMEOUT_HORAS = 2
CHECKIN_VALIDADE_MINUTOS = 10
CHECKIN_ANTECEDENCIA_MINUTOS = 20
CHECKIN_STATUS = "CHECKIN"
CHECKIN_STATUS_EXPIRADO = "CHECKIN EXPIRADO"


def _somente_digitos(txt):
    return re.sub(r"\D+", "", txt or "")


def suporte_whatsapp_numero():
    return SUPPORT_WHATSAPP_NUMBER or "75 99999-9999"


def suporte_whatsapp_link():
    numero = _somente_digitos(suporte_whatsapp_numero())
    if not numero:
        return ""
    if not numero.startswith("55"):
        numero = f"55{numero}"
    return f"https://wa.me/{numero}"


def formatar_brl(valor):
    try:
        v = float(valor)
    except Exception:
        v = 0.0
    # Formato pt-BR simples sem depender de locale do servidor.
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def normalizar_status_assinatura(status):
    s = (status or "").strip().lower()
    if s in {"ativo", "active"}:
        return "active"
    if s in {"trial", "teste"}:
        return "trial"
    if s in {"expirado", "expired"}:
        return "expired"
    if s in {"pendente", "pending"}:
        return "pending"
    if s in {"inadimplente", "overdue"}:
        return "overdue"
    if s in {"cancelado", "canceled", "cancelled"}:
        return "canceled"
    return s or "pending"


def status_assinatura_ativa(status):
    return normalizar_status_assinatura(status) in {"active", "trial"}


def _parse_sqlite_dt(dt_texto):
    if not dt_texto:
        return None
    txt = str(dt_texto).strip()
    if not txt:
        return None
    try:
        return datetime.strptime(txt, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def assinatura_expirada(pago_em):
    # Se nao houver pago_em, considera expirado para usuarios nao-dev (vai cair em pending/overdue).
    dt = _parse_sqlite_dt(pago_em)
    if not dt:
        return True
    return dt + timedelta(days=ASSINATURA_DIAS_VALIDADE) < datetime.utcnow()


def normalizar_empresa_trial(nome_empresa):
    base = remover_acentos((nome_empresa or "").strip().lower())
    base = re.sub(r"\s+", " ", base)
    return base


def whatsapp_valido(numero):
    dig = _somente_digitos(numero)
    return 10 <= len(dig) <= 13


SALES_STAGE_OPTIONS = [
    {"key": "entrada_leads", "label": "Entrada de leads"},
    {"key": "qualificacao", "label": "Qualificação"},
    {"key": "apresentacao", "label": "Apresentação"},
    {"key": "proposta", "label": "Proposta"},
    {"key": "fechamento", "label": "Fechamento"},
]
SALES_STAGE_LABELS = {item["key"]: item["label"] for item in SALES_STAGE_OPTIONS}
SALES_STAGE_ORDER = {item["key"]: idx for idx, item in enumerate(SALES_STAGE_OPTIONS)}

SALES_STATUS_OPTIONS = [
    {"key": "lead", "label": "Lead"},
    {"key": "em_contato", "label": "Em contato"},
    {"key": "proposta_enviada", "label": "Proposta enviada"},
    {"key": "fechado", "label": "Fechado"},
    {"key": "perdido", "label": "Perdido"},
]
SALES_STATUS_LABELS = {item["key"]: item["label"] for item in SALES_STATUS_OPTIONS}

SALES_ORIGIN_OPTIONS = [
    {"key": "instagram", "label": "Instagram"},
    {"key": "whatsapp", "label": "WhatsApp"},
    {"key": "indicacao", "label": "Indicação"},
    {"key": "trafego_pago", "label": "Tráfego pago"},
    {"key": "site", "label": "Site"},
    {"key": "outbound", "label": "Outbound"},
    {"key": "outro", "label": "Outro"},
]
SALES_ORIGIN_LABELS = {item["key"]: item["label"] for item in SALES_ORIGIN_OPTIONS}

DEV_ITEM_TYPE_OPTIONS = [
    {"key": "bug", "label": "Bug"},
    {"key": "tarefa", "label": "Tarefa"},
    {"key": "melhoria", "label": "Melhoria"},
    {"key": "integracao", "label": "Integracao"},
    {"key": "deploy", "label": "Deploy"},
]
DEV_ITEM_TYPE_LABELS = {item["key"]: item["label"] for item in DEV_ITEM_TYPE_OPTIONS}

DEV_ITEM_STATUS_OPTIONS = [
    {"key": "backlog", "label": "Backlog"},
    {"key": "em_analise", "label": "Em analise"},
    {"key": "em_desenvolvimento", "label": "Em desenvolvimento"},
    {"key": "em_validacao", "label": "Em validacao"},
    {"key": "concluido", "label": "Concluido"},
]
DEV_ITEM_STATUS_LABELS = {item["key"]: item["label"] for item in DEV_ITEM_STATUS_OPTIONS}
DEV_ITEM_STATUS_ORDER = {item["key"]: idx for idx, item in enumerate(DEV_ITEM_STATUS_OPTIONS)}

DEV_ITEM_PRIORITY_OPTIONS = [
    {"key": "baixa", "label": "Baixa"},
    {"key": "media", "label": "Media"},
    {"key": "alta", "label": "Alta"},
    {"key": "critica", "label": "Critica"},
]
DEV_ITEM_PRIORITY_LABELS = {item["key"]: item["label"] for item in DEV_ITEM_PRIORITY_OPTIONS}
DEV_ITEM_PRIORITY_ORDER = {item["key"]: idx for idx, item in enumerate(DEV_ITEM_PRIORITY_OPTIONS)}

DEV_ITEM_ORIGIN_OPTIONS = [
    {"key": "interno", "label": "Interno"},
    {"key": "cliente", "label": "Cliente"},
    {"key": "suporte", "label": "Suporte"},
    {"key": "produto", "label": "Produto"},
    {"key": "monitoramento", "label": "Monitoramento"},
]
DEV_ITEM_ORIGIN_LABELS = {item["key"]: item["label"] for item in DEV_ITEM_ORIGIN_OPTIONS}

DEV_ITEM_PAGE_OPTIONS = [
    {"key": "agenda", "label": "Agenda"},
    {"key": "clientes", "label": "Clientes"},
    {"key": "servicos", "label": "Servicos"},
    {"key": "checkout", "label": "Check-out"},
    {"key": "crm", "label": "CRM"},
    {"key": "relatorios", "label": "Relatorios"},
    {"key": "despesas", "label": "Despesas"},
    {"key": "dashboard", "label": "Dashboard"},
    {"key": "configuracoes", "label": "Configuracoes"},
    {"key": "vendas", "label": "Vendas"},
    {"key": "marketing", "label": "Marketing"},
    {"key": "suporte", "label": "Suporte Operacional"},
    {"key": "dashboard_executivo", "label": "Dashboard Executivo"},
    {"key": "admin", "label": "Admin"},
    {"key": "desenvolvedor", "label": "Desenvolvedor"},
    {"key": "outro", "label": "Outro"},
]
DEV_ITEM_PAGE_LABELS = {item["key"]: item["label"] for item in DEV_ITEM_PAGE_OPTIONS}
DEV_ITEM_TAG_SUGGESTIONS = (
    "Frontend",
    "Backend",
    "Integracao",
    "Urgente",
    "API",
    "Mobile",
    "UX",
    "Dados",
)


def _normalizar_slug_operacional(valor):
    txt = remover_acentos(str(valor or "").strip().lower())
    txt = re.sub(r"[^a-z0-9]+", "_", txt)
    return txt.strip("_")


def normalizar_venda_etapa(valor):
    slug = _normalizar_slug_operacional(valor)
    mapa = {
        "entrada": "entrada_leads",
        "entrada_de_leads": "entrada_leads",
        "leads": "entrada_leads",
        "lead": "entrada_leads",
        "qualificacao": "qualificacao",
        "qualificar": "qualificacao",
        "apresentacao": "apresentacao",
        "demo": "apresentacao",
        "proposta": "proposta",
        "propostas": "proposta",
        "fechamento": "fechamento",
        "fechado": "fechamento",
    }
    slug = mapa.get(slug, slug)
    if slug in SALES_STAGE_LABELS:
        return slug
    return "entrada_leads"


def normalizar_venda_status(valor):
    slug = _normalizar_slug_operacional(valor)
    mapa = {
        "lead": "lead",
        "leads": "lead",
        "em_contato": "em_contato",
        "contato": "em_contato",
        "proposta": "proposta_enviada",
        "proposta_enviada": "proposta_enviada",
        "fechado": "fechado",
        "ganho": "fechado",
        "perdido": "perdido",
        "lost": "perdido",
    }
    slug = mapa.get(slug, slug)
    if slug in SALES_STATUS_LABELS:
        return slug
    return "lead"


def normalizar_venda_origem(valor):
    slug = _normalizar_slug_operacional(valor)
    mapa = {
        "trafego": "trafego_pago",
        "trafego_pago": "trafego_pago",
        "pago": "trafego_pago",
        "indicacao": "indicacao",
        "whatsapp": "whatsapp",
        "instagram": "instagram",
        "site": "site",
        "outbound": "outbound",
        "outro": "outro",
    }
    slug = mapa.get(slug, slug)
    if slug in SALES_ORIGIN_LABELS:
        return slug
    return "outro"


def etapa_padrao_por_status_venda(status):
    status_norm = normalizar_venda_status(status)
    mapa = {
        "lead": "entrada_leads",
        "em_contato": "qualificacao",
        "proposta_enviada": "proposta",
        "fechado": "fechamento",
        "perdido": "fechamento",
    }
    return mapa.get(status_norm, "entrada_leads")


def parse_valor_monetario_input(valor):
    bruto = str(valor or "").strip()
    if not bruto:
        return 0.0
    limpo = re.sub(r"[^0-9,.\-]", "", bruto)
    if limpo.count(",") and limpo.count("."):
        if limpo.rfind(",") > limpo.rfind("."):
            limpo = limpo.replace(".", "").replace(",", ".")
        else:
            limpo = limpo.replace(",", "")
    elif limpo.count(","):
        limpo = limpo.replace(".", "").replace(",", ".")
    try:
        return round(float(limpo), 2)
    except Exception:
        return 0.0


def formatar_data_br(valor):
    txt = str(valor or "").strip()
    if not txt:
        return "-"
    try:
        return datetime.strptime(txt[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        return txt


def formatar_data_hora_br(valor):
    txt = str(valor or "").strip()
    if not txt:
        return "-"
    for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(txt[:19], formato).strftime("%d/%m/%Y %H:%M")
        except Exception:
            continue
    return txt


def normalizar_item_tecnico_tipo(valor):
    slug = _normalizar_slug_operacional(valor)
    mapa = {
        "bug": "bug",
        "tarefa": "tarefa",
        "feature": "tarefa",
        "melhoria": "melhoria",
        "refatoracao": "melhoria",
        "integracao": "integracao",
        "deploy": "deploy",
    }
    slug = mapa.get(slug, slug)
    if slug in DEV_ITEM_TYPE_LABELS:
        return slug
    return "tarefa"


def normalizar_item_tecnico_status(valor):
    slug = _normalizar_slug_operacional(valor)
    mapa = {
        "backlog": "backlog",
        "analise": "em_analise",
        "em_analise": "em_analise",
        "desenvolvimento": "em_desenvolvimento",
        "em_desenvolvimento": "em_desenvolvimento",
        "validacao": "em_validacao",
        "em_validacao": "em_validacao",
        "concluido": "concluido",
        "concluida": "concluido",
        "done": "concluido",
    }
    slug = mapa.get(slug, slug)
    if slug in DEV_ITEM_STATUS_LABELS:
        return slug
    return "backlog"


def normalizar_item_tecnico_prioridade(valor):
    slug = _normalizar_slug_operacional(valor)
    mapa = {
        "baixa": "baixa",
        "media": "media",
        "alta": "alta",
        "critica": "critica",
        "critical": "critica",
    }
    slug = mapa.get(slug, slug)
    if slug in DEV_ITEM_PRIORITY_LABELS:
        return slug
    return "media"


def normalizar_item_tecnico_origem(valor):
    slug = _normalizar_slug_operacional(valor)
    mapa = {
        "interno": "interno",
        "cliente": "cliente",
        "suporte": "suporte",
        "produto": "produto",
        "monitoramento": "monitoramento",
    }
    slug = mapa.get(slug, slug)
    if slug in DEV_ITEM_ORIGIN_LABELS:
        return slug
    return "interno"


def normalizar_item_tecnico_pagina(valor):
    slug = _normalizar_slug_operacional(valor)
    if slug in DEV_ITEM_PAGE_LABELS:
        return slug
    return "outro" if slug else ""


def limpar_tags_item_tecnico(valor):
    if isinstance(valor, (list, tuple)):
        bruto = ", ".join(str(item or "").strip() for item in valor)
    else:
        bruto = str(valor or "").strip()
    partes = re.split(r"[,\n;]+", bruto)
    tags = []
    vistos = set()
    for parte in partes:
        tag = re.sub(r"\s+", " ", str(parte or "").strip())
        if not tag:
            continue
        chave = remover_acentos(tag.lower())
        if chave in vistos:
            continue
        vistos.add(chave)
        tags.append(tag[:32])
        if len(tags) >= 8:
            break
    return tags


def serializar_tags_item_tecnico(tags):
    return ", ".join(limpar_tags_item_tecnico(tags))


def serializar_item_tecnico(row):
    tipo = normalizar_item_tecnico_tipo(row["tipo"])
    status = normalizar_item_tecnico_status(row["status"])
    prioridade = normalizar_item_tecnico_prioridade(row["prioridade"])
    origem = normalizar_item_tecnico_origem(row["origem"])
    pagina = normalizar_item_tecnico_pagina(row["pagina_afetada"])
    tags = limpar_tags_item_tecnico(row["tags"])
    return {
        "id": int(row["id"]),
        "titulo": (row["titulo"] or "").strip() or "Item tecnico sem titulo",
        "descricao": (row["descricao"] or "").strip(),
        "tipo": tipo,
        "tipo_label": DEV_ITEM_TYPE_LABELS.get(tipo, "Tarefa"),
        "status": status,
        "status_label": DEV_ITEM_STATUS_LABELS.get(status, "Backlog"),
        "prioridade": prioridade,
        "prioridade_label": DEV_ITEM_PRIORITY_LABELS.get(prioridade, "Media"),
        "responsavel_id": int(row["responsavel_id"] or 0),
        "responsavel_nome": (row["responsavel_nome"] or "").strip() or "Sem responsavel",
        "pagina_afetada": pagina,
        "pagina_afetada_label": DEV_ITEM_PAGE_LABELS.get(pagina, "Nao definida") if pagina else "Nao definida",
        "origem": origem,
        "origem_label": DEV_ITEM_ORIGIN_LABELS.get(origem, "Interno"),
        "tags": tags,
        "tags_texto": serializar_tags_item_tecnico(tags),
        "prazo": (row["prazo"] or "").strip(),
        "prazo_fmt": formatar_data_br(row["prazo"]) if (row["prazo"] or "").strip() else "-",
        "criado_por_usuario_id": int(row["criado_por_usuario_id"] or 0),
        "criado_por_nome": (row["criado_por_nome"] or "").strip() or "Nao informado",
        "atualizado_por_usuario_id": int(row["atualizado_por_usuario_id"] or 0),
        "atualizado_por_nome": (row["atualizado_por_nome"] or "").strip() or "Nao informado",
        "criado_em": (row["criado_em"] or "").strip(),
        "criado_em_fmt": formatar_data_hora_br(row["criado_em"]),
        "atualizado_em": (row["atualizado_em"] or "").strip(),
        "atualizado_em_fmt": formatar_data_hora_br(row["atualizado_em"]),
        "concluido_em": (row["concluido_em"] or "").strip(),
        "concluido_em_fmt": formatar_data_hora_br(row["concluido_em"]) if (row["concluido_em"] or "").strip() else "-",
    }


def periodo_intervalo_vendas(periodo):
    periodo_norm = (periodo or "30d").strip().lower()
    hoje = date.today()
    fim = hoje.strftime("%Y-%m-%d")
    if periodo_norm == "hoje":
        return hoje.strftime("%Y-%m-%d"), fim
    if periodo_norm == "7d":
        return (hoje - timedelta(days=6)).strftime("%Y-%m-%d"), fim
    if periodo_norm == "90d":
        return (hoje - timedelta(days=89)).strftime("%Y-%m-%d"), fim
    if periodo_norm == "mes_atual":
        inicio_mes = hoje.replace(day=1)
        return inicio_mes.strftime("%Y-%m-%d"), fim
    if periodo_norm == "todos":
        return "", ""
    return (hoje - timedelta(days=29)).strftime("%Y-%m-%d"), fim


def serializar_venda_operacional(row):
    status = normalizar_venda_status(row["status"])
    etapa = normalizar_venda_etapa(row["etapa"])
    origem = normalizar_venda_origem(row["origem"])
    valor = float(row["valor"] or 0)
    return {
        "id": int(row["id"]),
        "cliente_nome": (row["cliente_nome"] or "").strip() or "Cliente não informado",
        "servico_nome": (row["servico_nome"] or "").strip() or "Serviço não informado",
        "valor": valor,
        "valor_fmt": f"R$ {formatar_brl(valor)}",
        "vendedor_id": int(row["vendedor_id"] or 0),
        "vendedor_nome": (row["vendedor_nome"] or "").strip() or "Sem responsável",
        "etapa": etapa,
        "etapa_label": SALES_STAGE_LABELS.get(etapa, "Entrada de leads"),
        "status": status,
        "status_label": SALES_STATUS_LABELS.get(status, "Lead"),
        "origem": origem,
        "origem_label": SALES_ORIGIN_LABELS.get(origem, "Outro"),
        "observacoes": (row["observacoes"] or "").strip(),
        "data_venda": (row["data_venda"] or "").strip(),
        "data_venda_fmt": formatar_data_br(row["data_venda"]),
        "criado_em": (row["criado_em"] or "").strip(),
        "atualizado_em": (row["atualizado_em"] or "").strip(),
    }


def _garantir_status_trial_usuario(usuario_id, empresa):
    with conectar() as conn:
        row = conn.execute("""
            SELECT id, plan_type, trial_end_date, subscription_status, is_blocked
            FROM usuarios
            WHERE id = ? AND empresa = ?
        """, (usuario_id, empresa)).fetchone()
        if not row:
            return None

        plan_type = (row["plan_type"] or "").strip().lower()
        if plan_type != "trial":
            return dict(row)

        trial_end = _parse_sqlite_dt(row["trial_end_date"])
        expirado = bool(trial_end and datetime.utcnow() > trial_end)
        bloqueado = bool(row["is_blocked"])

        if expirado and (not bloqueado or normalizar_status_assinatura(row["subscription_status"]) != "expired"):
            conn.execute("""
                UPDATE usuarios
                SET subscription_status = 'expired',
                    status_assinatura = 'expired',
                    is_blocked = 1
                WHERE id = ? AND empresa = ?
            """, (usuario_id, empresa))
            conn.commit()
            row = conn.execute("""
                SELECT id, plan_type, trial_end_date, subscription_status, is_blocked
                FROM usuarios
                WHERE id = ? AND empresa = ?
            """, (usuario_id, empresa)).fetchone()

        return dict(row) if row else None


def obter_status_trial_usuario(usuario_id, empresa):
    row = _garantir_status_trial_usuario(usuario_id, empresa)
    if not row:
        return None
    if (row.get("plan_type") or "").strip().lower() != "trial":
        return None

    trial_end = _parse_sqlite_dt(row.get("trial_end_date"))
    agora = datetime.utcnow()
    dias_restantes = None
    if trial_end:
        delta = trial_end - agora
        dias_restantes = max(0, int((delta.total_seconds() + 86399) // 86400))

    status_norm = normalizar_status_assinatura(row.get("subscription_status"))
    bloqueado = bool(row.get("is_blocked")) or status_norm == "expired"
    return {
        "plan_type": "trial",
        "trial_end_date": row.get("trial_end_date"),
        "dias_restantes": dias_restantes,
        "bloqueado": bloqueado,
    }


def mensagem_banner_trial(dias_restantes, bloqueado):
    if bloqueado:
        return "Seu teste expirou"
    if dias_restantes is None:
        return "Voce esta no periodo gratis"
    if dias_restantes >= 4:
        return "Voce esta no periodo gratis"
    if dias_restantes == 3:
        return "Faltam 3 dias para terminar seu teste"
    if dias_restantes == 2:
        return "Seu teste termina em 2 dias"
    if dias_restantes == 1:
        return "Ultimo dia de teste gratuito"


def empresa_em_trial_ativo(empresa):
    if not empresa:
        return False
    with conectar() as conn:
        row = conn.execute("""
            SELECT 1
            FROM usuarios
            WHERE empresa = ?
              AND lower(COALESCE(plan_type, plano, '')) IN ('trial', 'teste')
              AND lower(COALESCE(subscription_status, status_assinatura, 'trial')) IN ('trial', 'teste')
              AND COALESCE(is_blocked, 0) = 0
              AND (
                    trial_end_date IS NULL
                    OR datetime(trial_end_date) > datetime('now')
              )
            LIMIT 1
        """, (empresa,)).fetchone()
    return row is not None
    return "Seu teste expirou"


def garantir_empresa_dados_basico(empresa, email, telefone):
    empresa_txt = (empresa or "").strip()
    if not empresa_txt:
        return
    with conectar() as conn:
        existe = conn.execute("""
            SELECT 1 FROM empresa_dados WHERE empresa = ? LIMIT 1
        """, (empresa_txt,)).fetchone()
        if existe:
            return
        conn.execute("""
            INSERT INTO empresa_dados (
                empresa, razao_social, nome_fantasia, cnpj_cpf,
                telefone, email, endereco, numero, bairro,
                cidade, estado, cep, logo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
        """, (
            empresa_txt,
            empresa_txt,
            empresa_txt,
            "",
            (telefone or "").strip(),
            (email or "").strip().lower(),
            "Nao informado",
            "S/N",
            "Nao informado",
            "Nao informado",
            "--",
            "00000-000",
        ))
        conn.commit()


def inicializar_empresa_padrao(empresa, email="", telefone=""):
    empresa_txt = (empresa or "").strip()
    if not empresa_txt:
        return
    garantir_empresa_dados_basico(empresa_txt, email, telefone)
    criar_horarios_padrao(empresa_txt)
    criar_status_padrao(empresa_txt)
    criar_notificacoes_padrao(empresa_txt)
    atualizar_cores_status_padrao(empresa_txt)


def public_base_url():
    # Base publica opcional para montar URLs de callback em provedores externos.
    base = (os.getenv("PUBLIC_BASE_URL") or "").strip()
    return base.rstrip("/") if base else ""


def external_url_for(endpoint, **values):
    # Gera URL externa consistente, usando PUBLIC_BASE_URL quando definido.
    base = public_base_url()
    if base:
        path = url_for(endpoint, _external=False, **values)
        return f"{base}{path}"
    return url_for(endpoint, _external=True, **values)


def eh_usuario_dev(email):
    return (email or "").strip().lower() == DEV_USER_EMAIL.lower()


def eh_usuario_proprietario(email):
    email_norm = (email or "").strip().lower()
    if not email_norm:
        return False
    if email_norm == DEV_USER_EMAIL.lower():
        return True
    if OWNER_LOGIN_ENABLED and email_norm == OWNER_LOGIN_EMAIL:
        return True
    return False


def usuario_sessao_eh_proprietario():
    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")
    if not usuario_id or not empresa:
        return False
    with conectar() as conn:
        row = conn.execute("""
            SELECT email
            FROM usuarios
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (usuario_id, empresa)).fetchone()
    return bool(row and eh_usuario_proprietario(row["email"]))


def garantir_sessao_admin_proprietario():
    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")
    if not usuario_id or not empresa:
        return False

    with conectar() as conn:
        row = conn.execute("""
            SELECT email
            FROM usuarios
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (usuario_id, empresa)).fetchone()

        email = ((row["email"] if row else "") or "").strip().lower()
        if not eh_usuario_proprietario(email):
            return False

        admin = conn.execute("""
            SELECT id
            FROM admins
            WHERE empresa = ? AND lower(email) = ?
            LIMIT 1
        """, (empresa, email)).fetchone()

        if not admin:
            conn.execute("""
                INSERT INTO admins (empresa, email, senha)
                VALUES (?, ?, ?)
            """, (empresa, email, gerar_hash_senha(secrets.token_urlsafe(32))))
            conn.commit()
            admin = conn.execute("""
                SELECT id
                FROM admins
                WHERE empresa = ? AND lower(email) = ?
                LIMIT 1
            """, (empresa, email)).fetchone()

    if not admin:
        return False

    session["admin_id"] = admin["id"]
    session["admin_empresa"] = empresa
    session.permanent = True
    return True


def sessao_admin_ativa():
    empresa = session.get("empresa")
    if session.get("admin_id") and session.get("admin_empresa") == empresa:
        return True
    return garantir_sessao_admin_proprietario()


def _limpar_invisiveis(texto):
    # Remove caracteres comuns "invisiveis" que aparecem em copy/paste (ex: WhatsApp).
    return (texto or "").replace("\u200b", "").replace("\ufeff", "")


def remover_acentos(texto):
    txt = _limpar_invisiveis(texto)
    normalizado = unicodedata.normalize("NFD", txt)
    sem_acentos = "".join(c for c in normalizado if unicodedata.category(c) != "Mn")
    return unicodedata.normalize("NFC", sem_acentos)


def normalizar_cabecalho_planilha(valor):
    txt = remover_acentos(str(valor or ""))
    txt = re.sub(r"\s+", " ", txt).strip().upper()
    return txt


def _somente_digitos(valor):
    return re.sub(r"\D+", "", str(valor or ""))


def _valor_texto_planilha(valor):
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return str(valor).strip()


def normalizar_email(email):
    email = _limpar_invisiveis(email)
    email = re.sub(r"\s+", "", email or "")
    return email.strip().lower()


def email_valido(email):
    em = normalizar_email(email)
    if not em:
        return False
    return bool(re.fullmatch(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$", em))


def normalizar_senha(senha):
    # Para senha, removemos somente invisiveis e espacos nas pontas.
    return _limpar_invisiveis(senha).strip()


def normalizar_texto_chat(texto):
    txt = remover_acentos((texto or "").lower())
    txt = re.sub(r"[^\w\s]", " ", txt, flags=re.UNICODE)
    txt = re.sub(r"\s+", " ", txt, flags=re.UNICODE).strip()
    return txt


SUPPORT_INTENTS = [
    {"id": "primeiros_passos", "terms": ["primeiros passos", "como comecar", "comecar", "inicio", "primeiro acesso", "configuracao inicial", "onboarding"]},
    {"id": "implantacao_equipe", "terms": ["implantacao", "implantar", "configurar equipe", "equipe", "colaboradores", "usuarios", "permissoes", "comissoes", "horario da equipe", "onboarding equipe"]},
    {"id": "agenda", "terms": ["agenda", "agendamento", "agendar", "horario", "horarios", "marcar", "reagendar"]},
    {"id": "clientes", "terms": ["cliente", "clientes", "cadastro cliente", "telefone cliente", "ficha", "aniversario"]},
    {"id": "crm", "terms": ["crm", "recorrencia", "reativacao", "relacionamento", "retencao", "retorno de cliente"]},
    {"id": "checkout", "terms": ["checkout", "check out", "pagamento", "finalizar atendimento", "forma de pagamento"]},
    {"id": "servicos", "terms": ["servico", "servicos", "duracao", "valor do servico", "preco", "categorias"]},
    {"id": "relatorios", "terms": ["relatorio", "relatorios", "resultado", "filtro", "analise"]},
    {"id": "dashboard", "terms": ["dashboard", "indicador", "grafico", "metricas", "painel"]},
    {"id": "despesas", "terms": ["despesa", "despesas", "gasto", "custos", "custo fixo", "receita", "entrada de caixa"]},
    {"id": "configuracoes", "terms": ["configuracao", "configuracoes", "permissao", "usuarios", "comissao", "horario de funcionamento", "empresa"]},
    {"id": "perfil", "terms": ["perfil", "foto", "usuario"]},
    {"id": "tutorial", "terms": ["tutorial", "como usar", "passo a passo"]},
    {"id": "faq", "terms": ["faq", "duvida frequente", "pergunta frequente"]},
    {"id": "suporte_humano", "terms": ["suporte humano", "atendente", "falar com alguem", "falar com suporte", "falar com o suporte", "quero falar com suporte", "whatsapp", "email"]},
    {"id": "erro", "terms": ["erro", "bug", "travou", "nao funciona", "nao abre", "falhou"]},
    {"id": "curiosidades", "terms": ["curiosidade", "curiosidades", "o que o sistema faz", "funcionalidades"]},
]

SUPPORT_GUIDES = {
    "primeiros_passos": {
        "resumo": "Para comecar bem no Goagendy, faca uma configuracao inicial rapida.",
        "passos": "Passo a passo: 1) Configure Empresa e Horarios em Configuracoes. 2) Cadastre Servicos. 3) Cadastre Clientes. 4) Crie o primeiro agendamento na Agenda. 5) Finalize no Checkout para registrar pagamento."
    },
    "implantacao_equipe": {
        "resumo": "Para implantar a equipe, organize usuarios, permissoes, comissoes e horarios.",
        "passos": "Passo a passo: 1) Configuracoes > Usuarios: cadastre cada colaborador. 2) Defina permissoes por perfil. 3) Configure comissoes por profissional. 4) Ajuste horarios de funcionamento e agenda da equipe. 5) Faca um agendamento de teste e conclua no Checkout."
    },
    "agenda": {
        "resumo": "Na Agenda voce cria, edita e organiza horarios.",
        "passos": "Passo a passo: 1) Abra Agenda. 2) Selecione data e horario. 3) Escolha cliente e servico. 4) Salve."
    },
    "clientes": {
        "resumo": "Em Clientes voce cadastra e atualiza o historico completo.",
        "passos": "Passo a passo: 1) Abra Clientes. 2) Clique em adicionar. 3) Preencha os dados. 4) Salve."
    },
    "crm": {
        "resumo": "No CRM voce trabalha recorrencia e reativacao.",
        "passos": "Passo a passo: 1) Abra CRM. 2) Filtre clientes sem retorno. 3) Acione contato e registre status."
    },
    "checkout": {
        "resumo": "No Checkout voce finaliza atendimento e registra pagamento.",
        "passos": "Passo a passo: 1) Abra Checkout. 2) Selecione atendimento. 3) Informe pagamento. 4) Confirme."
    },
    "servicos": {
        "resumo": "Em Servicos voce define nome, valor e duracao.",
        "passos": "Passo a passo: 1) Abra Servicos. 2) Clique em novo servico. 3) Configure valor e duracao. 4) Salve."
    },
    "relatorios": {
        "resumo": "Em Relatorios voce acompanha desempenho e resultados.",
        "passos": "Passo a passo: 1) Abra Relatorios. 2) Defina periodo e filtros. 3) Analise os indicadores."
    },
    "dashboard": {
        "resumo": "No Dashboard voce ve uma visao geral do negocio.",
        "passos": "Passo a passo: 1) Abra Dashboard. 2) Verifique os indicadores principais. 3) Compare com Relatorios."
    },
    "despesas": {
        "resumo": "Na tela de Despesas voce registra gastos e custos.",
        "passos": "Passo a passo: 1) Abra Despesas. 2) Adicione categoria e valor. 3) Salve para consolidar no financeiro."
    },
    "configuracoes": {
        "resumo": "Em Configuracoes voce ajusta horarios, notificacoes, comissoes e usuarios.",
        "passos": "Passo a passo: 1) Abra Configuracoes. 2) Escolha o modulo (empresa, horarios, usuarios etc). 3) Salve."
    },
    "perfil": {
        "resumo": "No Perfil voce atualiza foto e dados do usuario.",
        "passos": "Passo a passo: 1) Abra Perfil. 2) Edite os campos. 3) Salve as alteracoes."
    },
    "tutorial": {
        "resumo": "O Tutorial mostra o passo a passo de uso do sistema.",
        "passos": "Voce encontra o Tutorial no menu lateral e nas opcoes do perfil."
    },
    "faq": {
        "resumo": "O FAQ reune as duvidas mais comuns.",
        "passos": "Abra FAQ pelo menu de suporte para respostas rapidas."
    },
    "suporte_humano": {
        "resumo": "Se voce quiser falar com nossa equipe, eu encaminho o caso e o atendimento continua por aqui.",
        "passos": "Quando voce pedir suporte humano, eu pauso a automacao e aviso para aguardar o retorno do time no proprio chat."
    },
    "erro": {
        "resumo": "Consigo te ajudar a diagnosticar erros por tela.",
        "passos": "Me diga: em qual tela ocorreu, qual acao voce fez, e qual mensagem apareceu."
    },
    "curiosidades": {
        "resumo": "O Goagendy integra Agenda, Clientes, CRM, Checkout, Relatorios, Dashboard e financeiro no mesmo fluxo.",
        "passos": "Dica: use CRM + Relatorios para aumentar retorno de clientes e medir resultado."
    },
}

SUPPORT_INTENT_LABELS = {
    "primeiros_passos": "Primeiros passos",
    "implantacao_equipe": "Implantacao da equipe",
    "agenda": "Agenda",
    "clientes": "Clientes",
    "crm": "CRM",
    "checkout": "Checkout",
    "servicos": "Servicos",
    "relatorios": "Relatorios",
    "dashboard": "Dashboard",
    "despesas": "Despesas",
    "configuracoes": "Configuracoes",
    "perfil": "Perfil",
    "tutorial": "Tutorial",
    "faq": "FAQ",
    "suporte_humano": "Suporte humano",
    "erro": "erro",
    "curiosidades": "curiosidades",
}


def inferir_intencao_por_path(path):
    p = (path or "").lower()
    if "/agenda" in p:
        return "agenda"
    if "/clientes" in p:
        return "clientes"
    if "/crm" in p:
        return "crm"
    if "/checkout" in p:
        return "checkout"
    if "/servicos" in p:
        return "servicos"
    if "/relatorios" in p:
        return "relatorios"
    if "/dashboard" in p:
        return "dashboard"
    if "/despesas" in p:
        return "despesas"
    if "/config" in p:
        return "configuracoes"
    if "/perfil" in p:
        return "perfil"
    if "/tutorial" in p:
        return "tutorial"
    if "/faq" in p:
        return "faq"
    return ""


def detectar_intencao_chat(texto, path=""):
    q = normalizar_texto_chat(texto)
    tokens = [t for t in q.split(" ") if t]
    ranked = []
    for intent in SUPPORT_INTENTS:
        score = 0.0
        for term in intent["terms"]:
            t_norm = normalizar_texto_chat(term)
            if not t_norm:
                continue
            if t_norm in q:
                score += max(2, len(t_norm.split(" ")))
                continue
            term_tokens = t_norm.split(" ")
            overlap = 0
            for tt in term_tokens:
                if any((tk == tt) or tk.startswith(tt) or tt.startswith(tk) for tk in tokens):
                    overlap += 1
            score += overlap * 0.6
        ranked.append({"id": intent["id"], "score": score})

    ranked.sort(key=lambda x: x["score"], reverse=True)
    top = ranked[0] if ranked else {"id": "", "score": 0}
    second = ranked[1] if len(ranked) > 1 else {"id": "", "score": 0}
    if top["score"] < 1:
        page_intent = inferir_intencao_por_path(path)
        return {
            "id": page_intent,
            "confidence": 0.4 if page_intent else 0.0,
            "ranked": ranked,
        }
    confidence = round(top["score"] / (top["score"] + second["score"] + 0.01), 2)
    return {"id": top["id"], "confidence": confidence, "ranked": ranked}


def _has_any(texto_norm, termos):
    return any((t in texto_norm) for t in termos)


def _quer_suporte_humano(texto_norm):
    if not texto_norm:
        return False
    if _has_any(texto_norm, ["whatsapp", "zap", "wpp", "atendente", "suporte humano"]):
        return True
    return ("suporte" in texto_norm) and _has_any(texto_norm, ["falar", "contato", "atendimento", "ajuda"])


def _support_contexto_inicial():
    return {
        "lastIntent": "",
        "lastQuestionType": "",
        "activeFlow": "",
        "flowStep": 0,
        "diagnostics": {"screen": "", "action": "", "errorMessage": ""}
    }


def _normalizar_contexto_chat(contexto):
    base = _support_contexto_inicial()
    if not isinstance(contexto, dict):
        return base

    base["lastIntent"] = str(contexto.get("lastIntent") or "").strip()
    base["lastQuestionType"] = str(contexto.get("lastQuestionType") or "").strip()
    base["activeFlow"] = str(contexto.get("activeFlow") or "").strip()
    try:
        base["flowStep"] = int(contexto.get("flowStep") or 0)
    except Exception:
        base["flowStep"] = 0

    diag = contexto.get("diagnostics")
    if isinstance(diag, dict):
        base["diagnostics"]["screen"] = str(diag.get("screen") or "").strip()
        base["diagnostics"]["action"] = str(diag.get("action") or "").strip()
        base["diagnostics"]["errorMessage"] = str(diag.get("errorMessage") or "").strip()
    return base


def _mensagem_aguardo_suporte_humano():
    return "Perfeito. Ja encaminhei seu atendimento para nossa equipe. Aguarde um instante que alguem vai responder por aqui."


def _conversa_suporte_em_fluxo_manual(conversa):
    if not conversa:
        return False
    return (not bool(conversa["automacao_ativa"])) or bool((conversa["atendimento_assumido_por"] or "").strip())


def responder_chat_suporte(mensagem, path, contexto=None):
    ctx = _normalizar_contexto_chat(contexto)
    q = normalizar_texto_chat(mensagem)
    if not q:
        return "Pode me dizer o que voce precisa no Goagendy?", ctx

    if ctx["activeFlow"] == "diagnostic_implantacao":
        if _has_any(q, ["cancelar", "parar", "deixa", "esquecer"]):
            return "Sem problemas. Se quiser, eu te passo novamente o passo a passo de implantacao da equipe.", _support_contexto_inicial()
        if ctx["flowStep"] <= 1:
            ctx["diagnostics"]["screen"] = mensagem.strip()
            ctx["flowStep"] = 2
            return "Perfeito. Qual acao voce tentou fazer (ex.: cadastrar usuario, ajustar permissao, definir comissao)?", ctx
        if ctx["flowStep"] == 2:
            ctx["diagnostics"]["action"] = mensagem.strip()
            ctx["flowStep"] = 3
            return "Entendi. Qual mensagem apareceu? Se nao apareceu nenhuma, responda: sem mensagem.", ctx
        ctx["diagnostics"]["errorMessage"] = mensagem.strip()
        screen = ctx["diagnostics"]["screen"]
        action = ctx["diagnostics"]["action"]
        error_message = ctx["diagnostics"]["errorMessage"]
        return (
            f'Resumo da implantacao: tela "{screen}", acao "{action}", mensagem "{error_message}". '
            "Checklist de implantacao: 1) confirme se o usuario logado tem permissao de admin, "
            "2) revise campos obrigatorios (nome, email, perfil, regra de comissao), "
            "3) valide se nao ha cadastro duplicado de usuario/email, 4) salve e recarregue a pagina (Ctrl+F5). "
            f"Se persistir, envie esse resumo ao suporte humano no WhatsApp {suporte_whatsapp_numero()} para prioridade.",
            _support_contexto_inicial(),
        )

    if ctx["activeFlow"] == "diagnostic":
        if _has_any(q, ["cancelar", "parar", "deixa", "esquecer"]):
            return "Sem problemas. Se quiser, posso te orientar por modulo ou acionar suporte humano.", _support_contexto_inicial()
        if ctx["flowStep"] <= 1:
            ctx["diagnostics"]["screen"] = mensagem.strip()
            ctx["flowStep"] = 2
            return "Perfeito. O que voce estava tentando fazer quando ocorreu o problema?", ctx
        if ctx["flowStep"] == 2:
            ctx["diagnostics"]["action"] = mensagem.strip()
            ctx["flowStep"] = 3
            return "Entendi. Qual foi a mensagem exibida? Se nao apareceu mensagem, responda: sem mensagem.", ctx
        ctx["diagnostics"]["errorMessage"] = mensagem.strip()
        screen = ctx["diagnostics"]["screen"]
        action = ctx["diagnostics"]["action"]
        error_message = ctx["diagnostics"]["errorMessage"]
        return (
            f'Resumo do diagnostico: tela "{screen}", acao "{action}", mensagem "{error_message}". '
            "Checklist rapido: 1) atualize a pagina (Ctrl+F5), 2) tente novamente em aba anonima, "
            f"3) valide campos obrigatorios e conexao. Se persistir, envie esse resumo no WhatsApp {suporte_whatsapp_numero()} para priorizar o atendimento.",
            _support_contexto_inicial(),
        )

    if _has_any(q, ["oi", "ola", "bom dia", "boa tarde", "boa noite", "e ai"]):
        ctx["lastQuestionType"] = ""
        return "Ola! Posso te ajudar com Primeiros passos, Agenda, Clientes, CRM, Checkout, Servicos, Relatorios, Dashboard, Despesas e Configuracoes.", ctx

    if _has_any(q, ["obrigado", "obrigada", "valeu"]):
        ctx["lastQuestionType"] = ""
        return "Perfeito. Se quiser, te guio no proximo passo dentro do sistema.", ctx

    if _quer_suporte_humano(q) or _has_any(q, ["falar com alguem", "falar com suporte", "falar com o suporte", "quero falar com suporte"]):
        ctx["lastIntent"] = "suporte_humano"
        ctx["lastQuestionType"] = ""
        ctx["activeFlow"] = ""
        ctx["flowStep"] = 0
        return _mensagem_aguardo_suporte_humano(), ctx

    if (
        _has_any(q, ["sim", "quero", "pode", "ok", "claro"])
        and ctx["lastQuestionType"] == "offer_steps"
        and ctx["lastIntent"] in SUPPORT_GUIDES
    ):
        ctx["lastQuestionType"] = ""
        return SUPPORT_GUIDES[ctx["lastIntent"]]["passos"], ctx

    termos_erro = ["erro", "bug", "travou", "nao funciona", "nao abre", "falhou"]
    termos_implantacao = ["implantacao", "implantar", "equipe", "usuario", "usuarios", "permissao", "permissoes", "comissao", "comissoes", "horarios"]
    if _has_any(q, termos_erro) and (_has_any(q, termos_implantacao) or ctx.get("lastIntent") == "implantacao_equipe"):
        ctx["activeFlow"] = "diagnostic_implantacao"
        ctx["flowStep"] = 1
        ctx["lastIntent"] = "implantacao_equipe"
        ctx["diagnostics"] = {"screen": "", "action": "", "errorMessage": ""}
        return "Vamos focar na implantacao da equipe. Em qual tela ocorreu (Usuarios, Permissoes, Comissoes ou Horarios)?", ctx

    if _has_any(q, termos_erro):
        ctx["activeFlow"] = "diagnostic"
        ctx["flowStep"] = 1
        ctx["diagnostics"] = {"screen": "", "action": "", "errorMessage": ""}
        return "Vamos resolver isso juntos. Primeiro: em qual tela aconteceu (Agenda, Clientes, Checkout etc)?", ctx

    detect = detectar_intencao_chat(q, path)
    intent = detect.get("id") or ""
    guide = SUPPORT_GUIDES.get(intent)
    if guide:
        ctx["lastIntent"] = intent
        if intent == "suporte_humano":
            ctx["lastQuestionType"] = ""
            ctx["activeFlow"] = ""
            ctx["flowStep"] = 0
            return _mensagem_aguardo_suporte_humano(), ctx
        if _has_any(q, ["como", "passo", "configurar", "onde", "tutorial"]):
            ctx["lastQuestionType"] = ""
            return f'{guide["resumo"]} {guide["passos"]}', ctx

        confidence = float(detect.get("confidence") or 0.0)
        if 0 < confidence < 0.56:
            alts = []
            for item in detect.get("ranked") or []:
                alt_id = item.get("id") or ""
                if alt_id and alt_id != intent and (item.get("score") or 0) > 0:
                    alts.append(SUPPORT_INTENT_LABELS.get(alt_id, alt_id))
                if len(alts) >= 2:
                    break
            if alts:
                ctx["lastQuestionType"] = ""
                return (
                    f'Entendi algo relacionado a {SUPPORT_INTENT_LABELS.get(intent, intent)}, '
                    f'mas posso estar confundindo com {", ".join(alts)}. Pode me dizer seu objetivo em 1 frase?',
                    ctx,
                )

        ctx["lastQuestionType"] = "offer_steps"
        return f'{guide["resumo"]} Quer que eu te passe o passo a passo rapido?', ctx

    inferred = inferir_intencao_por_path(path)
    if inferred and inferred in SUPPORT_GUIDES:
        ctx["lastIntent"] = inferred
        ctx["lastQuestionType"] = "offer_steps"
        return (
            f'Voce esta em um contexto relacionado a {SUPPORT_INTENT_LABELS.get(inferred, inferred)}. '
            f'{SUPPORT_GUIDES[inferred]["resumo"]} Quer o passo a passo?',
            ctx,
        )

    ctx["lastQuestionType"] = ""
    return (
        "Posso te orientar em Primeiros passos, Agenda, Clientes, CRM, Checkout, Servicos, Relatorios, Dashboard, "
        "Despesas, Configuracoes, Tutorial e FAQ. Me diga o modulo ou objetivo.",
        ctx,
    )


def support_chat_openai_ativo():
    if SUPPORT_CHAT_ENGINE == "rules":
        return False
    if SUPPORT_CHAT_ENGINE == "ollama":
        return False
    if SUPPORT_CHAT_ENGINE == "openai":
        return bool(OPENAI_API_KEY)
    return bool(OPENAI_API_KEY)


def support_chat_ollama_ativo():
    if SUPPORT_CHAT_ENGINE == "rules":
        return False
    if SUPPORT_CHAT_ENGINE == "openai":
        return False
    if SUPPORT_CHAT_ENGINE == "ollama":
        return True
    # auto: prefere OpenAI quando houver chave; sem chave tenta Ollama local.
    return not bool(OPENAI_API_KEY)


def responder_chat_suporte_ollama(mensagem, path, contexto=None):
    sistema = (
        "Voce e o assistente de suporte do Goagendy. Responda em portugues do Brasil, com objetividade. "
        "Ajude no uso dos modulos Agenda, Clientes, CRM, Checkout, Servicos, Relatorios, Dashboard, "
        "Despesas, Configuracoes, Tutorial e FAQ. Se pedirem suporte humano, confirme que o caso "
        "foi encaminhado e oriente a aguardar porque alguem da equipe vai responder por aqui."
    )
    contexto_limpo = _normalizar_contexto_chat(contexto)
    prompt = (
        f"{sistema}\n\n"
        f"Caminho atual: {path or '-'}\n"
        f"Contexto da conversa: {contexto_limpo}\n"
        f"Mensagem do usuario: {mensagem}\n"
        "Resposta:"
    )
    url = f"{OLLAMA_BASE_URL}/api/generate"
    body = {
        "model": SUPPORT_CHAT_OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
    }
    try:
        resp = requests.post(url, json=body, timeout=SUPPORT_CHAT_OLLAMA_TIMEOUT)
        if resp.status_code >= 400:
            logger_support_ai.warning(
                "Falha Ollama support chat: status=%s body=%s",
                resp.status_code,
                (resp.text or "")[:800],
            )
            return ""
        payload = resp.json() or {}
        return str(payload.get("response") or "").strip()
    except Exception:
        logger_support_ai.exception("Erro ao consultar Ollama no suporte.")
        return ""


def _extrair_texto_openai_responses(payload):
    texto = str(payload.get("output_text") or "").strip()
    if texto:
        return texto

    blocos = []
    for item in payload.get("output") or []:
        if item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            ctype = content.get("type")
            if ctype in {"output_text", "text"}:
                t = str(content.get("text") or "").strip()
                if t:
                    blocos.append(t)
    return "\n".join(blocos).strip()


def responder_chat_suporte_openai(mensagem, path, contexto=None):
    if not OPENAI_API_KEY:
        return ""

    sistema = (
        "Voce e o assistente de suporte do Goagendy. Responda em portugues do Brasil, com objetividade e tom profissional. "
        "Ajude o usuario a usar os modulos Agenda, Clientes, CRM, Checkout, Servicos, Relatorios, Dashboard, Despesas, "
        "Configuracoes, Tutorial e FAQ. Quando houver erro, conduza um diagnostico pedindo: tela, acao e mensagem. "
        "Se o usuario pedir atendimento humano, confirme o encaminhamento e diga para aguardar porque alguem da equipe vai responder por aqui."
    )
    contexto_limpo = _normalizar_contexto_chat(contexto)
    user_prompt = (
        f"Caminho atual da pagina: {path or '-'}\n"
        f"Contexto de conversa: {contexto_limpo}\n"
        f"Mensagem do usuario: {mensagem}"
    )

    url = f"{OPENAI_BASE_URL}/responses"
    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }
    body = {
        "model": SUPPORT_CHAT_OPENAI_MODEL,
        "max_output_tokens": SUPPORT_CHAT_OPENAI_MAX_OUTPUT_TOKENS,
        "input": [
            {"role": "system", "content": [{"type": "input_text", "text": sistema}]},
            {"role": "user", "content": [{"type": "input_text", "text": user_prompt}]},
        ],
    }
    try:
        resp = requests.post(url, headers=headers, json=body, timeout=SUPPORT_CHAT_OPENAI_TIMEOUT)
        if resp.status_code >= 400:
            logger_support_ai.warning(
                "Falha OpenAI support chat: status=%s body=%s",
                resp.status_code,
                (resp.text or "")[:800],
            )
            return ""
        payload = resp.json()
        return _extrair_texto_openai_responses(payload)
    except Exception:
        logger_support_ai.exception("Erro ao consultar OpenAI no suporte.")
        return ""


def eh_login_dono(email, senha):
    if not OWNER_LOGIN_ENABLED:
        return False
    email_norm = normalizar_email(email)
    senha_norm = normalizar_senha(senha)
    if not email_norm or not senha_norm:
        return False
    if email_norm != OWNER_LOGIN_EMAIL:
        return False
    # compare_digest evita timing attacks em comparacao de segredo
    return secrets.compare_digest(senha_norm, OWNER_LOGIN_SENHA)


def _deve_exibir_boas_vindas_hoje(usuario_id, empresa):
    try:
        hoje = date.today().isoformat()
        with conectar() as conn:
            row = conn.execute("""
                SELECT boas_vindas_ultima_data
                FROM usuarios
                WHERE id = ? AND empresa = ?
                LIMIT 1
            """, (usuario_id, empresa)).fetchone()
        ultima_data = (row["boas_vindas_ultima_data"] if row else "") or ""
        return str(ultima_data).strip() != hoje
    except Exception:
        return True


def _marcar_boas_vindas_exibida_hoje(usuario_id, empresa):
    try:
        hoje = date.today().isoformat()
        with conectar() as conn:
            conn.execute("""
                UPDATE usuarios
                SET boas_vindas_ultima_data = ?
                WHERE id = ? AND empresa = ?
            """, (hoje, usuario_id, empresa))
            conn.commit()
    except Exception:
        pass


def _deve_exibir_notificacao_card_hoje(usuario_id, empresa):
    # Modo teste: sempre exibe em qualquer login.
    return True


def _marcar_notificacao_card_exibida_hoje(usuario_id, empresa):
    try:
        hoje = date.today().isoformat()
        with conectar() as conn:
            conn.execute("""
                UPDATE usuarios
                SET ultima_notificacao_card_data = ?
                WHERE id = ? AND empresa = ?
            """, (hoje, usuario_id, empresa))
            conn.commit()
    except Exception:
        pass


def autenticar_login_dono():
    if not OWNER_LOGIN_ENABLED:
        return False
    if not senha_forte(OWNER_LOGIN_SENHA):
        return False
    senha_hash = gerar_hash_senha(OWNER_LOGIN_SENHA)
    with conectar() as conn:
        usuario = conn.execute("""
            SELECT id, empresa
            FROM usuarios
            WHERE email = ?
        """, (OWNER_LOGIN_EMAIL,)).fetchone()
        if not usuario:
            conn.execute("""
                INSERT INTO usuarios
                (nome, numero, email, empresa, senha, pode_servicos, pode_profissionais, pode_comissoes, pode_faturamento, pode_configuracoes, plano, status_assinatura, pago_em)
                VALUES (?, ?, ?, ?, ?, 1, 1, 1, 1, 1, ?, 'active', datetime('now'))
            """, (
                OWNER_LOGIN_NOME,
                OWNER_LOGIN_NUMERO,
                OWNER_LOGIN_EMAIL,
                OWNER_LOGIN_EMPRESA,
                senha_hash,
                OWNER_LOGIN_PLANO
            ))
            usuario_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
            empresa = OWNER_LOGIN_EMPRESA
        else:
            conn.execute("""
                UPDATE usuarios
                SET nome = ?,
                    numero = ?,
                    empresa = ?,
                    plano = ?,
                    senha = ?,
                    status_assinatura = 'active',
                    pago_em = datetime('now')
                WHERE email = ?
            """, (
                OWNER_LOGIN_NOME,
                OWNER_LOGIN_NUMERO,
                OWNER_LOGIN_EMPRESA,
                OWNER_LOGIN_PLANO,
                senha_hash,
                OWNER_LOGIN_EMAIL
            ))
            usuario_id = usuario["id"]
            empresa = usuario["empresa"] or OWNER_LOGIN_EMPRESA
        conn.commit()

    session.clear()
    session["usuario_id"] = usuario_id
    session["empresa"] = empresa
    session["show_init_loader"] = True
    session["show_welcome_after_login"] = _deve_exibir_boas_vindas_hoje(usuario_id, empresa)
    session["show_daily_notification_card"] = _deve_exibir_notificacao_card_hoje(usuario_id, empresa)
    session.permanent = True

    inicializar_empresa_padrao(session["empresa"])
    return True


def autenticar_usuario_dev_suporte():
    garantir_usuario_dev()
    with conectar() as conn:
        usuario_dev = conn.execute("""
            SELECT id, empresa
            FROM usuarios
            WHERE email = ?
        """, (DEV_USER_EMAIL,)).fetchone()
    if not usuario_dev:
        return False
    session["usuario_id"] = usuario_dev["id"]
    session["empresa"] = usuario_dev["empresa"]
    session["show_init_loader"] = True
    session["show_welcome_after_login"] = _deve_exibir_boas_vindas_hoje(usuario_dev["id"], usuario_dev["empresa"])
    session["show_daily_notification_card"] = _deve_exibir_notificacao_card_hoje(usuario_dev["id"], usuario_dev["empresa"])
    inicializar_empresa_padrao(session["empresa"])
    return True


def arquivo_imagem_valido(arquivo):
    if not arquivo or not arquivo.filename:
        return False
    ext = os.path.splitext(secure_filename(arquivo.filename))[1].lower()
    if ext not in EXTENSOES_IMAGEM_PERMITIDAS:
        return False
    mimetype = (arquivo.mimetype or "").lower()
    if mimetype and not mimetype.startswith("image/"):
        return False
    return True


def arquivo_suporte_valido(arquivo):
    if not arquivo or not arquivo.filename:
        return False
    ext = os.path.splitext(secure_filename(arquivo.filename))[1].lower()
    if ext not in EXTENSOES_SUPORTE_PERMITIDAS:
        return False
    tamanho = getattr(arquivo, "content_length", None)
    if tamanho and tamanho > (SUPORTE_ANEXO_MAX_MB * 1024 * 1024):
        return False
    return True


def _limpar_tentativas_auth(agora_ts):
    expira_antes = agora_ts - AUTH_JANELA_SEGUNDOS
    for chave in list(_auth_tentativas.keys()):
        eventos = [ts for ts in _auth_tentativas[chave] if ts >= expira_antes]
        if eventos:
            _auth_tentativas[chave] = eventos
        else:
            _auth_tentativas.pop(chave, None)


def _separar_escopo_chave(chave):
    if ":" in chave:
        escopo, valor = chave.split(":", 1)
        return escopo, valor
    return "auth", chave


def _limpar_tentativas_auth_db(agora_ts):
    with conectar() as conn:
        conn.execute("""
            DELETE FROM auth_attempts
            WHERE (bloqueado_ate IS NOT NULL AND bloqueado_ate < ?)
               OR (bloqueado_ate IS NULL AND ultima_ts < ?)
        """, (agora_ts - 5, agora_ts - AUTH_JANELA_SEGUNDOS))
        conn.commit()


def auth_bloqueado(chave):
    agora = int(time.time())
    escopo, valor = _separar_escopo_chave(chave)
    with _auth_lock:
        _limpar_tentativas_auth(agora)
        memoria_bloqueada = len(_auth_tentativas.get(chave, [])) >= AUTH_MAX_TENTATIVAS
    if memoria_bloqueada:
        return True
    try:
        _limpar_tentativas_auth_db(agora)
        with conectar() as conn:
            row = conn.execute("""
                SELECT bloqueado_ate
                FROM auth_attempts
                WHERE escopo = ? AND chave = ?
            """, (escopo, valor)).fetchone()
        return bool(row and row["bloqueado_ate"] and row["bloqueado_ate"] > agora)
    except Exception:
        return False


def registrar_falha_auth(chave):
    agora = int(time.time())
    escopo, valor = _separar_escopo_chave(chave)
    with _auth_lock:
        _limpar_tentativas_auth(agora)
        _auth_tentativas.setdefault(chave, []).append(agora)
    try:
        with conectar() as conn:
            row = conn.execute("""
                SELECT tentativas, primeira_ts
                FROM auth_attempts
                WHERE escopo = ? AND chave = ?
            """, (escopo, valor)).fetchone()
            if not row:
                conn.execute("""
                    INSERT INTO auth_attempts
                    (escopo, chave, tentativas, primeira_ts, ultima_ts, bloqueado_ate)
                    VALUES (?, ?, 1, ?, ?, NULL)
                """, (escopo, valor, agora, agora))
                conn.commit()
                return
            tentativas = int(row["tentativas"] or 0) + 1
            primeira_ts = int(row["primeira_ts"] or agora)
            if (agora - primeira_ts) > AUTH_JANELA_SEGUNDOS:
                tentativas = 1
                primeira_ts = agora
            bloqueado_ate = None
            if tentativas >= AUTH_MAX_TENTATIVAS:
                excesso = tentativas - AUTH_MAX_TENTATIVAS + 1
                bloqueio = min(AUTH_BLOQUEIO_BASE_SEGUNDOS * excesso, AUTH_BLOQUEIO_MAX_SEGUNDOS)
                bloqueado_ate = agora + bloqueio
            conn.execute("""
                UPDATE auth_attempts
                SET tentativas = ?, primeira_ts = ?, ultima_ts = ?, bloqueado_ate = ?
                WHERE escopo = ? AND chave = ?
            """, (tentativas, primeira_ts, agora, bloqueado_ate, escopo, valor))
            conn.commit()
    except Exception:
        return


def limpar_falhas_auth(chave):
    escopo, valor = _separar_escopo_chave(chave)
    with _auth_lock:
        _auth_tentativas.pop(chave, None)
    try:
        with conectar() as conn:
            conn.execute("""
                DELETE FROM auth_attempts
                WHERE escopo = ? AND chave = ?
            """, (escopo, valor))
            conn.commit()
    except Exception:
        return


def limpar_falhas_auth_emails(emails):
    emails_norm = {
        normalizar_email(email)
        for email in (emails or [])
        if normalizar_email(email)
    }
    if not emails_norm:
        return 0

    sufixos = tuple(f":{email}" for email in emails_norm)

    removidos_memoria = 0
    with _auth_lock:
        for chave in list(_auth_tentativas.keys()):
            chave_norm = (chave or "").strip().lower()
            if any(chave_norm.endswith(sufixo) for sufixo in sufixos):
                _auth_tentativas.pop(chave, None)
                removidos_memoria += 1

    removidos_db = 0
    try:
        with conectar() as conn:
            for email in emails_norm:
                cursor = conn.execute("""
                    DELETE FROM auth_attempts
                    WHERE LOWER(chave) LIKE ?
                """, (f"%:{email}",))
                removidos_db += cursor.rowcount or 0
            conn.commit()
    except Exception:
        return removidos_memoria

    return removidos_memoria + removidos_db


def senha_forte(senha):
    if len(senha or "") < 8:
        return False
    tem_letra = any(c.isalpha() for c in senha)
    tem_numero = any(c.isdigit() for c in senha)
    return tem_letra and tem_numero


def gerar_senha_temporaria_suporte():
    while True:
        senha = "".join(secrets.choice(SUPORTE_SENHA_TEMP_ALFABETO) for _ in range(SUPORTE_SENHA_TEMP_TAMANHO))
        if senha_forte(senha):
            return senha


def definir_senha_usuario(conn, usuario_id, senha_hash, temporaria=False):
    conn.execute("""
        UPDATE usuarios
        SET senha = ?,
            senha_temporaria_ativa = ?,
            senha_temporaria_gerada_em = CASE WHEN ? = 1 THEN datetime('now') ELSE NULL END
        WHERE id = ?
    """, (
        senha_hash,
        1 if temporaria else 0,
        1 if temporaria else 0,
        usuario_id,
    ))


def usuario_com_senha_temporaria(row):
    try:
        return int((row["senha_temporaria_ativa"] if row else 0) or 0) == 1
    except Exception:
        return False


def montar_mensagem_reset_senha_suporte(senha_temporaria):
    senha_txt = str(senha_temporaria or "").strip()
    return (
        "Redefinimos o seu acesso por aqui.\n\n"
        f"Sua senha temporaria e: {senha_txt}\n\n"
        "A senha anterior foi invalidada imediatamente. "
        "Ao entrar com essa senha temporaria, o sistema vai pedir que voce crie uma nova senha antes de continuar."
    )


def mesmo_host_requisicao():
    host = request.host or ""
    origem = request.headers.get("Origin")
    referer = request.headers.get("Referer")

    if origem:
        return urlparse(origem).netloc == host
    if referer:
        return urlparse(referer).netloc == host
    return True


def gerar_csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def _deve_validar_csrf():
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return False
    path = request.path or ""
    if any(path.startswith(prefixo) for prefixo in CSRF_EXEMPT_PATH_PREFIXES):
        return False
    return True


def _token_csrf_requisicao():
    token_header = request.headers.get("X-CSRF-Token") or request.headers.get("X-CSRFToken")
    if token_header:
        return token_header
    token_form = request.form.get("_csrf_token") or request.form.get("csrf_token")
    if token_form:
        return token_form
    if request.is_json:
        dados = request.get_json(silent=True) or {}
        return dados.get("_csrf_token") or dados.get("csrf_token")
    return None


def csrf_valido():
    token_sessao = session.get("_csrf_token")
    token_requisicao = _token_csrf_requisicao()
    if not token_sessao or not token_requisicao:
        return False
    return secrets.compare_digest(str(token_sessao), str(token_requisicao))


def _injetar_csrf_html(response):
    if request.method != "GET":
        return response
    content_type = (response.content_type or "").lower()
    if "text/html" not in content_type or response.direct_passthrough:
        return response

    html = response.get_data(as_text=True)
    token = gerar_csrf_token()
    meta_csrf = f'<meta name="csrf-token" content="{token}">'

    if 'name="csrf-token"' not in html:
        if "</head>" in html:
            html = html.replace("</head>", f"  {meta_csrf}\n</head>", 1)
        else:
            html = meta_csrf + html

    padrao_form = re.compile(r"(<form\b[^>]*>)", re.IGNORECASE)
    hidden_csrf = f'<input type="hidden" name="csrf_token" value="{token}">'
    html = padrao_form.sub(rf"\1{hidden_csrf}", html)

    script_fetch_csrf = """
<script nonce="__CSP_NONCE__">
(function () {
  if (window.__csrfFetchPatched) return;
  const meta = document.querySelector('meta[name="csrf-token"]');
  if (!meta) return;
  const token = meta.getAttribute("content");
  if (!token || typeof window.fetch !== "function") return;

  const originalFetch = window.fetch.bind(window);
  window.fetch = function (input, init) {
    init = init || {};
    const method = (init.method || (input && input.method) || "GET").toUpperCase();
    if (!["GET", "HEAD", "OPTIONS", "TRACE"].includes(method)) {
      const headers = new Headers(init.headers || (input && input.headers) || {});
      if (!headers.has("X-CSRF-Token")) {
        headers.set("X-CSRF-Token", token);
      }
      if (!headers.has("X-CSRFToken")) {
        headers.set("X-CSRFToken", token);
      }
      init.headers = headers;
    }
    return originalFetch(input, init);
  };
  window.__csrfFetchPatched = true;
})();
</script>
""".strip().replace("__CSP_NONCE__", obter_csp_nonce())

    if "window.__csrfFetchPatched" not in html:
        if "</body>" in html:
            html = html.replace("</body>", f"{script_fetch_csrf}\n</body>", 1)
        else:
            html = html + script_fetch_csrf

    response.set_data(html)
    return response


def _injetar_nonces_html(response):
    if request.method != "GET":
        return response
    content_type = (response.content_type or "").lower()
    if "text/html" not in content_type or response.direct_passthrough:
        return response

    html = response.get_data(as_text=True)
    nonce = obter_csp_nonce()
    meta_csp_nonce = f'<meta name="csp-nonce" content="{nonce}">'

    if 'name="csp-nonce"' not in html:
        padrao_head_abertura = re.compile(r"(<head\b[^>]*>)", re.IGNORECASE)
        if padrao_head_abertura.search(html):
            html = padrao_head_abertura.sub(rf"\1\n  {meta_csp_nonce}", html, count=1)
        elif "</head>" in html:
            html = html.replace("</head>", f"  {meta_csp_nonce}\n</head>", 1)
        else:
            html = meta_csp_nonce + html

    padrao_script_inline = re.compile(
        r"(<script\b(?![^>]*\bsrc=)(?![^>]*\bnonce=)[^>]*)(>)",
        re.IGNORECASE,
    )
    html = padrao_script_inline.sub(rf'\1 nonce="{nonce}"\2', html)

    padrao_style_inline = re.compile(
        r"(<style\b(?![^>]*\bnonce=)[^>]*)(>)",
        re.IGNORECASE,
    )
    html = padrao_style_inline.sub(rf'\1 nonce="{nonce}"\2', html)

    response.set_data(html)
    return response


def _injetar_suporte_meta_html(response):
    if request.method != "GET":
        return response
    content_type = (response.content_type or "").lower()
    if "text/html" not in content_type or response.direct_passthrough:
        return response

    html = response.get_data(as_text=True)
    wa_num = suporte_whatsapp_numero()
    wa_link = suporte_whatsapp_link()
    email = SUPPORT_EMAIL
    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")

    meta_tags = [
        f'<meta name="support-whatsapp-number" content="{wa_num}">',
        f'<meta name="support-whatsapp-link" content="{wa_link}">',
        f'<meta name="support-email" content="{email}">',
    ]
    if usuario_id and empresa:
        user_key = f"{empresa}:{usuario_id}"
        meta_tags.append(f'<meta name="user-theme-key" content="{user_key}">')

        if 'data-user-theme-key="' not in html:
            padrao_body = re.compile(r"(<body\b[^>]*)(>)", re.IGNORECASE)
            if padrao_body.search(html):
                html = padrao_body.sub(rf'\1 data-user-theme-key="{user_key}"\2', html, count=1)

    for meta in meta_tags:
        if meta.split('"')[1] in html:
            continue
        if "</head>" in html:
            html = html.replace("</head>", f"  {meta}\n</head>", 1)
        else:
            html = meta + html

    response.set_data(html)
    return response


def _injetar_centro_notificacoes_html(response):
    if request.method != "GET":
        return response
    if "usuario_id" not in session:
        return response
    content_type = (response.content_type or "").lower()
    if "text/html" not in content_type or response.direct_passthrough:
        return response

    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")
    comando_compacto = False
    if usuario_id and empresa:
        with conectar() as conn:
            usuario = conn.execute(
                "SELECT nome, email, perfil_acesso FROM usuarios WHERE id = ? AND empresa = ? LIMIT 1",
                (usuario_id, empresa),
            ).fetchone()
        permissoes = obter_permissoes_usuario(usuario_id)
        contexto_central = construir_contexto_central_comando(
            nome_usuario=(usuario["nome"] if usuario else ""),
            perfil_acesso=identificar_perfil_central_comando(
                row=usuario,
                permissoes=permissoes,
                email=(usuario["email"] if usuario else ""),
            ),
            permissoes=permissoes,
        )
        comando_compacto = header_comando_compacto_ativo(
            command_home_enabled=bool(contexto_central),
            endpoint=request.endpoint,
            init_view=request.args.get("view"),
        )
    if comando_compacto:
        return response

    html = response.get_data(as_text=True)
    if 'class="app-header' not in html and "class='app-header" not in html:
        return response
    css_tag = '<link rel="stylesheet" href="/static/css/global_notifications.css?v=20260323-daily-card-5">'
    js_tag = '<script src="/static/js/global_notifications.js?v=20260325-bell-fix-1"></script>'

    if "/static/css/global_notifications.css" not in html:
        if "</head>" in html:
            html = html.replace("</head>", f"  {css_tag}\n</head>", 1)
        else:
            html = css_tag + html

    if "/static/js/global_notifications.js" not in html:
        if "</body>" in html:
            html = html.replace("</body>", f"{js_tag}\n</body>", 1)
        else:
            html = html + js_tag

    response.set_data(html)
    return response


def _injetar_header_app_html(response):
    if request.method != "GET":
        return response
    if "usuario_id" not in session:
        return response
    content_type = (response.content_type or "").lower()
    if "text/html" not in content_type or response.direct_passthrough:
        return response

    html = response.get_data(as_text=True)
    if 'class="app-header' not in html and "class='app-header" not in html:
        return response
    js_tag = '<script src="/static/js/app_header.js?v=20260327-saas-header-2"></script>'

    if "/static/js/app_header.js" not in html:
        if "</body>" in html:
            html = html.replace("</body>", f"{js_tag}\n</body>", 1)
        else:
            html = html + js_tag

    response.set_data(html)
    return response


def _localizar_recursos_externos_html(response):
    if request.method != "GET":
        return response
    content_type = (response.content_type or "").lower()
    if "text/html" not in content_type or response.direct_passthrough:
        return response

    html = response.get_data(as_text=True)

    for origem, local in RECURSOS_EXTERNOS_PARA_LOCAL.items():
        html = html.replace(f'href="{origem}"', f'href="{local}"')
        html = html.replace(f"href='{origem}'", f"href='{local}'")
        html = html.replace(f'src="{origem}"', f'src="{local}"')
        html = html.replace(f"src='{origem}'", f"src='{local}'")

    # Remove fontes remotas do Google para evitar dependencia externa sem SRI.
    html = re.sub(
        r"<link[^>]*href=[\"']https://fonts\.googleapis\.com[^>]*>\s*",
        "",
        html,
        flags=re.IGNORECASE,
    )
    html = re.sub(
        r"<link[^>]*href=[\"']https://fonts\.gstatic\.com[^>]*>\s*",
        "",
        html,
        flags=re.IGNORECASE,
    )

    # Remove folha de estilo do FullCalendar que aponta para arquivo inexistente (404).
    html = re.sub(
        r"<link[^>]*href=[\"']https://cdn\.jsdelivr\.net/npm/fullcalendar@6\.1\.11/index\.global\.min\.css[\"'][^>]*>\s*",
        "",
        html,
        flags=re.IGNORECASE,
    )

    response.set_data(html)
    return response


def _injetar_sri_html(response):
    if request.method != "GET":
        return response
    content_type = (response.content_type or "").lower()
    if "text/html" not in content_type or response.direct_passthrough:
        return response

    html = response.get_data(as_text=True)

    for url, sri in SRI_RECURSOS_EXTERNOS.items():
        padrao_link = re.compile(
            rf"(<link\b[^>]*\bhref=[\"']{re.escape(url)}[\"'])(?![^>]*\bintegrity=)([^>]*>)",
            re.IGNORECASE,
        )
        html = padrao_link.sub(
            rf'\1 integrity="{sri}" crossorigin="anonymous" referrerpolicy="no-referrer"\2',
            html,
        )

        padrao_script = re.compile(
            rf"(<script\b[^>]*\bsrc=[\"']{re.escape(url)}[\"'])(?![^>]*\bintegrity=)([^>]*>)",
            re.IGNORECASE,
        )
        html = padrao_script.sub(
            rf'\1 integrity="{sri}" crossorigin="anonymous" referrerpolicy="no-referrer"\2',
            html,
        )

    response.set_data(html)
    return response


def _calcular_marker_reload_dev():
    # Marker simples para detectar alteracoes relevantes de codigo/estilo/template.
    raiz = os.path.dirname(os.path.abspath(__file__))
    caminhos = [
        os.path.join(raiz, "app.py"),
        os.path.join(raiz, "templates"),
        os.path.join(raiz, "static", "css"),
        os.path.join(raiz, "static", "js"),
    ]
    exts = {".py", ".html", ".css", ".js"}
    maior_mtime = 0

    for caminho in caminhos:
        if os.path.isfile(caminho):
            try:
                maior_mtime = max(maior_mtime, int(os.path.getmtime(caminho) * 1000))
            except Exception:
                pass
            continue
        if not os.path.isdir(caminho):
            continue
        for root, _, files in os.walk(caminho):
            for nome in files:
                ext = os.path.splitext(nome)[1].lower()
                if ext not in exts:
                    continue
                arquivo = os.path.join(root, nome)
                try:
                    maior_mtime = max(maior_mtime, int(os.path.getmtime(arquivo) * 1000))
                except Exception:
                    continue

    return str(maior_mtime)


def _obter_marker_reload_dev():
    agora = time.time()
    with _dev_reload_lock:
        if (agora - _dev_reload_cache["at"]) < 1.0 and _dev_reload_cache["marker"] != "0":
            return _dev_reload_cache["marker"]
        marker = _calcular_marker_reload_dev()
        _dev_reload_cache["at"] = agora
        _dev_reload_cache["marker"] = marker
        return marker


def _injetar_reload_auto_dev_html(response):
    if not DEV_AUTO_BROWSER_RELOAD or IS_PROD:
        return response
    if request.method != "GET":
        return response
    content_type = (response.content_type or "").lower()
    if "text/html" not in content_type or response.direct_passthrough:
        return response

    html = response.get_data(as_text=True)
    if "window.__goagendyAutoReload" in html:
        return response

    script = """
<script nonce="__CSP_NONCE__">
(function () {
  if (window.__goagendyAutoReload) return;
  window.__goagendyAutoReload = true;
  let markerAtual = null;

  async function verificar() {
    try {
      const resp = await fetch("/__dev_reload_marker", {
        cache: "no-store",
        headers: { "X-Requested-With": "dev-autoreload" }
      });
      if (!resp.ok) return;
      const data = await resp.json();
      const markerNovo = String((data && data.marker) || "");
      if (!markerNovo) return;
      if (markerAtual === null) {
        markerAtual = markerNovo;
        return;
      }
      if (markerNovo !== markerAtual) {
        window.location.reload();
      }
    } catch (_) {}
  }

  verificar();
  setInterval(verificar, 1200);
})();
</script>
""".strip().replace("__CSP_NONCE__", obter_csp_nonce())

    if "</body>" in html:
        html = html.replace("</body>", f"{script}\n</body>", 1)
    else:
        html = html + script

    response.set_data(html)
    return response


def montar_csp():
    nonce = obter_csp_nonce()
    diretivas = [
        "default-src 'self'",
        "base-uri 'self'",
        "object-src 'none'",
        "frame-ancestors 'self'",
        "form-action 'self' https://checkout.stripe.com",
        f"script-src 'self' 'nonce-{nonce}'",
        "script-src-attr 'unsafe-inline'",
        f"style-src 'self' 'nonce-{nonce}'",
        "style-src-attr 'unsafe-inline'",
        "font-src 'self' data:",
        "img-src 'self' data: blob:",
        "connect-src 'self' https://viacep.com.br",
        "frame-src 'self' https://www.youtube.com https://youtube.com",
    ]
    # Em dev local (HTTP), essa diretiva faz o navegador forcar HTTPS e quebrar CSS/JS.
    if IS_PROD:
        diretivas.append("upgrade-insecure-requests")
    return "; ".join(diretivas)


def obter_csp_nonce():
    nonce = getattr(g, "csp_nonce", None)
    if not nonce:
        nonce = secrets.token_urlsafe(16)
        g.csp_nonce = nonce
    return nonce


def _host_externo_permitido(destino):
    try:
        parsed = urlparse(destino or "")
        host = (parsed.netloc or "").split(":")[0].lower()
        if parsed.scheme != "https" or not host:
            return False
        return any(host == base or host.endswith(f".{base}") for base in HOSTS_REDIRECIONAMENTO_EXTERNO_PERMITIDOS)
    except Exception:
        return False

UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads", "logos")
PROFISSIONAIS_UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads", "profissionais")
USUARIOS_UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads", "usuarios")
CLIENTES_UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads", "clientes")
SUPORTE_UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads", "support")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(PROFISSIONAIS_UPLOAD_FOLDER, exist_ok=True)
os.makedirs(USUARIOS_UPLOAD_FOLDER, exist_ok=True)
os.makedirs(CLIENTES_UPLOAD_FOLDER, exist_ok=True)
os.makedirs(SUPORTE_UPLOAD_FOLDER, exist_ok=True)


# =========================
# BANCO DE DADOS
# =========================
def conectar():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA encoding = 'UTF-8'")
    return conn




def criar_tabelas():
    conn = conectar()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            numero TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            empresa TEXT,
            senha TEXT NOT NULL,
            foto TEXT,
            pode_servicos INTEGER DEFAULT 0,
            pode_profissionais INTEGER DEFAULT 0,
            pode_comissoes INTEGER DEFAULT 0,
            pode_faturamento INTEGER DEFAULT 0,
            pode_configuracoes INTEGER DEFAULT 0,
            pode_agenda INTEGER DEFAULT 0,
            pode_clientes INTEGER DEFAULT 0,
            pode_servicos_pagina INTEGER DEFAULT 0,
            pode_checkout INTEGER DEFAULT 0,
            pode_crm INTEGER DEFAULT 0,
            pode_relatorios INTEGER DEFAULT 0,
            pode_despesas INTEGER DEFAULT 0,
            pode_dashboard INTEGER DEFAULT 0,
            pode_tutorial INTEGER DEFAULT 0,
            pode_central_notificacoes INTEGER DEFAULT 0,
            pode_configuracoes_pagina INTEGER DEFAULT 0,
            pode_config_profissionais INTEGER DEFAULT 0,
            pode_config_horarios INTEGER DEFAULT 0,
            pode_config_status INTEGER DEFAULT 0,
            pode_config_notificacoes INTEGER DEFAULT 0,
            pode_config_comissoes INTEGER DEFAULT 0,
            pode_config_empresa INTEGER DEFAULT 0,
            pode_admin INTEGER DEFAULT 0,
            pode_controle INTEGER DEFAULT 0,
            pode_modulo_vendas INTEGER DEFAULT 0,
            pode_modulo_marketing INTEGER DEFAULT 0,
            pode_modulo_suporte INTEGER DEFAULT 0,
            pode_modulo_dashboard_executivo INTEGER DEFAULT 0,
            pode_modulo_desenvolvedor INTEGER DEFAULT 0,
            perfil_acesso TEXT,
            cpf TEXT,
            data_nascimento TEXT,
            endereco TEXT,
            numero_endereco TEXT,
            bairro TEXT,
            cidade TEXT,
            estado TEXT,
            cep TEXT,
            plano TEXT,
            status_assinatura TEXT DEFAULT 'ATIVO',
            pago_em TEXT,
            plan_type TEXT DEFAULT 'basic',
            trial_start_date TEXT,
            trial_end_date TEXT,
            subscription_status TEXT DEFAULT 'active',
            is_blocked INTEGER DEFAULT 0,
            senha_temporaria_ativa INTEGER DEFAULT 0,
            senha_temporaria_gerada_em TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa TEXT NOT NULL,
            email TEXT NOT NULL,
            senha TEXT NOT NULL,
            criado_em TEXT DEFAULT (datetime('now')),
            UNIQUE (empresa, email)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS admin_auditoria (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER NOT NULL,
            empresa TEXT NOT NULL,
            acao TEXT NOT NULL,
            alvo_tipo TEXT NOT NULL,
            alvo_id INTEGER,
            detalhes TEXT,
            criado_em TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cadastros_pendentes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            numero TEXT NOT NULL,
            email TEXT NOT NULL,
            empresa TEXT NOT NULL,
            senha_hash TEXT NOT NULL,
            plano TEXT NOT NULL,
            status TEXT DEFAULT 'PENDENTE',
            criado_em TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS trial_empresas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa_normalizada TEXT NOT NULL UNIQUE,
            criado_em TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS clientes_fotos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            arquivo TEXT NOT NULL,
            empresa TEXT NOT NULL,
            criado_em TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pagamentos_assinatura_pendentes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pendente_id INTEGER NOT NULL,
            plano TEXT NOT NULL,
            status TEXT NOT NULL,
            mp_preference_id TEXT,
            mp_payment_id TEXT,
            external_reference TEXT,
            criado_em TEXT DEFAULT (datetime('now')),
            atualizado_em TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS pagamentos_assinatura (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL,
            plano TEXT NOT NULL,
            status TEXT NOT NULL,
            mp_preference_id TEXT,
            mp_payment_id TEXT,
            external_reference TEXT,
            criado_em TEXT DEFAULT (datetime('now')),
            atualizado_em TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS checkout_assinaturas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            email TEXT NOT NULL,
            plano TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDENTE',
            mp_preference_id TEXT,
            mp_payment_id TEXT,
            external_reference TEXT,
            token_cadastro TEXT,
            token_expira_em TEXT,
            criado_em TEXT DEFAULT (datetime('now')),
            atualizado_em TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario_id INTEGER NOT NULL,
            email TEXT NOT NULL,
            token TEXT NOT NULL UNIQUE,
            expira_em TEXT NOT NULL,
            usado_em TEXT,
            criado_em TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS page_views (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sess_id TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            user_email TEXT NOT NULL,
            user_nome TEXT NOT NULL,
            path TEXT NOT NULL,
            method TEXT NOT NULL,
            empresa TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            created_ts INTEGER NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS login_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            user_email TEXT NOT NULL,
            user_nome TEXT NOT NULL,
            empresa TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            created_ts INTEGER NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS error_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa TEXT NOT NULL,
            path TEXT NOT NULL,
            method TEXT NOT NULL,
            status_code INTEGER NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            created_ts INTEGER NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS auth_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            escopo TEXT NOT NULL,
            chave TEXT NOT NULL,
            tentativas INTEGER NOT NULL DEFAULT 0,
            primeira_ts INTEGER NOT NULL,
            ultima_ts INTEGER NOT NULL,
            bloqueado_ate INTEGER,
            UNIQUE(escopo, chave)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS retorno_alertas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            profissional_id INTEGER,
            servico_texto TEXT,
            data_retorno TEXT NOT NULL,
            observacao TEXT,
            status TEXT NOT NULL DEFAULT 'AGUARDANDO',
            enviado_em TEXT,
            empresa TEXT NOT NULL,
            criado_em TEXT DEFAULT (datetime('now')),
            atualizado_em TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.commit()
    conn.close()


def garantir_usuario_dev():
    if not ENABLE_DEV_USER:
        return
    if not senha_forte(DEV_USER_SENHA):
        if IS_PROD:
            raise RuntimeError("DEV_USER_SENHA fraca/invalida em producao.")
        print("AVISO: DEV_USER_SENHA nao definida com seguranca. Usuario DEV nao sera criado.")
        return
    senha_hash = gerar_hash_senha(DEV_USER_SENHA)
    with conectar() as conn:
        usuario = conn.execute("""
            SELECT id, email
            FROM usuarios
            WHERE email = ?
        """, (DEV_USER_EMAIL,)).fetchone()

        if not usuario:
            conn.execute("""
                INSERT INTO usuarios
                (nome, numero, email, empresa, senha, pode_servicos, pode_profissionais, pode_comissoes, pode_faturamento, pode_configuracoes, plano, status_assinatura, pago_em)
                VALUES (?, ?, ?, ?, ?, 1, 1, 1, 1, 1, ?, 'active', datetime('now'))
            """, (
                DEV_USER_NOME,
                DEV_USER_NUMERO,
                DEV_USER_EMAIL,
                DEV_USER_EMPRESA,
                senha_hash,
                DEV_USER_PLANO
            ))
        else:
            conn.execute("""
                UPDATE usuarios
                SET nome = ?,
                    numero = ?,
                    empresa = ?,
                    plano = ?,
                    senha = ?,
                    status_assinatura = 'active',
                    pago_em = datetime('now')
                WHERE email = ?
            """, (
                DEV_USER_NOME,
                DEV_USER_NUMERO,
                DEV_USER_EMPRESA,
                DEV_USER_PLANO,
                senha_hash,
                DEV_USER_EMAIL
            ))

        conn.commit()


def garantir_email_empresa_dev():
    if not ENABLE_DEV_USER:
        return
    # Garante que o email oficial da empresa DEV esteja definido em empresa_dados
    with conectar() as conn:
        row = conn.execute("""
            SELECT 1 FROM empresa_dados WHERE empresa = ?
        """, (DEV_USER_EMPRESA,)).fetchone()
        if row:
            conn.execute("""
                UPDATE empresa_dados
                SET email = ?
                WHERE empresa = ?
            """, (DEV_EMPRESA_EMAIL, DEV_USER_EMPRESA))
        else:
            conn.execute("""
                INSERT INTO empresa_dados (
                    empresa, razao_social, nome_fantasia, cnpj_cpf,
                    telefone, email, endereco, numero, bairro,
                    cidade, estado, cep, logo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                DEV_USER_EMPRESA,
                DEV_USER_NOME,
                DEV_USER_EMPRESA,
                "",
                DEV_USER_NUMERO,
                DEV_EMPRESA_EMAIL,
                "Endereco nao informado",
                "0",
                "Bairro nao informado",
                "Cidade nao informada",
                "UF",
                "00000000",
                None
            ))
        conn.commit()


def garantir_acesso_total_usuario_proprietario():
    emails_proprietario = {
        normalizar_email(DEV_USER_EMAIL),
        normalizar_email(OWNER_LOGIN_EMAIL) if OWNER_LOGIN_ENABLED else "",
    }
    emails_proprietario = {email for email in emails_proprietario if email}
    if not emails_proprietario:
        return

    set_permissoes = ",\n                ".join(
        f"{coluna} = 1" for coluna in PERMISSOES_PAGINA_COLUNAS
    )
    placeholders = ", ".join("?" for _ in emails_proprietario)

    with conectar() as conn:
        conn.execute("""
            UPDATE usuarios
            SET
                pode_servicos = 1,
                pode_profissionais = 1,
                pode_comissoes = 1,
                pode_faturamento = 1,
                pode_configuracoes = 1,
                {set_permissoes},
                plano = 'premium',
                plan_type = 'premium',
                status_assinatura = 'active',
                subscription_status = 'active',
                is_blocked = 0,
                pago_em = datetime('now')
            WHERE lower(email) IN ({placeholders})
        """.format(set_permissoes=set_permissoes, placeholders=placeholders), tuple(emails_proprietario))
        conn.commit()


def obter_horarios_empresa(empresa):
    with conectar() as conn:
        horarios = conn.execute("""
            SELECT dia_semana, hora_inicio, hora_fim, fechado
            FROM horarios_funcionamento
            WHERE empresa = ?
        """, (empresa,)).fetchall()

        intervalos = conn.execute("""
            SELECT dia_semana, inicio, fim
            FROM horarios_intervalos
            WHERE empresa = ?
        """, (empresa,)).fetchall()

    return horarios, intervalos


INTERVALOS_AGENDA_PERMITIDOS = {5, 10, 15, 20, 30}
INTERVALO_AGENDA_PADRAO = 15


def normalizar_intervalo_agenda(valor, padrao=INTERVALO_AGENDA_PADRAO):
    try:
        intervalo = int(valor)
    except Exception:
        return padrao
    if intervalo not in INTERVALOS_AGENDA_PERMITIDOS:
        return padrao
    return intervalo


def obter_intervalo_agenda_empresa(empresa):
    with conectar() as conn:
        row = conn.execute("""
            SELECT intervalo_minutos
            FROM agenda_configuracoes
            WHERE empresa = ?
            LIMIT 1
        """, (empresa,)).fetchone()
    if not row:
        return INTERVALO_AGENDA_PADRAO
    return normalizar_intervalo_agenda(row["intervalo_minutos"])


def atualizar_checkins_expirados(conn, empresa):
    if not empresa:
        return
    conn.execute("""
        UPDATE agendamentos
        SET checkin_status = ?, status = ?
        WHERE empresa = ?
          AND checkin_expira_em IS NOT NULL
          AND datetime(checkin_expira_em) <= datetime('now', 'localtime')
          AND (checkin_status IS NULL OR checkin_status != ?)
    """, (CHECKIN_STATUS_EXPIRADO, CHECKIN_STATUS_EXPIRADO, empresa, CHECKIN_STATUS_EXPIRADO))
    conn.commit()


def ajustar_hora_inicio_para_intervalo(hora_inicio, intervalo_minutos):
    minutos = _hora_para_minutos(hora_inicio)
    if minutos < 0:
        minutos = 0
    intervalo = normalizar_intervalo_agenda(intervalo_minutos)
    ajustado = (minutos // intervalo) * intervalo
    return _minutos_para_hora(ajustado)





def criar_horarios_padrao(empresa):
    with conectar() as conn:
        for dia in range(0, 7):  # 0=Domingo ... 6=Sábado
            existe = conn.execute("""
                SELECT 1 FROM horarios_funcionamento
                WHERE empresa = ? AND dia_semana = ?
            """, (empresa, dia)).fetchone()

            if not existe:
                conn.execute("""
                    INSERT INTO horarios_funcionamento
                    (empresa, dia_semana, hora_inicio, hora_fim, fechado)
                    VALUES (?, ?, '08:00', '18:00', 0)
                """, (empresa, dia))

        conn.commit()


def criar_status_padrao(empresa):
    if not empresa:
        return
    status = [
        ("AGENDADO", "#90a4ae"),
        ("CONFIRMADO", "#1e88e5"),
        ("EM ESPERA", "#fbc02d"),
        (CHECKIN_STATUS, "#0ea5e9"),
        (CHECKIN_STATUS_EXPIRADO, "#ef4444"),
        ("ATENDIDO", "#2e7d32"),
        ("FALTOU", "#c62828")
    ]

    with conectar() as conn:
        existentes = {
            ((row["nome"] or "").strip().upper()): row["id"]
            for row in conn.execute("""
                SELECT id, nome
                FROM status_agendamento
                WHERE empresa = ?
        """, (empresa,)).fetchall()
        }

        alterou = False
        for nome, cor in status:
            if nome.strip().upper() in existentes:
                continue
            conn.execute("""
                INSERT INTO status_agendamento (nome, cor, empresa)
                VALUES (?, ?, ?)
            """, (nome, cor, empresa))
            alterou = True

        if alterou:
            conn.commit()


def garantir_status_checkin():
    with conectar() as conn:
        empresas = conn.execute("""
            SELECT DISTINCT empresa
            FROM usuarios
            WHERE empresa IS NOT NULL AND empresa != ''
        """).fetchall()

        if not empresas:
            return

        status_checkin = [
            (CHECKIN_STATUS, "#0ea5e9"),
            (CHECKIN_STATUS_EXPIRADO, "#ef4444")
        ]

        for row in empresas:
            empresa = row["empresa"]
            for nome, cor in status_checkin:
                existe = conn.execute("""
                    SELECT 1 FROM status_agendamento
                    WHERE empresa = ? AND nome = ?
                    LIMIT 1
                """, (empresa, nome)).fetchone()
                if not existe:
                    conn.execute("""
                        INSERT INTO status_agendamento (nome, cor, empresa)
                        VALUES (?, ?, ?)
                    """, (nome, cor, empresa))
                else:
                    conn.execute("""
                        UPDATE status_agendamento
                        SET cor = ?
                        WHERE empresa = ? AND nome = ?
                    """, (cor, empresa, nome))


def normalizar_checkins_realizados():
    with conectar() as conn:
        conn.execute("""
            UPDATE agendamentos
            SET checkin_status = ?, status = ?
            WHERE checkin_status IN (?, ?)
        """, (
            CHECKIN_STATUS,
            CHECKIN_STATUS,
            "CHECKIN EM ESPERA",
            "CHECKIN REALIZADO"
        ))
        conn.commit()


def limpar_status_checkin_antigos():
    with conectar() as conn:
        conn.execute("""
            DELETE FROM status_agendamento
            WHERE UPPER(nome) IN ('CHECKIN EM ESPERA', 'CHECKIN REALIZADO')
        """)
        conn.commit()

        conn.commit()


def criar_notificacoes_padrao(empresa):
    def _texto_com_mojibake(texto):
        txt = str(texto or "")
        return any(marca in txt for marca in ("�", "�", "�", "�", "•"))

    with conectar() as conn:
        msg_confirmacao_online_padrao = (
            "Olá, {cliente}! Tudo bem? 😊✨\n\n"
            "Recebemos sua solicitação de agendamento online e já confirmamos para você. ✅\n\n"
            "📌 Serviço: {servico}\n"
            "👩‍💼 Profissional: {profissional}\n"
            "📅 Data: {data}\n"
            "⏰ Horário: {hora}\n\n"
            "Seu horário está garantido! 🎉\n\n"
            "Um dia antes do atendimento, enviaremos uma mensagem para confirmar sua presença. 💬\n\n"
            "Se precisar ajustar qualquer informação, é só nos avisar. Estamos à disposição! 🤝"
        )

        tipos = [
            (
                "CONFIRMACAO",
                "Olá, {cliente}! Tudo bem? 😊✨\n\n"
                "Confirmamos seu agendamento:\n\n"
                "📌 Serviço: {servico}\n"
                "👩‍💼 Profissional: {profissional}\n"
                "📅 Data: {data}\n"
                "⏰ Horário: {hora}\n\n"
                "Está tudo certo para manter esse horário? ✅ "
                "Responda com *SIM* para confirmar ou nos avise caso precise ajustar. 💬"
            ),
            (
                "LEMBRETE",
                "Olá, {cliente}! 😊\n\n"
                "Lembrete do seu horário hoje:\n\n"
                "📌 Serviço: {servico}\n"
                "👩‍💼 Profissional: {profissional}\n"
                "⏰ Horário: {hora}\n\n"
                "💡 Dica: chegue com 5 minutinhos de antecedência. Te esperamos! 🤝"
            ),
            (
                "RETORNO",
                "Olá, {cliente}! Tudo bem? 😊\n\n"
                "Passando para lembrar que já está no período ideal para um novo atendimento com a gente.\n\n"
                "Temos algumas vagas disponíveis na agenda nos próximos dias e gostaríamos de saber:\n"
                "📌 Qual dia fica melhor para você?\n\n"
                "Último atendimento realizado:\n"
                "Serviço: {servico}\n"
                "Profissional: {profissional}\n\n"
                "Ficamos no aguardo para agendar seu próximo horário! 💬"
            ),
            (
                "ANIVERSARIO",
                "Olá, {cliente}! 🎉\n\n"
                "Hoje é um dia especial e queremos desejar um feliz aniversário! Que seu dia seja incrível.\n\n"
                "Estamos à disposição para cuidar de você quando quiser.\n\n"
                "Parabéns! 🎂"
            ),
            (
                "FALTANTES",
                "Olá, {cliente}! Tudo bem? 😊\n\n"
                "Percebemos que você não conseguiu comparecer ao atendimento agendado para o dia {data} às {hora}. 😔\n\n"
                "Sabemos que imprevistos acontecem, então fique tranquilo(a)! 💙\n\n"
                "Se desejar, podemos remarcar seu atendimento com {profissional} para um novo dia e horário que seja melhor para você. 📅\n\n"
                "Qual seria a melhor data para reagendarmos? Estou aqui para te ajudar! 💬"
            ),
            (
                "CONFIRMACAO_ONLINE",
                msg_confirmacao_online_padrao
            )
        ]

        for tipo, mensagem in tipos:
            existe = conn.execute("""
                SELECT mensagem FROM notificacoes
                WHERE tipo = ? AND empresa = ?
            """, (tipo, empresa)).fetchone()

            if not existe:
                conn.execute("""
                    INSERT INTO notificacoes (tipo, mensagem, ativa, empresa)
                    VALUES (?, ?, 1, ?)
                """, (tipo, mensagem, empresa))
            elif _texto_com_mojibake(existe["mensagem"]):
                conn.execute("""
                    UPDATE notificacoes
                    SET mensagem = ?
                    WHERE tipo = ? AND empresa = ?
                """, (mensagem, tipo, empresa))

        # Mantem a mensagem de confirmacao online exatamente no padrao solicitado.
        conn.execute("""
            INSERT INTO notificacoes (tipo, mensagem, ativa, empresa)
            VALUES ('CONFIRMACAO_ONLINE', ?, 1, ?)
            ON CONFLICT(tipo, empresa)
            DO UPDATE SET
                mensagem = excluded.mensagem
        """, (msg_confirmacao_online_padrao, empresa))

        conn.commit()


def garantir_coluna_foto_profissional():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(profissionais)").fetchall()
        nomes = {c[1] for c in cols}
        if "foto" not in nomes:
            conn.execute("ALTER TABLE profissionais ADD COLUMN foto TEXT")
            conn.commit()


def garantir_coluna_foto_usuario():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(usuarios)").fetchall()
        nomes = {c[1] for c in cols}
        if "foto" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN foto TEXT")
            conn.commit()


PERMISSOES_COLUNAS_LEGADAS = {
    "servicos": "pode_servicos",
    "profissionais": "pode_profissionais",
    "comissoes": "pode_comissoes",
    "faturamento": "pode_faturamento",
    "configuracoes": "pode_configuracoes",
}

PERMISSOES_PAGINA_DEFS = [
    {"key": "agenda", "column": "pode_agenda"},
    {"key": "clientes", "column": "pode_clientes"},
    {"key": "servicos", "column": "pode_servicos_pagina"},
    {"key": "checkout", "column": "pode_checkout"},
    {"key": "crm", "column": "pode_crm"},
    {"key": "relatorios", "column": "pode_relatorios"},
    {"key": "despesas", "column": "pode_despesas"},
    {"key": "dashboard", "column": "pode_dashboard"},
    {"key": "tutorial", "column": "pode_tutorial"},
    {"key": "central_notificacoes", "column": "pode_central_notificacoes"},
    {"key": "configuracoes", "column": "pode_configuracoes_pagina"},
    {"key": "config_profissionais", "column": "pode_config_profissionais"},
    {"key": "config_horarios", "column": "pode_config_horarios"},
    {"key": "config_status", "column": "pode_config_status"},
    {"key": "config_notificacoes", "column": "pode_config_notificacoes"},
    {"key": "config_comissoes", "column": "pode_config_comissoes"},
    {"key": "config_empresa", "column": "pode_config_empresa"},
    {"key": "admin", "column": "pode_admin"},
    {"key": "controle", "column": "pode_controle"},
    {"key": "modulo_vendas", "column": "pode_modulo_vendas"},
    {"key": "modulo_marketing", "column": "pode_modulo_marketing"},
    {"key": "modulo_suporte", "column": "pode_modulo_suporte"},
    {"key": "modulo_dashboard_executivo", "column": "pode_modulo_dashboard_executivo"},
    {"key": "modulo_desenvolvedor", "column": "pode_modulo_desenvolvedor"},
]

PERMISSOES_PAGINA_COLUNAS = tuple(item["column"] for item in PERMISSOES_PAGINA_DEFS)
PERMISSOES_PAGINA_POR_CHAVE = {item["key"]: item["column"] for item in PERMISSOES_PAGINA_DEFS}
PERMISSOES_FINANCEIRO_CHAVES = ("checkout", "relatorios", "despesas", "dashboard")
PERMISSOES_CONFIG_EXPANSAO_CHAVES = (
    "configuracoes",
    "config_profissionais",
    "config_horarios",
    "config_status",
    "config_notificacoes",
    "config_comissoes",
    "config_empresa",
    "admin",
    "controle",
)
PERMISSOES_TRIAL_CHAVES = (
    "agenda",
    "clientes",
    "servicos",
    "checkout",
    "crm",
    "relatorios",
    "despesas",
    "dashboard",
    "tutorial",
    "central_notificacoes",
    "configuracoes",
    "config_profissionais",
    "config_horarios",
    "config_status",
    "config_notificacoes",
    "config_comissoes",
    "config_empresa",
)
PERMISSOES_TODAS_CHAVES = tuple(PERMISSOES_COLUNAS_LEGADAS.keys()) + tuple(PERMISSOES_PAGINA_POR_CHAVE.keys())
COLUNAS_PERMISSAO_SQL = ", ".join(
    ["email", "plan_type", "plano"]
    + list(PERMISSOES_COLUNAS_LEGADAS.values())
    + list(PERMISSOES_PAGINA_COLUNAS)
)

PERFIS_ACESSO_OPCOES = [
    {
        "key": "vendedor",
        "label": "Vendedor",
        "summary": "Sistema e Vendas",
        "description": "Acesso ao sistema operacional e ao módulo de vendas.",
    },
    {
        "key": "suporte",
        "label": "Suporte",
        "summary": "Sistema e Suporte Operacional",
        "description": "Acesso ao sistema operacional e à central de suporte operacional.",
    },
    {
        "key": "marketing",
        "label": "Marketing",
        "summary": "Sistema e Marketing",
        "description": "Acesso ao sistema operacional e ao módulo de marketing.",
    },
    {
        "key": "desenvolvedor",
        "label": "Desenvolvedor",
        "summary": "Sistema e Desenvolvedor",
        "description": "Acesso ao sistema operacional e \u00e0 p\u00e1gina t\u00e9cnica do desenvolvedor.",
    },
    {
        "key": "gestor",
        "label": "Gestor",
        "summary": "Tudo liberado",
        "description": "Acesso completo a sistema, vendas, marketing, suporte operacional, dashboard executivo e admin.",
    },
]
PERFIS_ACESSO_LABELS = {item["key"]: item["label"] for item in PERFIS_ACESSO_OPCOES}
PERFIS_ACESSO_CHAVES = tuple(item["key"] for item in PERFIS_ACESSO_OPCOES)
PERMISSOES_SISTEMA_BASE_CHAVES = (
    "agenda",
    "clientes",
    "servicos",
    "checkout",
    "crm",
    "relatorios",
    "despesas",
    "dashboard",
    "tutorial",
    "central_notificacoes",
)
PERFIS_ACESSO_MODULOS = {
    "vendedor": ("modulo_vendas",),
    "suporte": ("modulo_suporte",),
    "marketing": ("modulo_marketing",),
    "desenvolvedor": ("modulo_desenvolvedor",),
    "gestor": (
        "modulo_vendas",
        "modulo_marketing",
        "modulo_suporte",
        "modulo_dashboard_executivo",
        "modulo_desenvolvedor",
    ),
}
CENTRAL_COMANDO_ORDEM = (
    "sistema",
    "vendas",
    "marketing",
    "suporte",
    "dashboard",
    "admin",
    "desenvolvimento",
)
CENTRAL_COMANDO_PERFIS = {
    "proprietario": ("sistema", "vendas", "marketing", "suporte", "dashboard", "admin", "desenvolvimento"),
    "gestor": ("sistema", "vendas", "marketing", "suporte", "dashboard", "admin"),
    "vendedor": ("sistema", "vendas"),
    "suporte": ("sistema", "suporte"),
    "marketing": ("sistema", "marketing"),
    "desenvolvedor": ("sistema", "desenvolvimento"),
}
CENTRAL_COMANDO_COPY = {
    "proprietario": {
        "mode_label": "Modo proprietário",
        "description": "Escolha a área do negócio em que você quer entrar agora. Esta tela funciona como uma central de decisão, com acesso estratégico aos módulos que importam para comandar a empresa.",
        "note": "Você está vendo a central completa do negócio no modo proprietário.",
    },
    "gestor": {
        "mode_label": "Modo gestor",
        "description": "Entre nas frentes do negócio com visão ampliada para acompanhar sistema, receita, aquisição, suporte, dashboard executivo e administração.",
        "note": "Você está vendo todos os módulos liberados para a gestão do negócio.",
    },
    "vendedor": {
        "mode_label": "Modo vendedor",
        "description": "Comece pela base do sistema ou vá direto para vendas para registrar, acompanhar e avançar negociações com foco em receita.",
        "note": "Você está vendo apenas os módulos liberados para o perfil vendedor.",
    },
    "suporte": {
        "mode_label": "Modo suporte",
        "description": "Acesse a base do sistema ou entre na central de suporte operacional para cuidar da fila, do atendimento e da operação do dia a dia.",
        "note": "Você está vendo apenas os módulos liberados para o perfil suporte.",
    },
    "marketing": {
        "mode_label": "Modo marketing",
        "description": "Acesse a base do sistema ou entre no módulo de marketing para acompanhar campanhas, leads e estratégias de aquisição.",
        "note": "Você está vendo apenas os módulos liberados para o perfil marketing.",
    },
    "desenvolvedor": {
        "mode_label": "Modo desenvolvedor",
        "description": "Acesse a base do sistema e a frente t\u00e9cnica para acompanhar backlog, integra\u00e7\u00f5es e pr\u00f3ximas entregas do produto.",
        "note": "Voc\u00ea est\u00e1 vendo os acessos liberados para o perfil desenvolvedor.",
    },
    "comando": {
        "mode_label": "Central de comando",
        "description": "Escolha a área liberada para o seu acesso e siga para a frente certa do sistema sem misturar execução com navegação.",
        "note": "Esta central mostra apenas os módulos disponíveis para o seu acesso atual.",
    },
}
COMMAND_HEADER_COMPACT_ENDPOINTS = {
    "admin_controle_vendas",
    "admin_controle_marketing",
    "admin_controle_suporte",
    "admin_controle_dashboard",
    "admin_controle_desenvolvedor",
}


def primeiro_nome_usuario(nome):
    primeiro_nome = str(nome or "").strip().split()
    return primeiro_nome[0] if primeiro_nome else "Usuário"


def identificar_perfil_central_comando(row=None, permissoes=None, email=""):
    email_norm = normalizar_email(email or (row["email"] if row and "email" in row.keys() else ""))
    if email_norm and eh_usuario_proprietario(email_norm):
        return "proprietario"

    perfil_row = ""
    if row and "perfil_acesso" in row.keys():
        perfil_row = normalizar_perfil_acesso_usuario(row["perfil_acesso"])
    return perfil_row or ""


def montar_modulo_central_comando(chave):
    if chave == "sistema":
        return {
            "slug": "sistema",
            "tone": "system",
            "icon": "fa-sliders",
            "eyebrow": "Base do sistema",
            "title": "Sistema",
            "description": "Abra o init principal e operacional, com agenda, serviços, check-out, relatórios, despesas, dashboard, configurações e CRM.",
            "caption": "Init principal da operação",
            "cta": "Abrir init principal",
            "url": url_for("init", view="principal"),
            "featured": False,
            "available": True,
        }
    if chave == "vendas":
        return {
            "slug": "vendas",
            "tone": "sales",
            "icon": "fa-chart-column",
            "eyebrow": "Receita",
            "title": "Vendas",
            "description": "Acompanhe vendedores, conversão do funil, gargalos comerciais e avanços reais da operação de vendas.",
            "caption": "Time comercial, funil e conversão",
            "cta": "Entrar em vendas",
            "url": url_for("admin_controle_vendas"),
            "featured": False,
            "available": True,
        }
    if chave == "marketing":
        return {
            "slug": "marketing",
            "tone": "marketing",
            "icon": "fa-bullhorn",
            "eyebrow": "Aquisição",
            "title": "Marketing",
            "description": "Entre na frente de aquisição para acompanhar campanhas, leads, estratégias e origem dos novos clientes.",
            "caption": "Campanhas, leads e estratégia",
            "cta": "Entrar em marketing",
            "url": url_for("admin_controle_marketing"),
            "featured": False,
            "available": True,
        }
    if chave == "suporte":
        return {
            "slug": "suporte-operacional",
            "tone": "operations",
            "icon": "fa-screwdriver-wrench",
            "eyebrow": "Operação",
            "title": "Suporte Operacional",
            "description": "Abra a central dedicada de suporte operacional para acompanhar fila, atendimento e contexto completo das contas.",
            "caption": "Fila, atendimento e operação",
            "cta": "Abrir suporte",
            "url": url_for("admin_controle_suporte"),
            "featured": False,
            "available": True,
        }
    if chave == "dashboard":
        return {
            "slug": "dashboard-executivo",
            "tone": "executive",
            "icon": "fa-chart-line",
            "eyebrow": "Direção",
            "title": "Dashboard Executivo",
            "description": "Indicadores consolidados para leitura rápida da saúde da empresa, crescimento e desempenho geral.",
            "caption": "Visão consolidada do negócio",
            "cta": "Ver dashboard",
            "url": url_for("admin_controle_dashboard"),
            "featured": True,
            "available": True,
        }
    if chave == "admin":
        return {
            "slug": "admin",
            "tone": "admin",
            "icon": "fa-user-shield",
            "eyebrow": "Controle",
            "title": "Admin",
            "description": "Usuários, acessos e permissões para definir com clareza quem pode fazer o que no sistema.",
            "caption": "Usuários, acessos e segurança",
            "cta": "Abrir admin",
            "url": url_for("config_usuarios"),
            "featured": False,
            "available": True,
        }
    if chave == "desenvolvimento":
        return {
            "slug": "desenvolvimento",
            "tone": "development",
            "icon": "fa-code",
            "eyebrow": "Tecnologia",
            "title": "Desenvolvedor",
            "description": "\u00c1rea t\u00e9cnica para backlog, integra\u00e7\u00f5es, estabilidade e pr\u00f3ximas entregas do produto.",
            "caption": "Backlog, c\u00f3digo e opera\u00e7\u00e3o t\u00e9cnica",
            "cta": "Abrir p\u00e1gina do programador",
            "url": url_for("admin_controle_desenvolvedor"),
            "featured": False,
            "available": True,
        }
    return None


def construir_contexto_central_comando(nome_usuario="", perfil_acesso="", permissoes=None):
    permissoes_usuario = permissoes or _base_permissoes_usuario(False)
    perfil = "proprietario" if usuario_sessao_eh_proprietario() else normalizar_perfil_acesso_usuario(perfil_acesso)

    chaves_modulos = list(CENTRAL_COMANDO_PERFIS.get(perfil, ()))
    if not chaves_modulos:
        return None

    ordem = {chave: indice for indice, chave in enumerate(CENTRAL_COMANDO_ORDEM)}
    chaves_modulos = sorted(dict.fromkeys(chaves_modulos), key=lambda chave: ordem.get(chave, 999))
    modulos = [montar_modulo_central_comando(chave) for chave in chaves_modulos]
    modulos = [modulo for modulo in modulos if modulo]
    if not modulos:
        return None

    copy = CENTRAL_COMANDO_COPY.get(perfil, CENTRAL_COMANDO_COPY["comando"])
    return {
        "command_mode_label": copy["mode_label"],
        "command_heading": f"Bem-vindo, {primeiro_nome_usuario(nome_usuario)}. Central de comando.",
        "command_description": copy["description"],
        "command_note": copy["note"],
        "command_modules": modulos,
        "command_module_count": len(modulos),
        "command_profile_key": perfil,
    }


def header_comando_compacto_ativo(command_home_enabled=False, endpoint="", init_view=""):
    endpoint_normalizado = str(endpoint or "").strip()
    init_view_normalizada = str(init_view or "").strip().lower()
    return bool(
        command_home_enabled and (
            (endpoint_normalizado == "init" and init_view_normalizada != "principal")
            or endpoint_normalizado in COMMAND_HEADER_COMPACT_ENDPOINTS
        )
    )


def _coagir_bool_permissao(valor):
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, (int, float)):
        return valor != 0
    return str(valor or "").strip().lower() in {"1", "true", "sim", "yes", "on"}


def normalizar_perfil_acesso_usuario(valor):
    perfil = remover_acentos(str(valor or "").strip().lower())
    perfil = re.sub(r"[^a-z0-9]+", "_", perfil).strip("_")
    mapa = {
        "vendas": "vendedor",
        "vendedor": "vendedor",
        "suporte": "suporte",
        "marketing": "marketing",
        "desenvolvedor": "desenvolvedor",
        "developer": "desenvolvedor",
        "gestor": "gestor",
        "gerente": "gestor",
    }
    perfil = mapa.get(perfil, perfil)
    return perfil if perfil in PERFIS_ACESSO_CHAVES else ""


def permissoes_por_perfil_acesso(perfil_acesso):
    perfil = normalizar_perfil_acesso_usuario(perfil_acesso)
    if not perfil:
        return _base_permissoes_usuario(False)
    if perfil == "gestor":
        return todas_permissoes_usuario(True)

    permissoes = _base_permissoes_usuario(False)
    for chave in PERMISSOES_SISTEMA_BASE_CHAVES:
        permissoes[chave] = True
    for chave in PERFIS_ACESSO_MODULOS.get(perfil, ()):
        permissoes[chave] = True
    return normalizar_payload_permissoes_usuario(permissoes)


def inferir_perfil_acesso_usuario(row=None, permissoes=None, email=""):
    email_norm = normalizar_email(email or (row["email"] if row and "email" in row.keys() else ""))
    if email_norm and eh_usuario_proprietario(email_norm):
        return "proprietario"

    perfil_row = ""
    if row and "perfil_acesso" in row.keys():
        perfil_row = normalizar_perfil_acesso_usuario(row["perfil_acesso"])
    return perfil_row or ""


def rotulo_perfil_acesso_usuario(perfil_acesso, email=""):
    email_norm = normalizar_email(email)
    if email_norm and eh_usuario_proprietario(email_norm):
        return "Proprietário"
    perfil = normalizar_perfil_acesso_usuario(perfil_acesso)
    return PERFIS_ACESSO_LABELS.get(perfil, "Não definido")


def preparar_acesso_usuario_por_payload(data=None, owner_mode=False):
    payload = data or {}
    perfil_acesso = normalizar_perfil_acesso_usuario(payload.get("perfil_acesso"))

    if owner_mode:
        if not perfil_acesso:
            return "", _base_permissoes_usuario(False), {}, "Selecione um perfil para o usuario."
        permissoes_fonte = permissoes_por_perfil_acesso(perfil_acesso)
    elif perfil_acesso:
        permissoes_fonte = permissoes_por_perfil_acesso(perfil_acesso)
    else:
        permissoes_fonte = payload.get("permissoes") or {}

    permissoes, valores = preparar_valores_permissoes_usuario(permissoes_fonte)
    return perfil_acesso, permissoes, valores, ""


def _base_permissoes_usuario(valor=False):
    return {chave: bool(valor) for chave in PERMISSOES_TODAS_CHAVES}


def permissoes_trial_operacional():
    permissoes = _base_permissoes_usuario(False)
    for chave in PERMISSOES_TRIAL_CHAVES:
        permissoes[chave] = True
    return normalizar_payload_permissoes_usuario(permissoes)


def normalizar_payload_permissoes_usuario(payload=None):
    permissoes = _base_permissoes_usuario(False)
    if isinstance(payload, dict):
        for chave in permissoes:
            if chave in payload:
                permissoes[chave] = _coagir_bool_permissao(payload.get(chave))

    if permissoes["profissionais"]:
        permissoes["config_profissionais"] = True
    if permissoes["comissoes"]:
        permissoes["config_comissoes"] = True
    if permissoes["faturamento"]:
        for chave in PERMISSOES_FINANCEIRO_CHAVES:
            permissoes[chave] = True
    if permissoes["configuracoes"]:
        for chave in PERMISSOES_CONFIG_EXPANSAO_CHAVES:
            permissoes[chave] = True

    permissoes["profissionais"] = permissoes["config_profissionais"]
    permissoes["comissoes"] = permissoes["config_comissoes"]
    permissoes["faturamento"] = any(permissoes[chave] for chave in PERMISSOES_FINANCEIRO_CHAVES)
    permissoes["configuracoes"] = any(permissoes[chave] for chave in PERMISSOES_CONFIG_EXPANSAO_CHAVES)

    return permissoes


def todas_permissoes_usuario(valor=True):
    return normalizar_payload_permissoes_usuario(_base_permissoes_usuario(valor))


def preparar_valores_permissoes_usuario(payload=None):
    permissoes = normalizar_payload_permissoes_usuario(payload or {})
    valores = {
        coluna: (1 if permissoes[chave] else 0)
        for chave, coluna in PERMISSOES_PAGINA_POR_CHAVE.items()
    }
    valores.update({
        "pode_servicos": 1 if permissoes["servicos"] else 0,
        "pode_profissionais": 1 if permissoes["profissionais"] else 0,
        "pode_comissoes": 1 if permissoes["comissoes"] else 0,
        "pode_faturamento": 1 if permissoes["faturamento"] else 0,
        "pode_configuracoes": 1 if permissoes["configuracoes"] else 0,
    })
    return permissoes, valores


def serializar_permissoes_usuario_row(row):
    if not row:
        return _base_permissoes_usuario(False)
    payload = {
        chave: bool(row[coluna]) for chave, coluna in PERMISSOES_PAGINA_POR_CHAVE.items()
        if coluna in row.keys()
    }
    payload.update({
        chave: bool(row[coluna]) for chave, coluna in PERMISSOES_COLUNAS_LEGADAS.items()
        if coluna in row.keys()
    })
    return normalizar_payload_permissoes_usuario(payload)


def garantir_colunas_permissoes_usuario():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(usuarios)").fetchall()
        nomes = {c[1] for c in cols}
        if "pode_servicos" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN pode_servicos INTEGER DEFAULT 0")
        if "pode_profissionais" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN pode_profissionais INTEGER DEFAULT 0")
        if "pode_comissoes" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN pode_comissoes INTEGER DEFAULT 0")
        if "pode_faturamento" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN pode_faturamento INTEGER DEFAULT 0")
        if "pode_configuracoes" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN pode_configuracoes INTEGER DEFAULT 0")
        for coluna in PERMISSOES_PAGINA_COLUNAS:
            if coluna not in nomes:
                conn.execute(f"ALTER TABLE usuarios ADD COLUMN {coluna} INTEGER DEFAULT 0")
        if "perfil_acesso" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN perfil_acesso TEXT")
        conn.commit()


def garantir_colunas_usuario_extra():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(usuarios)").fetchall()
        nomes = {c[1] for c in cols}
        if "cpf" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN cpf TEXT")
        if "data_nascimento" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN data_nascimento TEXT")
        if "endereco" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN endereco TEXT")
        if "numero_endereco" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN numero_endereco TEXT")
        if "bairro" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN bairro TEXT")
        if "cidade" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN cidade TEXT")
        if "estado" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN estado TEXT")
        if "cep" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN cep TEXT")
        conn.commit()


def garantir_coluna_forma_pagamento_despesas():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(despesas)").fetchall()
        nomes = {c[1] for c in cols}
        if "forma_pagamento" not in nomes:
            conn.execute("ALTER TABLE despesas ADD COLUMN forma_pagamento TEXT")
            conn.commit()


def garantir_tabela_vendas_pipeline():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vendas_pipeline (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa TEXT NOT NULL,
                cliente_nome TEXT NOT NULL,
                servico_nome TEXT NOT NULL,
                valor REAL NOT NULL DEFAULT 0,
                vendedor_id INTEGER NOT NULL,
                vendedor_nome TEXT NOT NULL,
                etapa TEXT NOT NULL DEFAULT 'entrada_leads',
                status TEXT NOT NULL DEFAULT 'lead',
                origem TEXT DEFAULT 'outro',
                observacoes TEXT,
                data_venda TEXT NOT NULL,
                criado_por_usuario_id INTEGER,
                atualizado_por_usuario_id INTEGER,
                criado_em TEXT DEFAULT (datetime('now')),
                atualizado_em TEXT DEFAULT (datetime('now'))
            )
        """)
        cols = conn.execute("PRAGMA table_info(vendas_pipeline)").fetchall()
        nomes = {c[1] for c in cols}
        if "origem" not in nomes:
            conn.execute("ALTER TABLE vendas_pipeline ADD COLUMN origem TEXT DEFAULT 'outro'")
        if "observacoes" not in nomes:
            conn.execute("ALTER TABLE vendas_pipeline ADD COLUMN observacoes TEXT")
        if "data_venda" not in nomes:
            conn.execute("ALTER TABLE vendas_pipeline ADD COLUMN data_venda TEXT DEFAULT (date('now'))")
        if "criado_por_usuario_id" not in nomes:
            conn.execute("ALTER TABLE vendas_pipeline ADD COLUMN criado_por_usuario_id INTEGER")
        if "atualizado_por_usuario_id" not in nomes:
            conn.execute("ALTER TABLE vendas_pipeline ADD COLUMN atualizado_por_usuario_id INTEGER")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_vendas_pipeline_empresa_data ON vendas_pipeline (empresa, data_venda DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_vendas_pipeline_empresa_etapa ON vendas_pipeline (empresa, etapa)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_vendas_pipeline_empresa_status ON vendas_pipeline (empresa, status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_vendas_pipeline_empresa_vendedor ON vendas_pipeline (empresa, vendedor_id)")
        conn.commit()


def garantir_tabelas_marketing():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS marketing_campanhas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                canal TEXT NOT NULL,
                investimento REAL DEFAULT 0,
                status TEXT NOT NULL,
                empresa TEXT NOT NULL,
                criado_em TEXT DEFAULT (datetime('now')),
                atualizado_em TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS marketing_leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                telefone TEXT,
                campanha_id INTEGER,
                campanha_nome TEXT,
                status TEXT NOT NULL,
                responsavel TEXT,
                empresa TEXT NOT NULL,
                criado_em TEXT DEFAULT (datetime('now')),
                atualizado_em TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS marketing_estrategias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                canal TEXT NOT NULL,
                objetivo TEXT,
                status TEXT NOT NULL,
                responsavel TEXT,
                empresa TEXT NOT NULL,
                criado_em TEXT DEFAULT (datetime('now')),
                atualizado_em TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.commit()


def garantir_tabelas_desenvolvimento():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS desenvolvimento_itens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa TEXT NOT NULL,
                titulo TEXT NOT NULL,
                descricao TEXT NOT NULL DEFAULT '',
                tipo TEXT NOT NULL DEFAULT 'tarefa',
                status TEXT NOT NULL DEFAULT 'backlog',
                prioridade TEXT NOT NULL DEFAULT 'media',
                responsavel_id INTEGER,
                responsavel_nome TEXT,
                pagina_afetada TEXT,
                origem TEXT NOT NULL DEFAULT 'interno',
                tags TEXT,
                prazo TEXT,
                criado_por_usuario_id INTEGER,
                criado_por_nome TEXT,
                atualizado_por_usuario_id INTEGER,
                atualizado_por_nome TEXT,
                concluido_em TEXT,
                criado_em TEXT DEFAULT (datetime('now')),
                atualizado_em TEXT DEFAULT (datetime('now'))
            )
        """)
        cols = conn.execute("PRAGMA table_info(desenvolvimento_itens)").fetchall()
        nomes = {c[1] for c in cols}
        if "pagina_afetada" not in nomes:
            conn.execute("ALTER TABLE desenvolvimento_itens ADD COLUMN pagina_afetada TEXT")
        if "origem" not in nomes:
            conn.execute("ALTER TABLE desenvolvimento_itens ADD COLUMN origem TEXT DEFAULT 'interno'")
        if "tags" not in nomes:
            conn.execute("ALTER TABLE desenvolvimento_itens ADD COLUMN tags TEXT")
        if "prazo" not in nomes:
            conn.execute("ALTER TABLE desenvolvimento_itens ADD COLUMN prazo TEXT")
        if "criado_por_usuario_id" not in nomes:
            conn.execute("ALTER TABLE desenvolvimento_itens ADD COLUMN criado_por_usuario_id INTEGER")
        if "criado_por_nome" not in nomes:
            conn.execute("ALTER TABLE desenvolvimento_itens ADD COLUMN criado_por_nome TEXT")
        if "atualizado_por_usuario_id" not in nomes:
            conn.execute("ALTER TABLE desenvolvimento_itens ADD COLUMN atualizado_por_usuario_id INTEGER")
        if "atualizado_por_nome" not in nomes:
            conn.execute("ALTER TABLE desenvolvimento_itens ADD COLUMN atualizado_por_nome TEXT")
        if "concluido_em" not in nomes:
            conn.execute("ALTER TABLE desenvolvimento_itens ADD COLUMN concluido_em TEXT")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS desenvolvimento_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                empresa TEXT NOT NULL,
                acao TEXT NOT NULL,
                descricao TEXT NOT NULL,
                autor_id INTEGER,
                autor_nome TEXT,
                criado_em TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dev_itens_empresa_status ON desenvolvimento_itens (empresa, status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dev_itens_empresa_prioridade ON desenvolvimento_itens (empresa, prioridade)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dev_itens_empresa_responsavel ON desenvolvimento_itens (empresa, responsavel_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dev_itens_empresa_atualizado ON desenvolvimento_itens (empresa, atualizado_em DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dev_logs_empresa_item ON desenvolvimento_logs (empresa, item_id, id DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dev_logs_empresa_data ON desenvolvimento_logs (empresa, criado_em DESC)")
        conn.commit()


def garantir_colunas_assinatura_usuario():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(usuarios)").fetchall()
        nomes = {c[1] for c in cols}
        if "plano" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN plano TEXT")
        if "status_assinatura" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN status_assinatura TEXT DEFAULT 'ATIVO'")
        if "pago_em" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN pago_em TEXT")
        conn.commit()


def garantir_colunas_trial_usuario():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(usuarios)").fetchall()
        nomes = {c[1] for c in cols}
        if "plan_type" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN plan_type TEXT DEFAULT 'basic'")
        if "trial_start_date" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN trial_start_date TEXT")
        if "trial_end_date" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN trial_end_date TEXT")
        if "subscription_status" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN subscription_status TEXT DEFAULT 'active'")
        if "is_blocked" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN is_blocked INTEGER DEFAULT 0")

        conn.execute("""
            UPDATE usuarios
            SET plan_type = COALESCE(NULLIF(plan_type, ''), CASE
                WHEN lower(COALESCE(plano, '')) IN ('trial', 'teste') THEN 'trial'
                ELSE 'basic'
            END),
                subscription_status = COALESCE(NULLIF(subscription_status, ''), lower(COALESCE(status_assinatura, 'active'))),
                is_blocked = COALESCE(is_blocked, 0)
        """)
        conn.commit()


def garantir_colunas_reset_senha_temporaria_usuario():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(usuarios)").fetchall()
        nomes = {c[1] for c in cols}
        if "senha_temporaria_ativa" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN senha_temporaria_ativa INTEGER DEFAULT 0")
        if "senha_temporaria_gerada_em" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN senha_temporaria_gerada_em TEXT")
        conn.commit()


def garantir_tabela_trial_empresas():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trial_empresas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa_normalizada TEXT NOT NULL UNIQUE,
                criado_em TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_trial_empresas_nome
            ON trial_empresas (empresa_normalizada)
        """)
        conn.commit()

def garantir_coluna_cliente_ativo():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(clientes)").fetchall()
        nomes = {c[1] for c in cols}
        if "ativo" not in nomes:
            conn.execute("ALTER TABLE clientes ADD COLUMN ativo INTEGER DEFAULT 1")
            conn.execute("UPDATE clientes SET ativo = 1 WHERE ativo IS NULL")
            conn.commit()


def garantir_colunas_clientes_extra():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(clientes)").fetchall()
        nomes = {c[1] for c in cols}
        if "data_nascimento" not in nomes:
            conn.execute("ALTER TABLE clientes ADD COLUMN data_nascimento TEXT")
        if "endereco" not in nomes:
            conn.execute("ALTER TABLE clientes ADD COLUMN endereco TEXT")
        if "email" not in nomes:
            conn.execute("ALTER TABLE clientes ADD COLUMN email TEXT")
        if "observacoes" not in nomes:
            conn.execute("ALTER TABLE clientes ADD COLUMN observacoes TEXT")
        if "criado_em" not in nomes:
            conn.execute("ALTER TABLE clientes ADD COLUMN criado_em TEXT")
            conn.execute("UPDATE clientes SET criado_em = datetime('now') WHERE criado_em IS NULL")
        conn.commit()


def garantir_tabela_clientes_observacoes():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clientes_observacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_id INTEGER NOT NULL,
                usuario_nome TEXT,
                observacao TEXT NOT NULL,
                criado_em TEXT DEFAULT (datetime('now')),
                empresa TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_clientes_observacoes_cliente
            ON clientes_observacoes (cliente_id, empresa)
        """)
        conn.commit()


def garantir_coluna_foto_cliente():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(clientes)").fetchall()
        nomes = {c[1] for c in cols}
        if "foto" not in nomes:
            conn.execute("ALTER TABLE clientes ADD COLUMN foto TEXT")
            conn.commit()


def garantir_colunas_checkin_agendamentos():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(agendamentos)").fetchall()
        nomes = {c[1] for c in cols}
        if "checkin_status" not in nomes:
            conn.execute("ALTER TABLE agendamentos ADD COLUMN checkin_status TEXT")
        if "checkin_at" not in nomes:
            conn.execute("ALTER TABLE agendamentos ADD COLUMN checkin_at TEXT")
        if "checkin_expira_em" not in nomes:
            conn.execute("ALTER TABLE agendamentos ADD COLUMN checkin_expira_em TEXT")
        conn.commit()


def garantir_tabela_clientes_fotos():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clientes_fotos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_id INTEGER NOT NULL,
                arquivo TEXT NOT NULL,
                empresa TEXT NOT NULL,
                criado_em TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.commit()


def garantir_clientes_sem_unico_telefone():
    # Migra bancos antigos que ainda possuem UNIQUE(telefone, empresa).
    with conectar() as conn:
        indices = conn.execute("PRAGMA index_list(clientes)").fetchall()
        tem_unico_telefone_empresa = False
        for idx in indices:
            if int(idx["unique"]) != 1:
                continue
            nome_idx = (idx["name"] or "").replace("'", "''")
            cols = conn.execute(f"PRAGMA index_info('{nome_idx}')").fetchall()
            colunas = [c["name"] for c in cols]
            if colunas == ["telefone", "empresa"]:
                tem_unico_telefone_empresa = True
                break

        if not tem_unico_telefone_empresa:
            return

        conn.execute("""
            CREATE TABLE clientes_tmp (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                telefone TEXT NOT NULL,
                email TEXT,
                data_nascimento TEXT,
                endereco TEXT,
                observacoes TEXT,
                foto TEXT,
                ativo INTEGER DEFAULT 1,
                criado_em TEXT,
                empresa TEXT NOT NULL
            )
        """)
        conn.execute("""
            INSERT INTO clientes_tmp (id, nome, telefone, email, data_nascimento, endereco, observacoes, foto, ativo, criado_em, empresa)
            SELECT id, nome, telefone, email, data_nascimento, endereco, observacoes, foto, COALESCE(ativo, 1), criado_em, empresa
            FROM clientes
        """)
        conn.execute("DROP TABLE clientes")
        conn.execute("ALTER TABLE clientes_tmp RENAME TO clientes")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_clientes_empresa_telefone ON clientes (empresa, telefone)")
        conn.commit()


def garantir_tabela_page_views():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS page_views (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sess_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                user_email TEXT NOT NULL,
                user_nome TEXT NOT NULL,
                path TEXT NOT NULL,
                method TEXT NOT NULL,
                empresa TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now')),
                created_ts INTEGER NOT NULL
            )
        """)
        conn.commit()


def garantir_tabela_login_events():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS login_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                user_email TEXT NOT NULL,
                user_nome TEXT NOT NULL,
                empresa TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now')),
                created_ts INTEGER NOT NULL
            )
        """)
        conn.commit()


def garantir_tabela_error_events():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS error_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa TEXT NOT NULL,
                path TEXT NOT NULL,
                method TEXT NOT NULL,
                status_code INTEGER NOT NULL,
                created_at TEXT DEFAULT (datetime('now')),
                created_ts INTEGER NOT NULL
            )
        """)
        conn.commit()


def garantir_tabela_support_chat_events():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS support_chat_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa TEXT NOT NULL,
                user_id INTEGER,
                path TEXT,
                event_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'ok',
                message_len INTEGER NOT NULL DEFAULT 0,
                detected_intent TEXT,
                resolved_intent TEXT,
                confidence REAL,
                response_type TEXT,
                reply_source TEXT,
                error_code TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                created_ts INTEGER NOT NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_support_chat_events_empresa_ts ON support_chat_events (empresa, created_ts)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_support_chat_events_event ON support_chat_events (empresa, event_type, created_ts)")
        conn.commit()


def registrar_support_chat_event(
    empresa,
    user_id=None,
    path="",
    event_type="chat_turn",
    status="ok",
    message_len=0,
    detected_intent="",
    resolved_intent="",
    confidence=0.0,
    response_type="",
    reply_source="",
    error_code="",
):
    try:
        garantir_tabela_support_chat_events()
        ts = int(time.time())
        with conectar() as conn:
            conn.execute("""
                INSERT INTO support_chat_events
                (empresa, user_id, path, event_type, status, message_len, detected_intent, resolved_intent, confidence, response_type, reply_source, error_code, created_ts)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                (empresa or "PUBLIC")[:120],
                int(user_id) if user_id else None,
                (path or "")[:240],
                (event_type or "chat_turn")[:40],
                (status or "ok")[:20],
                max(0, int(message_len or 0)),
                (detected_intent or "")[:60],
                (resolved_intent or "")[:60],
                float(confidence or 0.0),
                (response_type or "")[:60],
                (reply_source or "")[:40],
                (error_code or "")[:80],
                ts
            ))
            conn.commit()
    except Exception:
        pass


def garantir_tabela_retorno_alertas():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS retorno_alertas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_id INTEGER NOT NULL,
                profissional_id INTEGER,
                servico_texto TEXT,
                data_retorno TEXT NOT NULL,
                observacao TEXT,
                status TEXT NOT NULL DEFAULT 'AGUARDANDO',
                enviado_em TEXT,
                empresa TEXT NOT NULL,
                criado_em TEXT DEFAULT (datetime('now')),
                atualizado_em TEXT DEFAULT (datetime('now'))
            )
        """)
        cols = conn.execute("PRAGMA table_info(retorno_alertas)").fetchall()
        nomes = {c[1] for c in cols}
        if "enviado_em" not in nomes:
            conn.execute("ALTER TABLE retorno_alertas ADD COLUMN enviado_em TEXT")
            conn.commit()


def garantir_tabela_crm_excluidos():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS crm_excluidos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cliente_id INTEGER NOT NULL,
                empresa TEXT NOT NULL,
                criado_em TEXT NOT NULL DEFAULT (datetime('now')),
                motivo TEXT,
                permanente INTEGER NOT NULL DEFAULT 0,
                UNIQUE(cliente_id, empresa)
            )
        """)
        cols = conn.execute("PRAGMA table_info(crm_excluidos)").fetchall()
        nomes = {c[1] for c in cols}
        if "permanente" not in nomes:
            conn.execute("ALTER TABLE crm_excluidos ADD COLUMN permanente INTEGER NOT NULL DEFAULT 0")
        conn.commit()


def garantir_tabela_notificacoes_lidas():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notificacoes_lidas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa TEXT NOT NULL,
                usuario_id INTEGER NOT NULL,
                notif_key TEXT NOT NULL,
                lida_em TEXT NOT NULL DEFAULT (datetime('now')),
                UNIQUE (empresa, usuario_id, notif_key)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_notificacoes_lidas_usuario
            ON notificacoes_lidas (empresa, usuario_id, lida_em)
        """)
        conn.commit()


def garantir_tabela_notifications():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                company_id TEXT NOT NULL,
                type TEXT NOT NULL,
                category TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'low',
                title TEXT NOT NULL,
                message TEXT NOT NULL DEFAULT '',
                content TEXT NOT NULL DEFAULT '',
                action_url TEXT,
                related_id INTEGER,
                related_type TEXT,
                is_read INTEGER NOT NULL DEFAULT 0,
                is_archived INTEGER NOT NULL DEFAULT 0,
                is_deleted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                read_at TEXT,
                archived_at TEXT,
                deleted_at TEXT,
                expires_at TEXT,
                source_key TEXT,
                UNIQUE (company_id, user_id, source_key)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_notifications_user_main
            ON notifications (company_id, user_id, is_archived, is_deleted, is_read, created_at)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_notifications_user_priority
            ON notifications (company_id, user_id, priority, created_at)
        """)
        conn.commit()


def garantir_coluna_token_expira_checkout():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(checkout_assinaturas)").fetchall()
        nomes = {c[1] for c in cols}
        if "token_expira_em" not in nomes:
            conn.execute("ALTER TABLE checkout_assinaturas ADD COLUMN token_expira_em TEXT")
        conn.execute("""
            UPDATE checkout_assinaturas
            SET token_expira_em = datetime(COALESCE(atualizado_em, criado_em), '+7 day')
            WHERE token_cadastro IS NOT NULL
              AND (token_expira_em IS NULL OR token_expira_em = '')
        """)
        conn.commit()


def garantir_coluna_parcelas_checkout():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(checkout)").fetchall()
        nomes = {c[1] for c in cols}
        if "parcelas" not in nomes:
            conn.execute("ALTER TABLE checkout ADD COLUMN parcelas INTEGER NOT NULL DEFAULT 1")
        conn.execute("""
            UPDATE checkout
            SET parcelas = 1
            WHERE parcelas IS NULL OR parcelas < 1
        """)
        conn.commit()


def garantir_agendamento_servicos():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agendamento_servicos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agendamento_id INTEGER NOT NULL,
                servico_id INTEGER NOT NULL,
                empresa TEXT NOT NULL,
                UNIQUE (agendamento_id, servico_id, empresa)
            )
        """)
        conn.execute("""
            INSERT OR IGNORE INTO agendamento_servicos (agendamento_id, servico_id, empresa)
            SELECT id, servico_id, empresa FROM agendamentos
        """)
        conn.commit()

def garantir_tabela_servico_categorias():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS servico_categorias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                empresa TEXT NOT NULL,
                criado_em TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_servico_categorias_empresa_nome
            ON servico_categorias (empresa, nome)
        """)
        conn.commit()

def garantir_coluna_categoria_servico():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(servicos)").fetchall()
        nomes = {c[1] for c in cols}
        if "categoria_id" not in nomes:
            conn.execute("ALTER TABLE servicos ADD COLUMN categoria_id INTEGER")
            conn.commit()


def garantir_colunas_comissao_servico():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(servicos)").fetchall()
        nomes = {c[1] for c in cols}
        alterou = False
        if "comissao_tipo" not in nomes:
            conn.execute("ALTER TABLE servicos ADD COLUMN comissao_tipo TEXT")
            alterou = True
        if "comissao_valor" not in nomes:
            conn.execute("ALTER TABLE servicos ADD COLUMN comissao_valor REAL")
            alterou = True
        if alterou:
            conn.commit()

def atualizar_cores_status_padrao(empresa):
    cores = {
        "AGENDADO": "#90a4ae",
        "CONFIRMADO": "#1e88e5",
        "EM ESPERA": "#fbc02d",
        "ATENDIDO": "#2e7d32",
        "FALTOU": "#c62828"
    }
    with conectar() as conn:
        for nome, cor in cores.items():
            conn.execute("""
                UPDATE status_agendamento
                SET cor = ?
                WHERE nome = ? AND empresa = ?
            """, (cor, nome, empresa))
        conn.commit()

def calcular_hora_fim(hora_inicio, duracao_minutos):
    try:
        h, m = hora_inicio.split(":")
        total = int(h) * 60 + int(m) + int(duracao_minutos)
        return f"{total // 60:02d}:{total % 60:02d}"
    except Exception:
        return hora_inicio

def parse_duracao_minutos(valor):
    if valor is None:
        return None

    if isinstance(valor, (int, float)):
        minutos_num = int(valor)
        return minutos_num if minutos_num > 0 else None

    txt = str(valor).strip().lower()
    if not txt:
        return None

    m_hhmm = re.match(r"^(\d{1,2}):(\d{1,2})$", txt)
    if m_hhmm:
        h = int(m_hhmm.group(1))
        m = int(m_hhmm.group(2))
        total = (h * 60) + m
        return total if total > 0 else None

    m_horas = re.match(r"^(\d+)\s*h(?:\s*(\d{1,2}))?$", txt)
    if m_horas:
        h = int(m_horas.group(1))
        m = int(m_horas.group(2) or 0)
        total = (h * 60) + m
        return total if total > 0 else None

    digitos = re.sub(r"\D+", "", txt)
    if not digitos:
        return None

    try:
        minutos_num = int(digitos)
    except Exception:
        return None

    return minutos_num if minutos_num > 0 else None

def _hora_para_minutos(hora):
    try:
        h, m = hora.split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return 0

def _minutos_para_hora(total):
    return f"{total // 60:02d}:{total % 60:02d}"

def _intervalo_sobrepoe(inicio_a, fim_a, inicio_b, fim_b):
    return inicio_a < fim_b and fim_a > inicio_b

def _normalizar_lista_ids(valores):
    if not valores:
        return []
    if isinstance(valores, (str, int)):
        valores = [valores]
    ids = []
    for v in valores:
        try:
            n = int(v)
        except Exception:
            continue
        if n > 0:
            ids.append(n)
    return ids

def _validar_agendamento_edicao(conn, empresa, data_ag, hora_inicio, servico_ids, profissional_id, agendamento_id=None):
    if not data_ag or not hora_inicio:
        return False, "Informe data e hor\u00e1rio v\u00e1lidos.", None

    servico_ids = _normalizar_lista_ids(servico_ids)
    if not servico_ids:
        return False, "Selecione pelo menos um servi\u00e7o.", None

    profissional_row = conn.execute("""
        SELECT id FROM profissionais WHERE id = ? AND empresa = ?
    """, (profissional_id, empresa)).fetchone()
    if not profissional_row:
        return False, "Profissional inv\u00e1lido.", None

    placeholders = ",".join(["?"] * len(servico_ids))
    servicos = conn.execute(f"""
        SELECT id, nome, valor, duracao
        FROM servicos
        WHERE empresa = ? AND id IN ({placeholders})
    """, [empresa, *servico_ids]).fetchall()
    if len(servicos) != len(servico_ids):
        return False, "Servi\u00e7o inv\u00e1lido.", None

    total_duracao = 0
    for s in servicos:
        minutos = parse_duracao_minutos(s["duracao"])
        if minutos:
            total_duracao += minutos
    if total_duracao <= 0:
        return False, "Servi\u00e7o com dura\u00e7\u00e3o inv\u00e1lida.", None

    regras = conn.execute("""
        SELECT servico_id
        FROM comissoes
        WHERE profissional_id = ? AND empresa = ?
    """, (profissional_id, empresa)).fetchall()
    if regras:
        permitidos = {r["servico_id"] for r in regras}
        if any(int(sid) not in permitidos for sid in servico_ids):
            return False, "Profissional n\u00e3o atende aos servi\u00e7os selecionados.", None

    intervalo_agenda = obter_intervalo_agenda_empresa(empresa)
    hora_inicio_ajustada = ajustar_hora_inicio_para_intervalo(hora_inicio, intervalo_agenda)
    hora_fim = calcular_hora_fim(hora_inicio_ajustada, total_duracao)

    dia_semana = int(
        sqlite3.connect(":memory:")
        .execute("SELECT strftime('%w', ?)", (data_ag,))
        .fetchone()[0]
    )

    horarios, intervalos = obter_horarios_empresa(empresa)
    horario_dia = next((h for h in horarios if h["dia_semana"] == dia_semana), None)
    if not horario_dia or horario_dia["fechado"]:
        return False, "Dia fechado.", None

    if not (horario_dia["hora_inicio"] <= hora_inicio_ajustada < horario_dia["hora_fim"]):
        return False, "Fora do hor\u00e1rio de atendimento.", None

    if hora_fim > horario_dia["hora_fim"]:
        return False, "Fora do hor\u00e1rio de atendimento.", None

    for inter in intervalos:
        if inter["dia_semana"] != dia_semana:
            continue
        if _intervalo_sobrepoe(
            _hora_para_minutos(hora_inicio_ajustada),
            _hora_para_minutos(hora_fim),
            _hora_para_minutos(inter["inicio"]),
            _hora_para_minutos(inter["fim"])
        ):
            return False, "Hor\u00e1rio em intervalo.", None

    agendamento_id_int = None
    try:
        agendamento_id_int = int(agendamento_id) if agendamento_id is not None else None
    except Exception:
        agendamento_id_int = None

    conflitos = conn.execute("""
        SELECT id, hora_inicio, hora_fim
        FROM agendamentos
        WHERE profissional_id = ? AND data = ? AND empresa = ?
    """, (profissional_id, data_ag, empresa)).fetchall()
    for c in conflitos:
        if agendamento_id_int and int(c["id"]) == agendamento_id_int:
            continue
        if _intervalo_sobrepoe(
            _hora_para_minutos(hora_inicio_ajustada),
            _hora_para_minutos(hora_fim),
            _hora_para_minutos(c["hora_inicio"]),
            _hora_para_minutos(c["hora_fim"])
        ):
            return False, "Profissional ocupado no mesmo hor\u00e1rio.", None

    detalhes = {
        "hora_inicio": hora_inicio_ajustada,
        "hora_fim": hora_fim,
        "duracao_total": total_duracao,
        "servicos": servicos
    }
    return True, "", detalhes






# =========================
# LOGIN REQUIRED
# =========================
def _verificar_assinatura_sessao():
    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")
    if not usuario_id or not empresa:
        return True, None

    try:
        with conectar() as conn:
            row = conn.execute("""
                SELECT email, plano, status_assinatura, pago_em, plan_type, trial_end_date, subscription_status, is_blocked
                FROM usuarios
                WHERE id = ? AND empresa = ?
            """, (usuario_id, empresa)).fetchone()
        if not row:
            return False, "usuario_invalido"

        email = (row["email"] or "").strip().lower()
        if eh_usuario_proprietario(email):
            return True, None

        plan_type = (row["plan_type"] or "").strip().lower()
        if plan_type == "trial":
            _garantir_status_trial_usuario(usuario_id, empresa)
            return True, None

        status_norm = normalizar_status_assinatura(row["status_assinatura"])

        if status_norm == "active" and assinatura_expirada(row["pago_em"]):
            # Marca inadimplente automaticamente (nao renovou).
            with conectar() as conn:
                conn.execute("""
                    UPDATE usuarios
                    SET status_assinatura = 'overdue'
                    WHERE id = ?
                """, (usuario_id,))
                conn.commit()
            return False, "overdue"

        if status_norm != "active":
            return False, status_norm

        return True, None
    except Exception:
        # Em erro de leitura, falha fechado para evitar liberar acesso indevido.
        return False, "erro_assinatura"


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "usuario_id" not in session:
            return redirect(url_for("login"))
        if session.get("senha_temporaria_ativa"):
            endpoint = (request.endpoint or "").strip()
            if endpoint != "senha_obrigatoria":
                if request.path.startswith("/api/"):
                    return {"erro": "Troca de senha obrigatoria pendente. Defina uma nova senha para continuar."}, 403
                return redirect(url_for("senha_obrigatoria"))
        ok, motivo = _verificar_assinatura_sessao()
        if not ok:
            session.clear()
            if request.path.startswith("/api/"):
                return {"erro": "Assinatura inativa. Finalize o pagamento para liberar o acesso."}, 402
            flash("Assinatura inativa. Finalize o pagamento para liberar o acesso.", "erro")
            return redirect(url_for("checkout_plano"))
        return f(*args, **kwargs)
    return decorated_function


def _cliente_portal_sessao_expirada():
    last_active = session.get("cliente_portal_last_active")
    if not last_active:
        return True
    dt = _parse_sqlite_dt(last_active)
    if not dt:
        return True
    return dt + timedelta(hours=CLIENTE_PORTAL_TIMEOUT_HORAS) < datetime.utcnow()


def _limpar_sessao_cliente_portal():
    for key in list(session.keys()):
        if key.startswith("cliente_portal_"):
            session.pop(key, None)


def _atualizar_sessao_cliente_portal():
    session["cliente_portal_last_active"] = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


def cliente_portal_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        empresa_param = kwargs.get("empresa")
        cliente_id = session.get("cliente_portal_id")
        empresa = session.get("cliente_portal_empresa")
        if not cliente_id or not empresa:
            if request.path.startswith("/api/"):
                return {"erro": "Sessao do cliente invalida."}, 401
            return redirect(url_for("cliente_portal_login", empresa=empresa_param or ""))
        if empresa_param and empresa_param != empresa:
            _limpar_sessao_cliente_portal()
            if request.path.startswith("/api/"):
                return {"erro": "Sessao do cliente invalida."}, 403
            return redirect(url_for("cliente_portal_login", empresa=empresa_param))
        if _cliente_portal_sessao_expirada():
            _limpar_sessao_cliente_portal()
            if request.path.startswith("/api/"):
                return {"erro": "Sessao expirada. Faca login novamente."}, 401
            flash("Sessao expirada. Faca login novamente.", "erro")
            return redirect(url_for("cliente_portal_login", empresa=empresa_param or empresa))
        _atualizar_sessao_cliente_portal()
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "usuario_id" not in session:
            if request.path.startswith("/api/"):
                return {"erro": "Não autenticado."}, 401
            return redirect(url_for("login"))
        ok, motivo = _verificar_assinatura_sessao()
        if not ok:
            session.clear()
            if request.path.startswith("/api/"):
                return {"erro": "Assinatura inativa."}, 402
            flash("Assinatura inativa. Finalize o pagamento para liberar o acesso.", "erro")
            return redirect(url_for("checkout_plano"))
        if usuario_sessao_eh_proprietario():
            return f(*args, **kwargs)
        permissoes_usuario = obter_permissoes_usuario(session["usuario_id"])
        if permissoes_usuario.get("admin"):
            return f(*args, **kwargs)
        if sessao_admin_ativa() and session.get("admin_empresa") == session.get("empresa"):
            return f(*args, **kwargs)
        if not sessao_admin_ativa():
            if request.path.startswith("/api/"):
                return {"erro": "Admin não autenticado."}, 401
            return redirect(url_for("admin_login"))
        if session.get("admin_empresa") != session.get("empresa"):
            if request.path.startswith("/api/"):
                return {"erro": "Admin inválido para a empresa."}, 403
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated_function


def qualquer_permissao_required(*chaves):
    chaves_validas = tuple(str(chave or "").strip() for chave in chaves if str(chave or "").strip())

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if "usuario_id" not in session:
                if request.path.startswith("/api/"):
                    return {"erro": "Nao autenticado."}, 401
                return redirect(url_for("login"))
            ok, _motivo = _verificar_assinatura_sessao()
            if not ok:
                session.clear()
                if request.path.startswith("/api/"):
                    return {"erro": "Assinatura inativa."}, 402
                flash("Assinatura inativa. Finalize o pagamento para liberar o acesso.", "erro")
                return redirect(url_for("checkout_plano"))
            if usuario_sessao_eh_proprietario():
                return f(*args, **kwargs)
            if sessao_admin_ativa():
                return f(*args, **kwargs)

            permissoes = obter_permissoes_usuario(session["usuario_id"])
            if not any(permissoes.get(chave) for chave in chaves_validas):
                if request.path.startswith("/api/"):
                    return {"erro": "Acesso negado."}, 403
                flash("Acesso negado.", "erro")
                return redirect(url_for("init"))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def permissao_required(coluna):
    chave_legada = {
        "pode_servicos": "servicos",
        "pode_profissionais": "profissionais",
        "pode_comissoes": "comissoes",
        "pode_faturamento": "faturamento",
        "pode_configuracoes": "configuracoes",
    }.get(coluna)

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if "usuario_id" not in session:
                if request.path.startswith("/api/"):
                    return {"erro": "Nao autenticado."}, 401
                return redirect(url_for("login"))
            ok, motivo = _verificar_assinatura_sessao()
            if not ok:
                session.clear()
                if request.path.startswith("/api/"):
                    return {"erro": "Assinatura inativa."}, 402
                flash("Assinatura inativa. Finalize o pagamento para liberar o acesso.", "erro")
                return redirect(url_for("checkout_plano"))
            if usuario_sessao_eh_proprietario():
                return f(*args, **kwargs)
            if sessao_admin_ativa():
                return f(*args, **kwargs)
            if chave_legada:
                permitido = obter_permissoes_usuario(session["usuario_id"]).get(chave_legada)
            else:
                with conectar() as conn:
                    row = conn.execute(
                        f"SELECT {coluna} FROM usuarios WHERE id = ?",
                        (session["usuario_id"],)
                    ).fetchone()
                permitido = bool(row and row[0] == 1)
            if not permitido:
                if request.path.startswith("/api/"):
                    return {"erro": "Acesso negado."}, 403
                flash("Acesso negado.", "erro")
                return redirect(url_for("init"))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def permissao_pagina_required(chave):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if "usuario_id" not in session:
                if request.path.startswith("/api/"):
                    return {"erro": "Nao autenticado."}, 401
                return redirect(url_for("login"))
            ok, _motivo = _verificar_assinatura_sessao()
            if not ok:
                session.clear()
                if request.path.startswith("/api/"):
                    return {"erro": "Assinatura inativa."}, 402
                flash("Assinatura inativa. Finalize o pagamento para liberar o acesso.", "erro")
                return redirect(url_for("checkout_plano"))
            if usuario_sessao_eh_proprietario():
                return f(*args, **kwargs)
            if sessao_admin_ativa():
                return f(*args, **kwargs)

            permissoes = obter_permissoes_usuario(session["usuario_id"])
            if not permissoes.get(chave):
                if request.path.startswith("/api/"):
                    return {"erro": "Acesso negado."}, 403
                flash("Acesso negado.", "erro")
                return redirect(url_for("init"))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


PLANO_ORDEM_ACESSO = {
    "basico": 1,
    "medio": 2,
    "premium": 3,
}


def normalizar_plano_assinatura(plano_bruto):
    plano = (plano_bruto or "").strip().lower()
    if plano in {"trial", "teste"}:
        return "trial"
    if plano in {"basico", "b�sico", "basic"}:
        return "basico"
    if plano in {"medio", "m�dio", "medium", "mid", "padrao", "padrão", "standard"}:
        return "medio"
    if plano in {"premium", "pro"}:
        return "premium"
    return "basico"


def obter_plano_usuario(usuario_id, empresa):
    with conectar() as conn:
        row = conn.execute("""
            SELECT plan_type, plano
            FROM usuarios
            WHERE id = ? AND empresa = ?
        """, (usuario_id, empresa)).fetchone()
    if not row:
        return "basico"

    plan_type = normalizar_plano_assinatura(row["plan_type"])
    plano = normalizar_plano_assinatura(row["plano"])
    if plan_type == "trial" or plano == "trial":
        return "trial"
    if plan_type in PLANO_ORDEM_ACESSO:
        return plan_type
    if plano in PLANO_ORDEM_ACESSO:
        return plano
    return "basico"


def plano_minimo_required(plano_minimo):
    minimo = normalizar_plano_assinatura(plano_minimo)
    minimo_nivel = PLANO_ORDEM_ACESSO.get(minimo, PLANO_ORDEM_ACESSO["basico"])

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if "usuario_id" not in session:
                return redirect(url_for("login"))

            ok, _motivo = _verificar_assinatura_sessao()
            if not ok:
                session.clear()
                if request.path.startswith("/api/"):
                    return {"erro": "Assinatura inativa. Finalize o pagamento para liberar o acesso."}, 402
                flash("Assinatura inativa. Finalize o pagamento para liberar o acesso.", "erro")
                return redirect(url_for("checkout_plano"))

            if usuario_sessao_eh_proprietario():
                return f(*args, **kwargs)

            plano_usuario = obter_plano_usuario(session["usuario_id"], session["empresa"])
            if plano_usuario == "trial":
                return f(*args, **kwargs)

            nivel_usuario = PLANO_ORDEM_ACESSO.get(plano_usuario, PLANO_ORDEM_ACESSO["basico"])
            if nivel_usuario < minimo_nivel:
                if request.path.startswith("/api/"):
                    return {"erro": "Seu plano atual nao libera este modulo."}, 403
                flash("Seu plano atual nao libera este modulo.", "erro")
                return redirect(url_for("init"))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def obter_permissoes_usuario(usuario_id):
    with conectar() as conn:
        row = conn.execute("""
            SELECT {campos}
            FROM usuarios
            WHERE id = ?
        """.format(campos=COLUNAS_PERMISSAO_SQL), (usuario_id,)).fetchone()
    if not row:
        return _base_permissoes_usuario(False)
    if eh_usuario_proprietario(row["email"]):
        return todas_permissoes_usuario(True)
    plano_usuario = normalizar_plano_assinatura(row["plan_type"] if "plan_type" in row.keys() else "")
    plano_legacy = normalizar_plano_assinatura(row["plano"] if "plano" in row.keys() else "")
    if plano_usuario == "trial" or plano_legacy == "trial":
        return permissoes_trial_operacional()
    return serializar_permissoes_usuario_row(row)


def _formatar_rotulo_plano_header(plano_bruto):
    plano = normalizar_plano_assinatura(plano_bruto)
    mapa = {
        "trial": "Plano Trial",
        "basico": "Plano Básico",
        "medio": "Plano Padrão",
        "premium": "Plano Premium",
        "dev": "Plano Dev",
        "owner": "Plano Owner",
    }
    return mapa.get(plano, "Plano Goagendy")


def _iniciais_empresa_header(nome):
    partes = [p for p in re.split(r"\s+", (nome or "").strip()) if p]
    if not partes:
        return "GG"
    if len(partes) == 1:
        return partes[0][:2].upper()
    return f"{partes[0][:1]}{partes[1][:1]}".upper()


def obter_contexto_header(usuario_id, empresa, usuario=None, permissoes=None):
    cache = getattr(g, "_header_context_cache", None)
    if cache and cache.get("usuario_id") == usuario_id and cache.get("empresa") == empresa:
        return cache["payload"]

    permissoes = permissoes or obter_permissoes_usuario(usuario_id)
    hoje_md = date.today().strftime("%m-%d")
    empresa_nome = empresa or ""
    empresa_logo = None
    empresa_id = None
    notificacoes_nao_lidas = 0
    solicitacoes_pendentes = 0
    aniversariantes_hoje = 0
    retornos_pendentes = 0
    role_label = ""

    try:
        with conectar() as conn:
            empresa_row = conn.execute("""
                SELECT id, nome_fantasia, logo
                FROM empresa_dados
                WHERE empresa = ?
                LIMIT 1
            """, (empresa,)).fetchone()
            if empresa_row:
                empresa_id = empresa_row["id"]
                empresa_nome = (empresa_row["nome_fantasia"] or "").strip() or empresa_nome
                empresa_logo = (empresa_row["logo"] or "").strip() or None

            notificacoes_row = conn.execute("""
                SELECT COUNT(*) AS total
                FROM notifications
                WHERE company_id = ?
                  AND user_id = ?
                  AND is_deleted = 0
                  AND is_archived = 0
                  AND is_read = 0
                  AND (expires_at IS NULL OR date(expires_at) >= date('now'))
            """, (empresa, usuario_id)).fetchone()
            notificacoes_nao_lidas = int((notificacoes_row["total"] if notificacoes_row else 0) or 0)

            solicitacoes_row = conn.execute("""
                SELECT COUNT(*) AS total
                FROM agendamento_solicitacoes
                WHERE empresa = ?
                  AND status = 'PENDENTE'
            """, (empresa,)).fetchone()
            solicitacoes_pendentes = int((solicitacoes_row["total"] if solicitacoes_row else 0) or 0)

            aniversariantes_row = conn.execute("""
                SELECT COUNT(*) AS total
                FROM clientes
                WHERE empresa = ?
                  AND ativo = 1
                  AND data_nascimento IS NOT NULL
                  AND data_nascimento <> ''
                  AND strftime('%m-%d', data_nascimento) = ?
            """, (empresa, hoje_md)).fetchone()
            aniversariantes_hoje = int((aniversariantes_row["total"] if aniversariantes_row else 0) or 0)

            retornos_row = conn.execute("""
                SELECT COUNT(*) AS total
                FROM retorno_alertas ra
                JOIN clientes c
                  ON c.id = ra.cliente_id
                 AND c.empresa = ra.empresa
                WHERE ra.empresa = ?
                  AND c.id NOT IN (
                    SELECT cliente_id
                    FROM crm_excluidos
                    WHERE empresa = ?
                  )
                  AND ra.status IN ('AGUARDANDO', 'AGUARDANDO_RESPOSTA', 'NAO_RESPONDEU')
                  AND ra.data_retorno <= date('now')
            """, (empresa, empresa)).fetchone()
            retornos_pendentes = int((retornos_row["total"] if retornos_row else 0) or 0)
    except Exception:
        empresa_nome = empresa_nome or empresa or ""

    usuario_email = ""
    perfil_acesso_usuario = ""
    if usuario:
        usuario_email = (usuario["email"] or "").strip().lower()
        if "perfil_acesso" in usuario.keys():
            perfil_acesso_usuario = normalizar_perfil_acesso_usuario(usuario["perfil_acesso"])
    if usuario_email and eh_usuario_proprietario(usuario_email):
        role_label = "Proprietario"
    elif perfil_acesso_usuario:
        role_label = rotulo_perfil_acesso_usuario(perfil_acesso_usuario, usuario_email)

    payload = {
        "header_workspace": {
            "empresa_id": empresa_id,
            "nome": empresa_nome or empresa or "Goagendy",
            "logo": empresa_logo,
            "iniciais": _iniciais_empresa_header(empresa_nome or empresa or "Goagendy"),
            "plano_label": _formatar_rotulo_plano_header(obter_plano_usuario(usuario_id, empresa)),
            "role_label": role_label,
        },
        "header_menu_badges": {
            "notificacoes": notificacoes_nao_lidas,
            "agenda": solicitacoes_pendentes,
            "crm": retornos_pendentes,
            "clientes": aniversariantes_hoje,
        },
    }
    g._header_context_cache = {
        "usuario_id": usuario_id,
        "empresa": empresa,
        "payload": payload,
    }
    return payload


def limpar_alertas_expirados(empresa):
    with conectar() as conn:
        # Regra CRM: após 7 dias em AGENDADO, apenas oculta do CRM principal.
        # Não envia para "Excluídos" para não poluir a lista.
        conn.execute("""
            UPDATE retorno_alertas
            SET status = 'ARQUIVADO',
                atualizado_em = datetime('now')
            WHERE empresa = ?
              AND status = 'AGENDADO'
              AND datetime(COALESCE(NULLIF(atualizado_em, ''), criado_em)) <= datetime('now', '-7 day')
        """, (empresa,))

        conn.execute("""
            DELETE FROM retorno_alertas
            WHERE empresa = ?
              AND data_retorno IS NOT NULL
              AND date(data_retorno) < date('now', '-30 day')
        """, (empresa,))
        conn.commit()


def obter_config_plano(plano_id):
    return payments.obter_config_plano(plano_id)


def listar_planos_assinatura():
    return payments.listar_planos()


def checkout_test_mode_ativo():
    return payments.is_test_mode()


def _criar_checkout_stripe(external_reference, plano_cfg, nome, email):
    return payments.criar_checkout_stripe_session(
        external_reference=external_reference,
        plano_cfg=plano_cfg,
        nome=nome,
        email=email,
        success_url=external_url_for("pagamento_sucesso"),
        failure_url=external_url_for("pagamento_falha"),
    )


def _enviar_email_resend(destinatario, assunto, texto, html):
    if not RESEND_API_KEY:
        return False
    if resend is None:
        logger_payments.warning("Resend indisponivel: biblioteca resend nao instalada.")
        return False
    try:
        resend.api_key = RESEND_API_KEY
        resend.Emails.send({
            "from": RESEND_FROM_EMAIL,
            "to": destinatario,
            "subject": assunto,
            "text": texto,
            "html": html,
        })
        return True
    except Exception as exc:
        logger_payments.exception("Falha ao enviar email via Resend: %s", exc)
        return False


def enviar_email_compra(destinatario, nome, link_cadastro):
    assunto = "Goagendy - Compra confirmada"
    saudacao = f"Ola {nome}," if nome else "Ola,"
    corpo = (
        f"{saudacao}\n\n"
        "Parabens pela sua compra no Goagendy!\n\n"
        "Para criar seu cadastro e acessar o sistema, use o link abaixo:\n"
        f"{link_cadastro}\n\n"
        "Se precisar de ajuda, responda este email."
    )
    html = (
        f"<p>{saudacao}</p>"
        "<p>Parabens pela sua compra no Goagendy!</p>"
        "<p>Para criar seu cadastro e acessar o sistema, use o link abaixo:</p>"
        f'<p><a href="{link_cadastro}">{link_cadastro}</a></p>'
        "<p>Se precisar de ajuda, responda este email.</p>"
    )

    if _enviar_email_resend(destinatario, assunto, corpo, html):
        return True

    smtp_host = os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("SMTP_PORT") or 587)
    smtp_user = os.environ.get("SMTP_USER")
    smtp_pass = os.environ.get("SMTP_PASS")
    smtp_from = os.environ.get("SMTP_FROM") or smtp_user
    usar_tls = (os.environ.get("SMTP_STARTTLS") or "1") != "0"

    if not smtp_host or not smtp_from:
        print("SMTP nao configurado. Email nao enviado.")
        return False

    msg = EmailMessage()
    msg["Subject"] = assunto
    msg["From"] = smtp_from
    msg["To"] = destinatario
    msg.set_content(corpo)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as smtp:
            smtp.ehlo()
            if usar_tls:
                smtp.starttls()
                smtp.ehlo()
            if smtp_user and smtp_pass:
                smtp.login(smtp_user, smtp_pass)
            smtp.send_message(msg)
        return True
    except Exception as exc:
        print(f"Falha ao enviar email: {exc}")
        return False


def enviar_email_recuperacao_senha(destinatario, nome, link_reset):
    assunto = "Goagendy - Recuperacao de senha"
    saudacao = f"Ola {nome}," if nome else "Ola,"
    corpo = (
        f"{saudacao}\n\n"
        "Recebemos um pedido para redefinir sua senha.\n\n"
        "Use o link abaixo para criar uma nova senha:\n"
        f"{link_reset}\n\n"
        f"Esse link expira em {TOKEN_RECUPERACAO_VALIDADE_MIN} minutos.\n"
        "Se voce nao solicitou essa alteracao, ignore este email."
    )
    html = (
        f"<p>{saudacao}</p>"
        "<p>Recebemos um pedido para redefinir sua senha.</p>"
        "<p>Use o link abaixo para criar uma nova senha:</p>"
        f'<p><a href="{link_reset}">{link_reset}</a></p>'
        f"<p>Esse link expira em {TOKEN_RECUPERACAO_VALIDADE_MIN} minutos.</p>"
        "<p>Se voce nao solicitou essa alteracao, ignore este email.</p>"
    )

    if _enviar_email_resend(destinatario, assunto, corpo, html):
        return True

    smtp_host = os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("SMTP_PORT") or 587)
    smtp_user = os.environ.get("SMTP_USER")
    smtp_pass = os.environ.get("SMTP_PASS")
    smtp_from = os.environ.get("SMTP_FROM") or smtp_user
    usar_tls = (os.environ.get("SMTP_STARTTLS") or "1") != "0"

    if not smtp_host or not smtp_from:
        print("SMTP nao configurado. Email de recuperacao nao enviado.")
        return False

    msg = EmailMessage()
    msg["Subject"] = assunto
    msg["From"] = smtp_from
    msg["To"] = destinatario
    msg.set_content(corpo)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as smtp:
            smtp.ehlo()
            if usar_tls:
                smtp.starttls()
                smtp.ehlo()
            if smtp_user and smtp_pass:
                smtp.login(smtp_user, smtp_pass)
            smtp.send_message(msg)
        return True
    except Exception as exc:
        print(f"Falha ao enviar email de recuperacao: {exc}")
        return False


@app.context_processor
def inject_perfil_foto():
    if "usuario_id" not in session:
        return {"csrf_token": gerar_csrf_token()}
    with conectar() as conn:
        usuario = conn.execute(
            "SELECT nome, email, numero, empresa, foto, perfil_acesso FROM usuarios WHERE id = ?",
            (session["usuario_id"],)
        ).fetchone()
    permissoes = obter_permissoes_usuario(session["usuario_id"])
    perfil_acesso_usuario = normalizar_perfil_acesso_usuario((usuario["perfil_acesso"] if usuario and "perfil_acesso" in usuario.keys() else ""))
    contexto_central_comando = construir_contexto_central_comando(
        nome_usuario=(usuario["nome"] if usuario else ""),
        perfil_acesso=identificar_perfil_central_comando(
            row=usuario,
            permissoes=permissoes,
            email=(usuario["email"] if usuario else ""),
        ),
        permissoes=permissoes,
    )
    command_header_compact = header_comando_compacto_ativo(
        command_home_enabled=bool(contexto_central_comando),
        endpoint=(request.endpoint if request else ""),
        init_view=(request.args.get("view") if request else ""),
    )
    header_contexto = obter_contexto_header(
        session["usuario_id"],
        session.get("empresa"),
        usuario=usuario,
        permissoes=permissoes,
    )
    return {
        "perfil_foto": usuario["foto"] if usuario else None,
        "usuario_nome": usuario["nome"] if usuario else "",
        "usuario_email": usuario["email"] if usuario else "",
        "usuario_numero": usuario["numero"] if usuario else "",
        "usuario_empresa": usuario["empresa"] if usuario else "",
        "permissoes_usuario": permissoes,
        "perfil_acesso_usuario": perfil_acesso_usuario,
        "perfil_acesso_label": rotulo_perfil_acesso_usuario(perfil_acesso_usuario, usuario["email"] if usuario else ""),
        "command_home_enabled": bool(contexto_central_comando),
        "command_home_url": (url_for("init") if contexto_central_comando else ""),
        "command_header_compact": command_header_compact,
        "pode_ver_controle_admin": bool(permissoes.get("controle")),
        "csrf_token": gerar_csrf_token(),
        **header_contexto,
    }


@app.route("/api/status")
@login_required
def listar_status():
    empresa = session["empresa"]

    with conectar() as conn:
        rows = conn.execute("""
            SELECT * FROM status_agendamento
            WHERE empresa = ?
            ORDER BY id
        """, (empresa,)).fetchall()

    return {"status": [dict(r) for r in rows]}


@app.route("/api/trial/status")
@login_required
def api_trial_status():
    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")
    if not usuario_id or not empresa:
        return {"trial": False}

    info = obter_status_trial_usuario(usuario_id, empresa)
    if not info:
        return {"trial": False}

    dias_restantes = info.get("dias_restantes")
    bloqueado = bool(info.get("bloqueado"))
    return {
        "trial": True,
        "dias_restantes": dias_restantes,
        "bloqueado": bloqueado,
        "mensagem": mensagem_banner_trial(dias_restantes, bloqueado),
        "checkout_url": url_for("checkout_plano"),
    }


@app.get("/__dev_reload_marker")
def dev_reload_marker():
    if IS_PROD or not DEV_AUTO_BROWSER_RELOAD:
        return {"enabled": False, "marker": "0"}
    return {"enabled": True, "marker": _obter_marker_reload_dev()}


@app.route("/api/status", methods=["POST"])
@login_required
def criar_status():
    empresa = session["empresa"]
    data = request.get_json()

    with conectar() as conn:
        conn.execute("""
            INSERT INTO status_agendamento (nome, cor, empresa)
            VALUES (?, ?, ?)
        """, (data["nome"], data["cor"], empresa))
        conn.commit()

    return {"ok": True}

@app.route("/api/status/<int:id>", methods=["PUT"])
@login_required
def editar_status(id):
    empresa = session["empresa"]
    data = request.get_json()

    with conectar() as conn:
        conn.execute("""
            UPDATE status_agendamento
            SET nome = ?, cor = ?, ativo = ?
            WHERE id = ? AND empresa = ?
        """, (
            data["nome"],
            data["cor"],
            data["ativo"],
            id,
            empresa
        ))
        conn.commit()

    return {"ok": True}


@app.route("/api/status/<int:id>", methods=["DELETE"])
@login_required
def excluir_status(id):
    empresa = session["empresa"]

    with conectar() as conn:
        usado = conn.execute("""
            SELECT 1 FROM agendamentos
            WHERE status = (
                SELECT nome FROM status_agendamento WHERE id = ?
            )
            AND empresa = ?
        """, (id, empresa)).fetchone()

        if usado:
            return {"erro": "Status em uso"}, 400

        conn.execute("""
            DELETE FROM status_agendamento
            WHERE id = ? AND empresa = ?
        """, (id, empresa))
        conn.commit()

    return {"ok": True}


# =========================
# TABELAS
# =========================
with conectar() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            telefone TEXT NOT NULL,
            data_nascimento TEXT,
            endereco TEXT,
            foto TEXT,
            ativo INTEGER DEFAULT 1,
            empresa TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS empresa_dados (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa TEXT NOT NULL UNIQUE,

            razao_social TEXT NOT NULL,
            nome_fantasia TEXT NOT NULL,
            cnpj_cpf TEXT,

            telefone TEXT NOT NULL,
            email TEXT NOT NULL,

            endereco TEXT NOT NULL,
            numero TEXT NOT NULL,
            bairro TEXT NOT NULL,
            cidade TEXT NOT NULL,
            estado TEXT NOT NULL,
            cep TEXT NOT NULL,

            logo TEXT,
            atualizado_em TEXT DEFAULT (datetime('now'))
        )
    """)


    conn.execute("""
        CREATE TABLE IF NOT EXISTS notificacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo TEXT NOT NULL,
            ativa INTEGER DEFAULT 1,
            mensagem TEXT NOT NULL,
            canal TEXT DEFAULT 'WHATSAPP',
            horas_antes INTEGER DEFAULT NULL,
            empresa TEXT NOT NULL,
            criado_em TEXT DEFAULT (datetime('now')),
            atualizado_em TEXT,

            UNIQUE (tipo, empresa)
        )
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS empresa_dados (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        empresa TEXT NOT NULL UNIQUE,

        razao_social TEXT NOT NULL,
        nome_fantasia TEXT NOT NULL,
        cnpj_cpf TEXT,

        telefone TEXT NOT NULL,
        email TEXT NOT NULL,

        endereco TEXT NOT NULL,
        numero TEXT NOT NULL,
        bairro TEXT NOT NULL,
        cidade TEXT NOT NULL,
        estado TEXT NOT NULL,
        cep TEXT NOT NULL,

        logo TEXT,
        atualizado_em TEXT DEFAULT (datetime('now'))
        )
    """)



    conn.execute("""
    CREATE TABLE IF NOT EXISTS status_agendamento (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        cor TEXT DEFAULT '#917430',
        ativo INTEGER DEFAULT 1,
        empresa TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS servicos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            valor REAL NOT NULL,
            duracao TEXT NOT NULL,
            categoria_id INTEGER,
            comissao_tipo TEXT,
            comissao_valor REAL,
            empresa TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS profissionais (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            funcao TEXT NOT NULL,
            foto TEXT,
            empresa TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS comissoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            profissional_id INTEGER NOT NULL,
            servico_id INTEGER NOT NULL,
            tipo TEXT NOT NULL, -- PERCENTUAL | VALOR
            valor REAL NOT NULL,
            empresa TEXT NOT NULL,
            criado_em TEXT DEFAULT (datetime('now')),
            UNIQUE (profissional_id, servico_id, empresa)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS agendamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            servico_id INTEGER NOT NULL,
            profissional_id INTEGER NOT NULL,
            data TEXT NOT NULL,
            hora_inicio TEXT NOT NULL,
            hora_fim TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'AGENDADO',
            checkin_status TEXT,
            checkin_at TEXT,
            checkin_expira_em TEXT,
            empresa TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS agendamento_servicos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agendamento_id INTEGER NOT NULL,
            servico_id INTEGER NOT NULL,
            empresa TEXT NOT NULL,
            UNIQUE (agendamento_id, servico_id, empresa)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS horarios_funcionamento (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa TEXT NOT NULL,
            dia_semana INTEGER NOT NULL, -- 0=Domingo ... 6=Sábado
            hora_inicio TEXT NOT NULL,   -- "08:00"
            hora_fim TEXT NOT NULL,      -- "18:00"
            fechado INTEGER DEFAULT 0    -- 0 aberto | 1 fechado
        )
    """)


    conn.execute("""
        CREATE TABLE IF NOT EXISTS horarios_intervalos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa TEXT NOT NULL,
            dia_semana INTEGER NOT NULL,
            inicio TEXT NOT NULL, -- "12:00"
            fim TEXT NOT NULL     -- "13:00"
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS agenda_configuracoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empresa TEXT NOT NULL UNIQUE,
            intervalo_minutos INTEGER NOT NULL DEFAULT 15
        )
    """)





    conn.execute("""
        CREATE TABLE IF NOT EXISTS checkout (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agendamento_id INTEGER NOT NULL,
            valor REAL NOT NULL,
            forma_pagamento TEXT NOT NULL,
            parcelas INTEGER NOT NULL DEFAULT 1,
            observacao TEXT,
            data_pagamento TEXT NOT NULL DEFAULT (datetime('now')),
            empresa TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS despesas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            descricao TEXT NOT NULL,
            categoria TEXT,
            valor REAL NOT NULL,
            forma_pagamento TEXT,
            data TEXT NOT NULL,
            empresa TEXT NOT NULL,
            criado_em TEXT DEFAULT (datetime('now'))
        )
    """)

# =========================
#CALENDÁRIO (AJUSTADO)
# =========================
@app.route("/eventos")
@login_required
def eventos():
    empresa = session["empresa"]
    profissional_id = request.args.get("profissional_id")
    status = request.args.get("status")

    query = """
        SELECT 
            a.id,
            a.data,
            a.hora_inicio,
            a.hora_fim,
            a.status,
            a.checkin_status,
            a.checkin_at,
            a.checkin_expira_em,
            c.id AS cliente_id,
            c.nome AS cliente,
            COALESCE(GROUP_CONCAT(COALESCE(s.nome, s_legado.nome), ' + '), '') AS servicos,
            COALESCE(SUM(COALESCE(s.valor, s_legado.valor, 0)), 0) AS valor_total
        FROM agendamentos a
        JOIN clientes c ON c.id = a.cliente_id
        LEFT JOIN agendamento_servicos ags
            ON ags.agendamento_id = a.id
            AND ags.empresa = a.empresa
        LEFT JOIN servicos s ON s.id = ags.servico_id
        LEFT JOIN servicos s_legado ON s_legado.id = a.servico_id
        WHERE a.empresa = ?
    """
    params = [empresa]

    if profissional_id:
        query += " AND a.profissional_id = ?"
        params.append(profissional_id)

    if status:
        query += " AND a.status = ?"
        params.append(status)

    query += " GROUP BY a.id"

    with conectar() as conn:
        atualizar_checkins_expirados(conn, empresa)
        rows = conn.execute(query, params).fetchall()

    eventos = []
    for r in rows:
        status_raw = (r["status"] or "").strip()
        status_norm = status_raw.upper()
        atendido = ("ATEND" in status_norm) or ("CONCL" in status_norm) or ("FINALIZ" in status_norm)
        checkin_status = None if atendido else r["checkin_status"]
        checkin_at = None if atendido else r["checkin_at"]
        checkin_expira_em = None if atendido else r["checkin_expira_em"]
        eventos.append({
            "id": r["id"],
            "title": f"{r['servicos']} - {r['cliente']}",
            "start": f"{r['data']}T{r['hora_inicio']}",
            "end": f"{r['data']}T{r['hora_fim']}",
            "extendedProps": {
                "cliente": r["cliente"],
                "cliente_id": r["cliente_id"],
                "servico": r["servicos"],
                "status": r["status"],
                "checkin_status": checkin_status,
                "checkin_at": checkin_at,
                "checkin_expira_em": checkin_expira_em,
                "valor_total": float(r["valor_total"] or 0)
            }
        })

    return jsonify(eventos)



# =========================

@app.route("/api/notificacoes")
@login_required
def listar_notificacoes():
    empresa = session["empresa"]

    with conectar() as conn:
        rows = conn.execute("""
            SELECT * FROM notificacoes
            WHERE empresa = ?
        """, (empresa,)).fetchall()

    return {"notificacoes": [dict(r) for r in rows]}


@app.route("/api/notificacoes", methods=["POST"])
@login_required
def salvar_notificacao():
    try:
        empresa = session["empresa"]
        data = request.get_json()

        with conectar() as conn:
            conn.execute("""
                INSERT INTO notificacoes (tipo, mensagem, ativa, horas_antes, empresa)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(tipo, empresa)
                DO UPDATE SET
                    mensagem = excluded.mensagem,
                    ativa = excluded.ativa,
                    horas_antes = excluded.horas_antes,
                    atualizado_em = CURRENT_TIMESTAMP
            """, (
                data["tipo"],
                data["mensagem"],
                data["ativa"],
                data.get("horas_antes"),
                empresa
            ))
            conn.commit()

        return jsonify({"ok": True})
    except Exception as e:
        print(f"Erro ao salvar: {str(e)}") # Isso aparece no terminal do seu VS Code
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/notificacoes/<tipo>")
@login_required
def obter_notificacao(tipo):
    empresa = session["empresa"]

    with conectar() as conn:
        notif = conn.execute("""
            SELECT * FROM notificacoes
            WHERE tipo = ? AND empresa = ? AND ativa = 1
        """, (tipo.upper(), empresa)).fetchone()

    if not notif:
        return {"erro": "Notifica��o n�o encontrada"}, 404

    return jsonify({k: notif[k] for k in notif.keys()})



def _parse_data_nascimento(valor):
    txt = (valor or "").strip()
    if not txt:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            dt = datetime.strptime(txt, fmt)
            return dt.month, dt.day
        except Exception:
            continue
    return None


def _grupo_tempo_notificacao(ts):
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", ""))
    except Exception:
        dt = datetime.now()
    hoje = date.today()
    d = dt.date()
    if d == hoje:
        return "Hoje"
    if d == (hoje - timedelta(days=1)):
        return "Ontem"
    if d >= (hoje - timedelta(days=7)):
        return "Esta semana"
    return "Mais antigas"


def _sintetizar_notificacoes_centro(empresa, usuario_id):
    hoje = date.today()
    agora_iso = datetime.now().isoformat(timespec="seconds")
    notificacoes = []

    with conectar() as conn:
        retornos = conn.execute("""
            SELECT ra.id, ra.cliente_id, ra.status, ra.data_retorno, ra.atualizado_em, c.nome AS cliente
            FROM retorno_alertas ra
            JOIN clientes c ON c.id = ra.cliente_id
            WHERE ra.empresa = ?
              AND ra.status IN ('AGUARDANDO','AGUARDANDO_RESPOSTA','NAO_RESPONDEU','REAGENDADO','CONCLUIDO','MENSAGEM_ENVIADA','FALTOU')
            ORDER BY COALESCE(ra.atualizado_em, ra.criado_em, datetime('now')) DESC
            LIMIT 120
        """, (empresa,)).fetchall()

        for r in retornos:
            status = (r["status"] or "").upper()
            data_txt = (r["data_retorno"] or "").strip()
            dt_retorno = None
            if data_txt:
                try:
                    dt_retorno = datetime.strptime(data_txt[:10], "%Y-%m-%d").date()
                except Exception:
                    dt_retorno = None

            priority = "low"
            ntype = "system"
            category = "system"
            title = "Atualizacao de cliente"
            message = f"{r['cliente'] or 'Cliente'} teve atualizacao no CRM."
            action_url = "/crm"

            if status in ("AGUARDANDO", "AGUARDANDO_RESPOSTA", "NAO_RESPONDEU", "REAGENDADO"):
                ntype = "return_alert"
                category = "clientes"
                if dt_retorno and dt_retorno < hoje:
                    days = (hoje - dt_retorno).days
                    priority = "high"
                    title = "Cliente com retorno vencido"
                    message = f"{r['cliente']} deveria retornar ha {days} dia(s)."
                elif dt_retorno == hoje:
                    priority = "medium"
                    title = "Retorno previsto para hoje"
                    message = f"{r['cliente']} possui retorno programado para hoje."
                else:
                    priority = "medium"
                    title = "Cliente aguardando resposta"
                    message = f"{r['cliente']} esta no fluxo de retorno."
            elif status in ("CONCLUIDO", "MENSAGEM_ENVIADA"):
                ntype = "return_alert"
                category = "clientes"
                priority = "low"
                title = "Mensagem enviada ao cliente"
                message = f"{r['cliente']} recebeu contato de retorno."
            elif status == "FALTOU":
                ntype = "return_alert"
                category = "clientes"
                priority = "medium"
                title = "Cliente faltante"
                message = f"{r['cliente']} esta na coluna de faltantes."

            source_key = f"retorno:{r['id']}:{status}"
            created_at = r["atualizado_em"] or agora_iso
            content = f"{title}\n\n{message}"
            notificacoes.append({
                "source_key": source_key,
                "type": ntype,
                "category": category,
                "priority": priority,
                "title": title,
                "message": message,
                "content": content,
                "action_url": action_url,
                "related_id": r["cliente_id"],
                "related_type": "cliente",
                "created_at": created_at,
                "expires_at": None,
            })

        clientes = conn.execute("""
            SELECT id, nome, data_nascimento
            FROM clientes
            WHERE empresa = ?
              AND data_nascimento IS NOT NULL
              AND TRIM(data_nascimento) <> ''
        """, (empresa,)).fetchall()

        aniversariantes = []
        for c in clientes:
            md = _parse_data_nascimento(c["data_nascimento"])
            if md and md == (hoje.month, hoje.day):
                aniversariantes.append(c["nome"])

        if aniversariantes:
            names = ", ".join(aniversariantes[:5])
            if len(aniversariantes) > 5:
                names += "..."
            title = f"{len(aniversariantes)} cliente(s) fazem aniversario hoje"
            message = names
            notificacoes.append({
                "source_key": f"birthday:{empresa}:{hoje.isoformat()}",
                "type": "birthday",
                "category": "clientes",
                "priority": "medium",
                "title": title,
                "message": message,
                "content": f"{title}\n\n{message}",
                "action_url": "/init",
                "related_id": None,
                "related_type": "cliente",
                "created_at": agora_iso,
                "expires_at": None,
            })

        atendimentos_hoje = conn.execute("""
            SELECT COUNT(*) AS total
            FROM agendamentos
            WHERE empresa = ?
              AND data = ?
              AND status = 'ATENDIDO'
        """, (empresa, hoje.strftime("%Y-%m-%d"))).fetchone()
        total_atend = int(atendimentos_hoje["total"] if atendimentos_hoje else 0)
        if total_atend == 0:
            notificacoes.append({
                "source_key": f"usage:{empresa}:{hoje.isoformat()}",
                "type": "usage_alert",
                "category": "sistema",
                "priority": "medium",
                "title": "Nenhum atendimento registrado hoje",
                "message": "Registre os atendimentos para manter o sistema atualizado.",
                "content": "Nenhum atendimento foi registrado hoje.\n\nUse a agenda para atualizar os atendimentos.",
                "action_url": "/agenda",
                "related_id": None,
                "related_type": "agendamento",
                "created_at": agora_iso,
                "expires_at": None,
            })

        checkouts_pendentes = conn.execute("""
            SELECT
                a.id AS agendamento_id,
                COALESCE(NULLIF(TRIM(c.nome), ''), 'Cliente') AS cliente,
                COALESCE(NULLIF(TRIM(p.nome), ''), 'Sem profissional') AS profissional,
                a.data,
                COALESCE(NULLIF(TRIM(a.hora_fim), ''), NULLIF(TRIM(a.hora_inicio), '')) AS hora_base
            FROM agendamentos a
            LEFT JOIN clientes c ON c.id = a.cliente_id AND c.empresa = a.empresa
            LEFT JOIN profissionais p ON p.id = a.profissional_id AND p.empresa = a.empresa
            WHERE a.empresa = ?
              AND UPPER(TRIM(COALESCE(a.status, ''))) LIKE '%ATEND%'
              AND datetime(
                    COALESCE(NULLIF(TRIM(a.data), ''), date('now')) || ' ' ||
                    COALESCE(NULLIF(TRIM(a.hora_fim), ''), NULLIF(TRIM(a.hora_inicio), ''), '00:00')
                  ) <= datetime('now', '-2 hours')
              AND NOT EXISTS (
                    SELECT 1
                    FROM checkout ch
                    WHERE ch.empresa = a.empresa
                      AND ch.agendamento_id = a.id
                )
            ORDER BY a.data ASC, hora_base ASC
            LIMIT 80
        """, (empresa,)).fetchall()

        for pendente in checkouts_pendentes:
            data_txt = (pendente["data"] or "").strip()
            hora_txt = (pendente["hora_base"] or "").strip()
            quando = ""
            if data_txt:
                try:
                    d = datetime.strptime(data_txt[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
                except Exception:
                    d = data_txt
                quando = d
            if hora_txt:
                quando = f"{quando} as {hora_txt}" if quando else hora_txt

            title = "Checkout pendente ha mais de 2 horas"
            if quando:
                message = f"{pendente['cliente']} (profissional: {pendente['profissional']}) foi atendido em {quando} e ainda nao teve checkout."
            else:
                message = f"{pendente['cliente']} (profissional: {pendente['profissional']}) foi atendido e ainda nao teve checkout ha mais de 2 horas."

            notificacoes.append({
                "source_key": f"checkout_pendente:{empresa}:{pendente['agendamento_id']}",
                "type": "payment_alert",
                "category": "financeiro",
                "priority": "high",
                "title": title,
                "message": message,
                "content": f"{title}\n\n{message}",
                "action_url": "/checkout",
                "related_id": pendente["agendamento_id"],
                "related_type": "agendamento",
                "created_at": agora_iso,
                "expires_at": None,
            })

    status_trial = obter_status_trial_usuario(usuario_id, empresa) or {}
    if status_trial.get("trial"):
        dias_restantes = status_trial.get("dias_restantes")
        if dias_restantes is not None and dias_restantes <= 3:
            priority = "high" if int(dias_restantes) <= 1 else "medium"
            title = f"Seu teste termina em {max(0, int(dias_restantes))} dia(s)"
            message = "Garanta a continuidade do acesso assinando agora."
            notificacoes.append({
                "source_key": f"trial:{empresa}:{usuario_id}:{dias_restantes}",
                "type": "payment_alert",
                "category": "financeiro",
                "priority": priority,
                "title": title,
                "message": message,
                "content": f"{title}\n\n{message}",
                "action_url": "/checkout",
                "related_id": usuario_id,
                "related_type": "usuario",
                "created_at": agora_iso,
                "expires_at": None,
            })

    semana = hoje.isocalendar()
    title = "Resumo semanal disponivel"
    message = "Seu resumo de desempenho desta semana ja pode ser visualizado."
    notificacoes.append({
        "source_key": f"weekly:{empresa}:{semana.year}:{semana.week}",
        "type": "weekly_report",
        "category": "relatorio",
        "priority": "low",
        "title": title,
        "message": message,
        "content": f"{title}\n\n{message}",
        "action_url": "/relatorios",
        "related_id": None,
        "related_type": "relatorio",
        "created_at": agora_iso,
        "expires_at": None,
    })

    # Aos domingos, gera um resumo da agenda da proxima semana por profissional.
    if hoje.weekday() == 6:
        inicio_semana = hoje + timedelta(days=1)
        fim_semana = inicio_semana + timedelta(days=6)
        inicio_txt = inicio_semana.strftime("%Y-%m-%d")
        fim_txt = fim_semana.strftime("%Y-%m-%d")

        with conectar() as conn:
            por_profissional = conn.execute("""
                SELECT
                    COALESCE(NULLIF(TRIM(p.nome), ''), 'Sem profissional') AS profissional,
                    COUNT(*) AS total
                FROM agendamentos a
                LEFT JOIN profissionais p
                  ON p.id = a.profissional_id
                 AND p.empresa = a.empresa
                WHERE a.empresa = ?
                  AND date(a.data) BETWEEN date(?) AND date(?)
                  AND UPPER(COALESCE(a.status, '')) NOT IN ('CANCELADO', 'CANCELADA')
                GROUP BY COALESCE(NULLIF(TRIM(p.nome), ''), 'Sem profissional')
                ORDER BY total DESC, profissional ASC
            """, (empresa, inicio_txt, fim_txt)).fetchall()

        total_semana = sum(int(r["total"]) for r in por_profissional)
        faixa_semana = f"{inicio_semana.strftime('%d/%m')} a {fim_semana.strftime('%d/%m')}"

        if por_profissional:
            resumo_curto = ", ".join([f"{r['profissional']}: {int(r['total'])}" for r in por_profissional[:4]])
            if len(por_profissional) > 4:
                resumo_curto += ", ..."
            linhas = [f"- {r['profissional']}: {int(r['total'])} agendamento(s)" for r in por_profissional]
            conteudo = (
                f"Agenda da semana ({faixa_semana})\n\n"
                f"Total: {total_semana} agendamento(s)\n\n"
                "Por profissional:\n"
                + "\n".join(linhas)
            )
            msg = f"Semana {faixa_semana}: {resumo_curto}"
        else:
            conteudo = (
                f"Agenda da semana ({faixa_semana})\n\n"
                "Nao ha agendamentos cadastrados para a proxima semana."
            )
            msg = f"Semana {faixa_semana}: sem agendamentos cadastrados."

        notificacoes.append({
            "source_key": f"weekly_by_professional:{empresa}:{inicio_txt}:{fim_txt}",
            "type": "weekly_report",
            "category": "relatorio",
            "priority": "medium",
            "title": "Agenda da semana por profissional",
            "message": msg,
            "content": conteudo,
            "action_url": "/agenda",
            "related_id": None,
            "related_type": "agendamento",
            "created_at": agora_iso,
            "expires_at": None,
        })

    return notificacoes


def _sincronizar_notificacoes_centro(empresa, usuario_id):
    candidatos = _sintetizar_notificacoes_centro(empresa, usuario_id)
    source_keys = [n.get("source_key") for n in candidatos if n.get("source_key")]
    with conectar() as conn:
        for n in candidatos:
            conn.execute("""
                INSERT OR IGNORE INTO notifications (
                    user_id, company_id, type, category, priority,
                    title, message, content, action_url,
                    related_id, related_type,
                    is_read, is_archived, is_deleted,
                    created_at, expires_at, source_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?, ?)
            """, (
                usuario_id,
                empresa,
                n["type"],
                n["category"],
                n["priority"],
                n["title"],
                n["message"],
                n["content"],
                n["action_url"],
                n["related_id"],
                n["related_type"],
                n["created_at"],
                n["expires_at"],
                n["source_key"],
            ))
            conn.execute("""
                UPDATE notifications
                SET type = ?, category = ?, priority = ?, title = ?,
                    message = ?, content = ?, action_url = ?,
                    related_id = ?, related_type = ?, expires_at = ?
                WHERE user_id = ? AND company_id = ? AND source_key = ?
            """, (
                n["type"],
                n["category"],
                n["priority"],
                n["title"],
                n["message"],
                n["content"],
                n["action_url"],
                n["related_id"],
                n["related_type"],
                n["expires_at"],
                usuario_id,
                empresa,
                n["source_key"],
            ))

        # Remove notificacoes sintetizadas que nao fazem mais sentido (ex: checkout pendente resolvido).
        dynamic_prefixes = (
            "retorno:",
            "birthday:",
            "usage:",
            "checkout_pendente:",
            "trial:",
            "weekly:",
            "weekly_by_professional:",
        )
        prefix_filters = " OR ".join(["source_key LIKE ?"] * len(dynamic_prefixes))
        prefix_params = [f"{p}%" for p in dynamic_prefixes]

        if source_keys:
            placeholders = ",".join(["?"] * len(source_keys))
            conn.execute(f"""
                UPDATE notifications
                SET is_deleted = 1,
                    deleted_at = COALESCE(deleted_at, datetime('now'))
                WHERE company_id = ?
                  AND user_id = ?
                  AND is_deleted = 0
                  AND ({prefix_filters})
                  AND source_key NOT IN ({placeholders})
            """, [empresa, usuario_id, *prefix_params, *source_keys])
        else:
            conn.execute(f"""
                UPDATE notifications
                SET is_deleted = 1,
                    deleted_at = COALESCE(deleted_at, datetime('now'))
                WHERE company_id = ?
                  AND user_id = ?
                  AND is_deleted = 0
                  AND ({prefix_filters})
            """, [empresa, usuario_id, *prefix_params])

        conn.execute("""
            UPDATE notifications
            SET is_deleted = 1,
                deleted_at = COALESCE(deleted_at, datetime('now'))
            WHERE company_id = ?
              AND user_id = ?
              AND is_deleted = 0
              AND datetime(created_at) <= datetime('now', '-90 day')
        """, (empresa, usuario_id))
        conn.commit()


def _listar_notificacoes_centro_db(empresa, usuario_id, box="inbox", priority="", category="", q="", page=1, page_size=30):
    filtros = ["company_id = ?", "user_id = ?", "is_deleted = 0", "(expires_at IS NULL OR date(expires_at) >= date('now'))"]
    params = [empresa, usuario_id]

    box_norm = (box or "inbox").strip().lower()
    if box_norm == "archived":
        filtros.append("is_archived = 1")
    elif box_norm == "unread":
        filtros.append("is_archived = 0")
        filtros.append("is_read = 0")
    else:
        filtros.append("is_archived = 0")

    if priority:
        p = priority.strip().lower()
        if p in {"high", "medium", "low"}:
            filtros.append("priority = ?")
            params.append(p)

    if category:
        c = category.strip().lower()
        filtros.append("lower(category) = ?")
        params.append(c)

    if q:
        like = f"%{q.strip()}%"
        filtros.append("(title LIKE ? OR message LIKE ? OR content LIKE ?)")
        params.extend([like, like, like])

    where = " AND ".join(filtros)
    page = max(1, int(page or 1))
    page_size = max(1, min(100, int(page_size or 30)))
    offset = (page - 1) * page_size

    with conectar() as conn:
        total_row = conn.execute(f"SELECT COUNT(*) AS total FROM notifications WHERE {where}", params).fetchone()
        total = int(total_row["total"] if total_row else 0)

        rows = conn.execute(f"""
            SELECT *
            FROM notifications
            WHERE {where}
            ORDER BY
              CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
              datetime(created_at) DESC,
              id DESC
            LIMIT ? OFFSET ?
        """, [*params, page_size, offset]).fetchall()

        unread_row = conn.execute("""
            SELECT COUNT(*) AS total
            FROM notifications
            WHERE company_id = ?
              AND user_id = ?
              AND is_deleted = 0
              AND is_archived = 0
              AND is_read = 0
              AND (expires_at IS NULL OR date(expires_at) >= date('now'))
        """, (empresa, usuario_id)).fetchone()
        unread_count = int(unread_row["total"] if unread_row else 0)

    items = []
    for r in rows:
        item = dict(r)
        item["grupo_tempo"] = _grupo_tempo_notificacao(item.get("created_at"))
        item["lida"] = bool(item.get("is_read"))
        items.append(item)

    pages = (total + page_size - 1) // page_size if total > 0 else 1
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "nao_lidas": unread_count,
    }


@app.route("/api/notificacoes_centro")
@login_required
def listar_notificacoes_centro():
    empresa = session["empresa"]
    usuario_id = session["usuario_id"]
    _sincronizar_notificacoes_centro(empresa, usuario_id)
    payload = _listar_notificacoes_centro_db(empresa, usuario_id, box="inbox", page=1, page_size=15)
    return {"notificacoes": payload["items"], "nao_lidas": payload["nao_lidas"]}


@app.route("/api/notificacoes_centro/ultima")
@login_required
def obter_ultima_notificacao_centro():
    if not session.get("show_daily_notification_card"):
        return {"show": False}

    empresa = session["empresa"]
    usuario_id = session["usuario_id"]
    _sincronizar_notificacoes_centro(empresa, usuario_id)

    item = None
    try:
        with conectar() as conn:
            row = conn.execute("""
                SELECT *
                FROM notifications
                WHERE company_id = ?
                  AND user_id = ?
                  AND is_deleted = 0
                  AND is_archived = 0
                  AND (expires_at IS NULL OR date(expires_at) >= date('now'))
                ORDER BY
                  CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
                  datetime(created_at) DESC,
                  id DESC
                LIMIT 1
            """, (empresa, usuario_id)).fetchone()
        if row:
            item = dict(row)
            item["grupo_tempo"] = _grupo_tempo_notificacao(item.get("created_at"))
            item["lida"] = bool(item.get("is_read"))
    except Exception:
        item = None

    session["show_daily_notification_card"] = False
    _marcar_notificacao_card_exibida_hoje(usuario_id, empresa)

    if not item:
        return {"show": False}

    return {"show": True, "notificacao": item}


@app.route("/api/notificacoes_centro/list")
@login_required
def listar_notificacoes_centro_lista():
    empresa = session["empresa"]
    usuario_id = session["usuario_id"]
    _sincronizar_notificacoes_centro(empresa, usuario_id)

    box = request.args.get("box", "inbox")
    priority = request.args.get("priority", "")
    category = request.args.get("category", "")
    q = (request.args.get("q") or "").strip()
    page = request.args.get("page", 1)
    page_size = request.args.get("page_size", 30)

    payload = _listar_notificacoes_centro_db(empresa, usuario_id, box=box, priority=priority, category=category, q=q, page=page, page_size=page_size)
    return payload


@app.route("/api/notificacoes_centro/<int:notif_id>")
@login_required
def obter_notificacao_centro(notif_id):
    empresa = session["empresa"]
    usuario_id = session["usuario_id"]
    with conectar() as conn:
        row = conn.execute("""
            SELECT *
            FROM notifications
            WHERE id = ? AND company_id = ? AND user_id = ? AND is_deleted = 0
        """, (notif_id, empresa, usuario_id)).fetchone()
    if not row:
        return {"erro": "Notificacao nao encontrada"}, 404
    item = dict(row)
    item["grupo_tempo"] = _grupo_tempo_notificacao(item.get("created_at"))
    item["lida"] = bool(item.get("is_read"))
    return item


@app.route("/api/notificacoes_centro/lidas", methods=["POST"])
@login_required
def marcar_notificacoes_lidas():
    empresa = session["empresa"]
    usuario_id = session["usuario_id"]
    data = request.get_json() or {}
    ids = data.get("ids") or []
    keys = data.get("keys") or []
    todas = bool(data.get("todas"))

    with conectar() as conn:
        if todas:
            conn.execute("""
                UPDATE notifications
                SET is_read = 1,
                    read_at = COALESCE(read_at, datetime('now'))
                WHERE company_id = ?
                  AND user_id = ?
                  AND is_deleted = 0
                  AND is_archived = 0
            """, (empresa, usuario_id))
        else:
            ids = [int(x) for x in ids if str(x).isdigit()]
            if ids:
                placeholders = ",".join(["?"] * len(ids))
                conn.execute(f"""
                    UPDATE notifications
                    SET is_read = 1,
                        read_at = COALESCE(read_at, datetime('now'))
                    WHERE company_id = ?
                      AND user_id = ?
                      AND id IN ({placeholders})
                """, [empresa, usuario_id, *ids])
            keys = [str(k).strip() for k in keys if str(k).strip()]
            if keys:
                placeholders = ",".join(["?"] * len(keys))
                conn.execute(f"""
                    UPDATE notifications
                    SET is_read = 1,
                        read_at = COALESCE(read_at, datetime('now'))
                    WHERE company_id = ?
                      AND user_id = ?
                      AND source_key IN ({placeholders})
                """, [empresa, usuario_id, *keys])
        conn.commit()

    return {"ok": True}


@app.route("/api/notificacoes_centro/<int:notif_id>/read", methods=["POST"])
@login_required
def marcar_notificacao_lida(notif_id):
    empresa = session["empresa"]
    usuario_id = session["usuario_id"]
    with conectar() as conn:
        conn.execute("""
            UPDATE notifications
            SET is_read = 1,
                read_at = COALESCE(read_at, datetime('now'))
            WHERE id = ? AND company_id = ? AND user_id = ?
        """, (notif_id, empresa, usuario_id))
        conn.commit()
    return {"ok": True}


@app.route("/api/notificacoes_centro/<int:notif_id>/archive", methods=["POST"])
@login_required
def arquivar_notificacao(notif_id):
    empresa = session["empresa"]
    usuario_id = session["usuario_id"]
    with conectar() as conn:
        conn.execute("""
            UPDATE notifications
            SET is_archived = 1,
                archived_at = COALESCE(archived_at, datetime('now'))
            WHERE id = ? AND company_id = ? AND user_id = ?
        """, (notif_id, empresa, usuario_id))
        conn.commit()
    return {"ok": True}


@app.route("/api/notificacoes_centro/<int:notif_id>", methods=["DELETE"])
@login_required
def excluir_notificacao(notif_id):
    empresa = session["empresa"]
    usuario_id = session["usuario_id"]
    with conectar() as conn:
        conn.execute("""
            UPDATE notifications
            SET is_deleted = 1,
                deleted_at = datetime('now')
            WHERE id = ? AND company_id = ? AND user_id = ?
        """, (notif_id, empresa, usuario_id))
        conn.commit()
    return {"ok": True}


@app.route("/notificacoes")
@login_required
@permissao_pagina_required("central_notificacoes")
def notificacoes_centro_page():
    return render_template("notificacoes_centro.html")


@app.route("/api/header/search")
@login_required
def api_header_search():
    empresa = session["empresa"]
    usuario_id = session["usuario_id"]
    q = (request.args.get("q") or "").strip()
    if not q:
        return {"sections": []}

    try:
        limite = int((request.args.get("limit") or "5").strip())
    except Exception:
        limite = 5
    limite = max(1, min(limite, 8))

    like = f"%{q}%"
    q_norm = remover_acentos(q).lower()
    permissoes = obter_permissoes_usuario(usuario_id)
    sections = []

    paginas_catalogo = [
        {
            "title": "Agenda",
            "subtitle": "Calendario, horarios e agendamentos",
            "keywords": "agenda calendario horarios agendamento compromissos",
            "icon": "fa-calendar-days",
            "url": url_for("agenda"),
        },
        {
            "title": "Central de notificacoes",
            "subtitle": "Inbox de alertas e avisos do sistema",
            "keywords": "notificacoes inbox alertas avisos lembretes",
            "icon": "fa-bell",
            "url": url_for("notificacoes_centro_page"),
        },
        {
            "title": "Clientes",
            "subtitle": "Ficha, historico e aniversariantes",
            "keywords": "clientes cadastro ficha telefone aniversariantes",
            "icon": "fa-user-group",
            "url": url_for("clientes"),
        },
        {
            "title": "CRM",
            "subtitle": "Retorno, recorrencia e reativacao",
            "keywords": "crm retorno recorrencia reativacao alerta",
            "icon": "fa-users",
            "url": url_for("crm"),
        },
        {
            "title": "Checkout",
            "subtitle": "Pagamentos e finalizacao de atendimento",
            "keywords": "checkout pagamento caixa atendimento",
            "icon": "fa-cash-register",
            "url": url_for("checkout"),
        },
        {
            "title": "Relatorios",
            "subtitle": "Resumo financeiro e desempenho",
            "keywords": "relatorios resumo financeiro faturamento desempenho",
            "icon": "fa-chart-line",
            "url": url_for("relatorios"),
        },
        {
            "title": "Dashboard",
            "subtitle": "Indicadores de crescimento",
            "keywords": "dashboard indicadores crescimento metricas",
            "icon": "fa-chart-pie",
            "url": url_for("dashboard"),
        },
        {
            "title": "Despesas",
            "subtitle": "Custos, gastos e categorias",
            "keywords": "despesas custos gastos financeiro",
            "icon": "fa-wallet",
            "url": url_for("despesas"),
        },
    ]
    if permissoes.get("configuracoes"):
        paginas_catalogo.append({
            "title": "Configuracoes",
            "subtitle": "Empresa, usuarios, horarios e notificacoes",
            "keywords": "configuracoes empresa usuarios horarios notificacoes",
            "icon": "fa-gear",
            "url": url_for("configuracao"),
        })
    if permissoes.get("servicos"):
        paginas_catalogo.append({
            "title": "Servicos",
            "subtitle": "Catalogo, duracao e valores",
            "keywords": "servicos catalogo duracao valores categorias",
            "icon": "fa-scissors",
            "url": url_for("servicos_meus"),
        })

    paginas = []
    for pagina in paginas_catalogo:
        alvo = remover_acentos(
            " ".join([pagina["title"], pagina["subtitle"], pagina["keywords"]])
        ).lower()
        if q_norm in alvo:
            paginas.append({
                "id": pagina["url"],
                "title": pagina["title"],
                "subtitle": pagina["subtitle"],
                "icon": pagina["icon"],
                "url": pagina["url"],
                "kind": "page",
            })
    if paginas:
        sections.append({"id": "pages", "title": "Atalhos", "items": paginas[:limite]})

    with conectar() as conn:
        clientes = conn.execute("""
            SELECT id, nome, telefone
            FROM clientes
            WHERE empresa = ?
              AND ativo = 1
              AND (nome LIKE ? OR telefone LIKE ?)
            ORDER BY nome
            LIMIT ?
        """, (empresa, like, like, limite)).fetchall()

        if clientes:
            sections.append({
                "id": "clientes",
                "title": "Clientes",
                "items": [
                    {
                        "id": c["id"],
                        "title": c["nome"],
                        "subtitle": c["telefone"] or "Telefone nao informado",
                        "icon": "fa-user",
                        "url": url_for("cliente_perfil", id=c["id"]),
                        "kind": "cliente",
                    }
                    for c in clientes
                ],
            })

        agendamentos = conn.execute("""
            SELECT
                a.id,
                a.data,
                a.hora_inicio,
                a.status,
                c.nome AS cliente_nome,
                c.telefone AS cliente_telefone,
                COALESCE((
                    SELECT GROUP_CONCAT(s2.nome, ' + ')
                    FROM agendamento_servicos ags2
                    JOIN servicos s2
                      ON s2.id = ags2.servico_id
                     AND s2.empresa = ags2.empresa
                    WHERE ags2.agendamento_id = a.id
                      AND ags2.empresa = a.empresa
                ), '') AS servicos
            FROM agendamentos a
            JOIN clientes c
              ON c.id = a.cliente_id
             AND c.empresa = a.empresa
            WHERE a.empresa = ?
              AND (
                c.nome LIKE ?
                OR c.telefone LIKE ?
                OR EXISTS (
                    SELECT 1
                    FROM agendamento_servicos ags3
                    JOIN servicos s3
                      ON s3.id = ags3.servico_id
                     AND s3.empresa = ags3.empresa
                    WHERE ags3.agendamento_id = a.id
                      AND ags3.empresa = a.empresa
                      AND s3.nome LIKE ?
                )
              )
            ORDER BY
              CASE WHEN date(a.data) >= date('now') THEN 0 ELSE 1 END,
              date(a.data) DESC,
              time(a.hora_inicio) DESC,
              a.id DESC
            LIMIT ?
        """, (empresa, like, like, like, limite)).fetchall()

        if agendamentos:
            sections.append({
                "id": "agendamentos",
                "title": "Agendamentos",
                "items": [
                    {
                        "id": a["id"],
                        "title": a["cliente_nome"],
                        "subtitle": f'{a["data"] or "--"} {str(a["hora_inicio"] or "")[:5]}',
                        "meta": (a["servicos"] or a["status"] or "Agenda"),
                        "icon": "fa-calendar-check",
                        "url": url_for("agenda", agendamento=a["id"]),
                        "kind": "agendamento",
                    }
                    for a in agendamentos
                ],
            })

        if permissoes.get("servicos"):
            servicos = conn.execute("""
                SELECT id, nome, valor, duracao
                FROM servicos
                WHERE empresa = ?
                  AND nome LIKE ?
                ORDER BY nome
                LIMIT ?
            """, (empresa, like, limite)).fetchall()
            if servicos:
                sections.append({
                    "id": "servicos",
                    "title": "Servicos",
                    "items": [
                        {
                            "id": s["id"],
                            "title": s["nome"],
                            "subtitle": f'R$ {float(s["valor"] or 0):.2f} - {int(s["duracao"] or 0)} min',
                            "icon": "fa-scissors",
                            "url": url_for("editar_servico", id=s["id"]),
                            "kind": "servico",
                        }
                        for s in servicos
                    ],
                })

    return {"sections": sections}


@app.route("/api/crm/clientes")
@login_required
def api_crm_clientes():
    empresa = session["empresa"]
    limpar_alertas_expirados(empresa)
    q = (request.args.get("q") or "").strip()
    status = request.args.get("status")
    profissional_id = request.args.get("profissional_id")
    inicio = request.args.get("inicio")
    fim = request.args.get("fim")

    query = """
        SELECT
            c.id AS cliente_id,
            c.nome AS cliente_nome,
            c.telefone AS cliente_telefone,
            c.ativo AS cliente_ativo,
            a.id AS ultimo_agendamento_id,
            a.data AS ultimo_atendimento,
            a.hora_inicio AS ultimo_horario,
            a.status AS ultimo_status,
            a.profissional_id AS ultimo_profissional_id,
            p.nome AS ultimo_profissional,
            COALESCE(GROUP_CONCAT(s.nome, ' + '), '') AS ultimo_servico,
            COALESCE(SUM(s.valor), 0) AS ultimo_valor,
            ra.id AS alerta_id,
            ra.data_retorno AS alerta_data,
            ra.status AS alerta_status,
            ra.observacao AS alerta_observacao,
            ra.servico_texto AS alerta_servico,
            ra.profissional_id AS alerta_profissional_id
        FROM clientes c
        LEFT JOIN agendamentos a ON a.id = (
            SELECT a2.id
            FROM agendamentos a2
            WHERE a2.cliente_id = c.id
              AND a2.empresa = ?
              AND (
                    UPPER(TRIM(a2.status)) LIKE '%ATEND%'
                    OR UPPER(TRIM(a2.status)) LIKE '%FALTOU%'
                  )
            ORDER BY a2.data DESC, a2.hora_inicio DESC
            LIMIT 1
        )
        LEFT JOIN profissionais p ON p.id = a.profissional_id
        LEFT JOIN agendamento_servicos ags
            ON ags.agendamento_id = a.id
            AND ags.empresa = a.empresa
        LEFT JOIN servicos s ON s.id = ags.servico_id
        LEFT JOIN retorno_alertas ra ON ra.id = (
            SELECT ra2.id
            FROM retorno_alertas ra2
            WHERE ra2.cliente_id = c.id
              AND ra2.empresa = ?
              AND UPPER(COALESCE(ra2.status, '')) <> 'ARQUIVADO'
            ORDER BY datetime(COALESCE(NULLIF(ra2.atualizado_em, ''), NULLIF(ra2.criado_em, ''), ra2.data_retorno)) DESC,
                     ra2.id DESC
            LIMIT 1
        )
        WHERE c.empresa = ?
          AND c.id NOT IN (
            SELECT cliente_id FROM crm_excluidos WHERE empresa = ?
          )
    """

    params = [empresa, empresa, empresa, empresa]
    filtros = []

    if q:
        filtros.append("(c.nome LIKE ? OR c.telefone LIKE ?)")
        like = f"%{q}%"
        params.extend([like, like])

    if profissional_id:
        filtros.append("a.profissional_id = ?")
        params.append(profissional_id)

    if inicio and fim:
        filtros.append("a.data BETWEEN ? AND ?")
        params.extend([inicio, fim])

    if status:
        status_lista = [s.strip().upper() for s in status.split(",") if s.strip()]
        status_filtros = []
        for st in status_lista:
            if st == "ATENDIDOS":
                status_filtros.append("""
                    UPPER(TRIM(COALESCE(a.status, ''))) LIKE '%ATEND%'
                    AND (ra.id IS NULL OR ra.status NOT IN (
                        'CONCLUIDO', 'MENSAGEM_ENVIADA',
                        'AGUARDANDO_RESPOSTA', 'REAGENDADO', 'NAO_RESPONDEU',
                        'AGENDADO', 'FALTOU'
                    ))
                """)
            elif st == "FALTANTES":
                status_filtros.append("""
                    (
                        (UPPER(TRIM(COALESCE(a.status, ''))) LIKE '%FALTOU%' AND ra.id IS NULL)
                        OR ra.status = 'FALTOU'
                    )
                """)
            elif st == "CONTATO_REALIZADO":
                status_filtros.append("ra.status IN ('CONCLUIDO', 'MENSAGEM_ENVIADA')")
            elif st == "AGUARDANDO_POSICAO":
                status_filtros.append("ra.status IN ('AGUARDANDO_RESPOSTA', 'REAGENDADO', 'NAO_RESPONDEU')")
            elif st == "AGENDADOS":
                status_filtros.append("ra.status = 'AGENDADO'")
            elif st == "ATIVO":
                status_filtros.append("c.ativo = 1")
            elif st == "INATIVO":
                status_filtros.append("c.ativo = 0")
            elif st == "RETORNO_AGENDADO":
                status_filtros.append("ra.id IS NOT NULL AND ra.data_retorno >= date('now')")
            elif st == "RETORNO_PENDENTE":
                status_filtros.append("ra.id IS NOT NULL AND ra.data_retorno <= date('now') AND ra.status IN ('AGUARDANDO','AGUARDANDO_RESPOSTA','NAO_RESPONDEU')")
            elif st == "RETORNO_HOJE":
                status_filtros.append("ra.id IS NOT NULL AND ra.data_retorno = date('now')")
            elif st == "RETORNO_ATRASADO":
                status_filtros.append("ra.id IS NOT NULL AND ra.data_retorno < date('now') AND ra.status IN ('AGUARDANDO','AGUARDANDO_RESPOSTA','NAO_RESPONDEU')")
            elif st == "RETORNO_CONCLUIDO":
                status_filtros.append("ra.status IN ('CONCLUIDO', 'MENSAGEM_ENVIADA')")
            elif st == "RETORNO_NAO_RESPONDEU":
                status_filtros.append("ra.status = 'NAO_RESPONDEU'")
            elif st == "RETORNO_REAGENDADO":
                status_filtros.append("ra.status = 'REAGENDADO'")

        if status_filtros:
            filtros.append("(" + " OR ".join(status_filtros) + ")")

    if filtros:
        query += " AND " + " AND ".join(filtros)

    query += " GROUP BY c.id"

    with conectar() as conn:
        rows = conn.execute(query, params).fetchall()

    hoje = date.today().strftime("%Y-%m-%d")
    resposta = []
    for r in rows:
        alerta_data = r["alerta_data"]
        alerta_status = r["alerta_status"]
        cliente_status = "ATIVO" if r["cliente_ativo"] == 1 else "INATIVO"
        if cliente_status == "ATIVO" and alerta_data:
            if alerta_status in ("AGUARDANDO", "AGUARDANDO_RESPOSTA", "NAO_RESPONDEU"):
                if alerta_data <= hoje:
                    cliente_status = "RETORNO PENDENTE"
                else:
                    cliente_status = "COM RETORNO AGENDADO"
            elif alerta_status == "REAGENDADO":
                cliente_status = "COM RETORNO AGENDADO"
            elif alerta_status == "AGENDADO":
                cliente_status = "COM RETORNO AGENDADO"

        resposta.append({
            "cliente_id": r["cliente_id"],
            "cliente": r["cliente_nome"],
            "telefone": r["cliente_telefone"],
            "ultimo_atendimento": r["ultimo_atendimento"],
            "ultimo_horario": r["ultimo_horario"],
            "ultimo_status": r["ultimo_status"],
            "ultimo_servico": r["ultimo_servico"],
            "ultimo_profissional": r["ultimo_profissional"],
            "ultimo_profissional_id": r["ultimo_profissional_id"],
            "ultimo_valor": r["ultimo_valor"] or 0,
            "cliente_status": cliente_status,
            "alerta_id": r["alerta_id"],
            "alerta_data": alerta_data,
            "alerta_status": alerta_status,
            "alerta_observacao": r["alerta_observacao"],
            "alerta_servico": r["alerta_servico"] or r["ultimo_servico"],
            "alerta_profissional_id": r["alerta_profissional_id"] or r["ultimo_profissional_id"],
            "is_hoje": bool(alerta_data == hoje),
            "is_atrasado": bool(alerta_data and alerta_data < hoje and alerta_status in ("AGUARDANDO", "AGUARDANDO_RESPOSTA", "NAO_RESPONDEU")),
        })

    return {"clientes": resposta}


@app.route("/api/crm/alertas", methods=["POST"])
@login_required
def criar_alerta_retorno():
    empresa = session["empresa"]
    data = request.get_json() or {}

    cliente_id = data.get("cliente_id")
    data_retorno = (data.get("data_retorno") or "").strip()
    servico_texto = (data.get("servico_texto") or "").strip()
    profissional_id = data.get("profissional_id")
    observacao = (data.get("observacao") or "").strip()

    if not cliente_id or not data_retorno:
        return {"erro": "Cliente e data de retorno são obrigatórios."}, 400

    with conectar() as conn:
        cursor = conn.execute("""
            INSERT INTO retorno_alertas
            (cliente_id, profissional_id, servico_texto, data_retorno, observacao, status, empresa, criado_em, atualizado_em)
            VALUES (?, ?, ?, ?, ?, 'AGUARDANDO', ?, datetime('now'), datetime('now'))
        """, (
            cliente_id,
            profissional_id,
            servico_texto,
            data_retorno,
            observacao,
            empresa
        ))
        conn.commit()

    return {"ok": True, "alerta_id": cursor.lastrowid}


@app.route("/api/crm/alertas/<int:alerta_id>", methods=["PUT"])
@login_required
def atualizar_alerta_retorno(alerta_id):
    empresa = session["empresa"]
    data = request.get_json() or {}

    data_retorno = (data.get("data_retorno") or "").strip()
    servico_texto = (data.get("servico_texto") or "").strip()
    profissional_id = data.get("profissional_id")
    observacao = (data.get("observacao") or "").strip()

    if not data_retorno:
        return {"erro": "Data de retorno é obrigatória."}, 400

    with conectar() as conn:
        conn.execute("""
            UPDATE retorno_alertas
            SET data_retorno = ?, servico_texto = ?, profissional_id = ?,
                observacao = ?, atualizado_em = datetime('now')
            WHERE id = ? AND empresa = ?
        """, (
            data_retorno,
            servico_texto,
            profissional_id,
            observacao,
            alerta_id,
            empresa
        ))
        conn.commit()

    return {"ok": True}


@app.route("/api/crm/alertas/<int:alerta_id>/status", methods=["POST"])
@login_required
def atualizar_status_alerta(alerta_id):
    empresa = session["empresa"]
    data = request.get_json() or {}
    status = (data.get("status") or "").upper()
    data_retorno = (data.get("data_retorno") or "").strip()

    if status not in ("AGUARDANDO", "AGUARDANDO_RESPOSTA", "NAO_RESPONDEU", "CONCLUIDO", "MENSAGEM_ENVIADA", "REAGENDADO", "AGENDADO", "FALTOU", "ARQUIVADO"):
        return {"erro": "Status inválido."}, 400

    with conectar() as conn:
        if data_retorno:
            conn.execute("""
                UPDATE retorno_alertas
                SET status = ?, data_retorno = ?, atualizado_em = datetime('now')
                WHERE id = ? AND empresa = ?
            """, (status, data_retorno, alerta_id, empresa))
        else:
            conn.execute("""
                UPDATE retorno_alertas
                SET status = ?, atualizado_em = datetime('now')
                WHERE id = ? AND empresa = ?
            """, (status, alerta_id, empresa))
        conn.commit()

    return {"ok": True}


@app.route("/api/crm/alertas/<int:alerta_id>/disparar", methods=["POST"])
@login_required
def marcar_alerta_disparado(alerta_id):
    empresa = session["empresa"]
    with conectar() as conn:
        conn.execute("""
            UPDATE retorno_alertas
            SET enviado_em = datetime('now'),
                status = 'AGUARDANDO',
                atualizado_em = datetime('now')
            WHERE id = ? AND empresa = ?
        """, (alerta_id, empresa))
        conn.commit()
    return {"ok": True}


@app.route("/api/crm/alertas/<int:alerta_id>", methods=["DELETE"])
@login_required
def excluir_alerta_retorno(alerta_id):
    empresa = session["empresa"]
    with conectar() as conn:
        conn.execute("""
            DELETE FROM retorno_alertas
            WHERE id = ? AND empresa = ?
        """, (alerta_id, empresa))
        conn.commit()
    return {"ok": True}


@app.route("/api/crm/alertas/pendentes")
@login_required
def listar_alertas_pendentes():
    empresa = session["empresa"]
    limpar_alertas_expirados(empresa)
    with conectar() as conn:
        rows = conn.execute("""
            SELECT ra.id, ra.cliente_id, ra.data_retorno, ra.status, c.nome AS cliente, c.telefone
            FROM retorno_alertas ra
            JOIN clientes c ON c.id = ra.cliente_id
            WHERE ra.empresa = ?
              AND c.id NOT IN (SELECT cliente_id FROM crm_excluidos WHERE empresa = ?)
              AND ra.status IN ('AGUARDANDO','AGUARDANDO_RESPOSTA','NAO_RESPONDEU')
              AND ra.data_retorno <= date('now')
            ORDER BY ra.data_retorno ASC
        """, (empresa, empresa)).fetchall()
    return {"alertas": [dict(r) for r in rows]}


@app.route("/api/crm/alertas/lista")
@login_required
def listar_alertas_crm():
    empresa = session["empresa"]
    limpar_alertas_expirados(empresa)
    q = (request.args.get("q") or "").strip()
    profissional_id = request.args.get("profissional_id")
    inicio = request.args.get("inicio")
    fim = request.args.get("fim")

    filtros = []
    params = [empresa, empresa]

    if q:
        filtros.append("(c.nome LIKE ? OR c.telefone LIKE ?)")
        like = f"%{q}%"
        params.extend([like, like])

    if profissional_id:
        filtros.append("ra.profissional_id = ?")
        params.append(profissional_id)

    if inicio and fim:
        filtros.append("ra.data_retorno BETWEEN ? AND ?")
        params.extend([inicio, fim])

    where = ""
    if filtros:
        where = " AND " + " AND ".join(filtros)

    with conectar() as conn:
        rows = conn.execute(f"""
            SELECT
                ra.id,
                c.id AS cliente_id,
                ra.data_retorno,
                ra.status,
                ra.servico_texto AS servico,
                c.nome AS cliente
            FROM retorno_alertas ra
            JOIN clientes c ON c.id = ra.cliente_id
            WHERE ra.empresa = ?
              AND c.id NOT IN (SELECT cliente_id FROM crm_excluidos WHERE empresa = ?)
              AND ra.status IN (
                    'AGUARDANDO',
                    'AGUARDANDO_RESPOSTA',
                    'NAO_RESPONDEU',
                    'REAGENDADO',
                    'AGENDADO',
                    'CONCLUIDO',
                    'MENSAGEM_ENVIADA',
                    'FALTOU'
                  )
              {where}
            ORDER BY
              datetime(COALESCE(NULLIF(ra.atualizado_em, ''), NULLIF(ra.criado_em, ''), ra.data_retorno)) DESC,
              ra.id DESC
        """, params).fetchall()

    hoje = date.today().strftime("%Y-%m-%d")
    alertas = []
    for r in rows:
        alertas.append({
            "id": r["id"],
            "cliente": r["cliente"],
            "cliente_id": r["cliente_id"],
            "servico": r["servico"],
            "data_retorno": r["data_retorno"],
            "is_hoje": bool(r["data_retorno"] == hoje),
        })

    return {"alertas": alertas}


@app.route("/api/crm/excluidos", methods=["POST"])
@login_required
def excluir_cliente_crm():
    empresa = session["empresa"]
    data = request.get_json() or {}
    cliente_id = data.get("cliente_id")
    motivo = (data.get("motivo") or "").strip()
    if not cliente_id:
        return {"erro": "Cliente inválido"}, 400

    with conectar() as conn:
        conn.execute("""
            INSERT OR IGNORE INTO crm_excluidos (cliente_id, empresa, motivo)
            VALUES (?, ?, ?)
        """, (cliente_id, empresa, motivo))
        conn.execute("""
            UPDATE crm_excluidos
            SET motivo = ?, criado_em = datetime('now'), permanente = 0
            WHERE cliente_id = ? AND empresa = ?
        """, (motivo, cliente_id, empresa))
        conn.commit()

    return {"ok": True}


@app.route("/api/crm/excluidos/<int:cliente_id>", methods=["DELETE"])
@login_required
def restaurar_cliente_crm(cliente_id):
    empresa = session["empresa"]
    with conectar() as conn:
        conn.execute("""
            DELETE FROM crm_excluidos
            WHERE cliente_id = ? AND empresa = ?
        """, (cliente_id, empresa))
        conn.commit()
    return {"ok": True}


@app.route("/api/crm/excluidos/<int:cliente_id>/permanente", methods=["DELETE"])
@login_required
def excluir_permanente_crm(cliente_id):
    empresa = session["empresa"]
    with conectar() as conn:
        conn.execute("""
            UPDATE crm_excluidos
            SET permanente = 1
            WHERE cliente_id = ? AND empresa = ?
        """, (cliente_id, empresa))
        conn.commit()
    return {"ok": True}


@app.route("/api/crm/excluidos/restaurar-todos", methods=["POST"])
@login_required
def restaurar_todos_crm():
    empresa = session["empresa"]
    with conectar() as conn:
        conn.execute("""
            DELETE FROM crm_excluidos
            WHERE empresa = ?
        """, (empresa,))
        conn.commit()
    return {"ok": True}


@app.route("/api/crm/excluidos/excluir-todos", methods=["DELETE"])
@login_required
def excluir_todos_crm():
    empresa = session["empresa"]
    with conectar() as conn:
        conn.execute("""
            UPDATE crm_excluidos
            SET permanente = 1, criado_em = datetime('now')
            WHERE empresa = ?
        """, (empresa,))
        conn.commit()
    return {"ok": True}


@app.route("/api/crm/excluidos")
@login_required
def listar_excluidos_crm():
    empresa = session["empresa"]
    q = (request.args.get("q") or "").strip()
    profissional_id = request.args.get("profissional_id")

    filtros = []
    params = [empresa]

    if q:
        filtros.append("(c.nome LIKE ? OR c.telefone LIKE ?)")
        like = f"%{q}%"
        params.extend([like, like])

    if profissional_id:
        filtros.append("a.profissional_id = ?")
        params.append(profissional_id)

    where = ""
    if filtros:
        where = " AND " + " AND ".join(filtros)

    with conectar() as conn:
        rows = conn.execute(f"""
            SELECT
                ce.id,
                ce.cliente_id,
                ce.criado_em,
                ce.motivo,
                c.nome AS cliente,
                c.telefone,
                a.data AS ultimo_atendimento,
                COALESCE(GROUP_CONCAT(s.nome, ' + '), '') AS ultimo_servico
            FROM crm_excluidos ce
            JOIN clientes c ON c.id = ce.cliente_id
            LEFT JOIN agendamentos a ON a.id = (
                SELECT a2.id
                FROM agendamentos a2
                WHERE a2.cliente_id = c.id
                  AND a2.empresa = ?
                ORDER BY a2.data DESC, a2.hora_inicio DESC
                LIMIT 1
            )
            LEFT JOIN agendamento_servicos ags
                ON ags.agendamento_id = a.id
                AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            WHERE ce.empresa = ? AND ce.permanente = 0 {where}
            GROUP BY ce.id
            ORDER BY ce.criado_em DESC
        """, [empresa, empresa, *params[1:]]).fetchall()

    return {"excluidos": [dict(r) for r in rows]}




@app.route("/api/horarios")
@login_required
def api_horarios():
    empresa = session["empresa"]
    intervalo_agenda = obter_intervalo_agenda_empresa(empresa)

    with conectar() as conn:
        horarios = conn.execute("""
            SELECT * FROM horarios_funcionamento
            WHERE empresa = ?
        """, (empresa,)).fetchall()

        intervalos = conn.execute("""
            SELECT * FROM horarios_intervalos
            WHERE empresa = ?
        """, (empresa,)).fetchall()

    return {
        "horarios": [dict(h) for h in horarios],
        "intervalos": [dict(i) for i in intervalos],
        "intervalo_agenda": intervalo_agenda
    }


@app.route("/api/horarios/salvar", methods=["POST"])
@login_required
def salvar_horarios():
    empresa = session["empresa"]
    data = request.get_json() or {}
    intervalo_agenda = normalizar_intervalo_agenda(data.get("intervalo_agenda"))

    with conectar() as conn:
        conn.execute("DELETE FROM horarios_funcionamento WHERE empresa = ?", (empresa,))
        conn.execute("DELETE FROM horarios_intervalos WHERE empresa = ?", (empresa,))
        conn.execute("""
            INSERT INTO agenda_configuracoes (empresa, intervalo_minutos)
            VALUES (?, ?)
            ON CONFLICT(empresa) DO UPDATE SET
                intervalo_minutos = excluded.intervalo_minutos
        """, (empresa, intervalo_agenda))

        for h in data.get("horarios", []):
            conn.execute("""
                INSERT INTO horarios_funcionamento
                (empresa, dia_semana, hora_inicio, hora_fim, fechado)
                VALUES (?, ?, ?, ?, ?)
            """, (
                empresa,
                h["dia"],
                h["inicio"],
                h["fim"],
                h["fechado"]
            ))

        for i in data.get("intervalos", []):
            conn.execute("""
                INSERT INTO horarios_intervalos
                (empresa, dia_semana, inicio, fim)
                VALUES (?, ?, ?, ?)
            """, (
                empresa,
                i["dia"],
                i["inicio"],
                i["fim"]
            ))

        conn.commit()
    return {"ok": True}


def garantir_coluna_tutorial_init_usuario():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(usuarios)").fetchall()
        nomes = {c[1] for c in cols}
        if "viu_tutorial_init" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN viu_tutorial_init INTEGER DEFAULT 0")
            # Usuarios antigos nao devem receber onboarding automaticamente.
            conn.execute("UPDATE usuarios SET viu_tutorial_init = 1 WHERE COALESCE(viu_tutorial_init, 0) = 0")
            conn.commit()


def garantir_coluna_onboarding_concluido_em_usuario():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(usuarios)").fetchall()
        nomes = {c[1] for c in cols}
        if "onboarding_concluido_em" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN onboarding_concluido_em TEXT")
            conn.commit()


def garantir_coluna_boas_vindas_ultima_data_usuario():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(usuarios)").fetchall()
        nomes = {c[1] for c in cols}
        if "boas_vindas_ultima_data" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN boas_vindas_ultima_data TEXT")
            conn.commit()


def garantir_coluna_ultima_notificacao_card_data_usuario():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(usuarios)").fetchall()
        nomes = {c[1] for c in cols}
        if "ultima_notificacao_card_data" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN ultima_notificacao_card_data TEXT")
            conn.commit()


def garantir_coluna_theme_mode_usuario():
    with conectar() as conn:
        cols = conn.execute("PRAGMA table_info(usuarios)").fetchall()
        nomes = {c[1] for c in cols}
        if "theme_mode" not in nomes:
            conn.execute("ALTER TABLE usuarios ADD COLUMN theme_mode TEXT")
            conn.commit()


def garantir_tabela_agendamento_solicitacoes():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agendamento_solicitacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa TEXT NOT NULL,
                cliente_id INTEGER NOT NULL,
                servico_id INTEGER NOT NULL,
                profissional_id INTEGER NOT NULL,
                data TEXT NOT NULL,
                hora_inicio TEXT NOT NULL,
                hora_fim TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDENTE',
                origem TEXT NOT NULL DEFAULT 'ONLINE',
                observacao TEXT NOT NULL DEFAULT '',
                agendamento_id INTEGER,
                criado_em TEXT NOT NULL DEFAULT (datetime('now')),
                respondido_em TEXT,
                respondido_por INTEGER
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_agendamento_solicitacoes_empresa_status
            ON agendamento_solicitacoes (empresa, status, criado_em)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_agendamento_solicitacoes_prof_data
            ON agendamento_solicitacoes (empresa, profissional_id, data, hora_inicio)
        """)
        conn.commit()

def criar_notificacao_solicitacao_agendamento(empresa, solicitacao_id, cliente_nome, data_ag, hora_inicio, profissional_nome):
    data_txt = data_ag
    try:
        data_txt = datetime.strptime(data_ag, "%Y-%m-%d").strftime("%d/%m/%Y")
    except Exception:
        pass
    titulo = "Solicitacao de agendamento online"
    mensagem = (
        f"Cliente {cliente_nome} solicitou agendamento para {data_txt} "
        f"as {hora_inicio} com {profissional_nome}."
    )
    source_key = f"solicitacao_agendamento:{solicitacao_id}"

    with conectar() as conn:
        usuarios = conn.execute("""
            SELECT id
            FROM usuarios
            WHERE empresa = ?
        """, (empresa,)).fetchall()

        for u in usuarios:
            conn.execute("""
                INSERT OR REPLACE INTO notifications (
                    user_id, company_id, type, category, priority,
                    title, message, content, action_url,
                    related_id, related_type,
                    is_read, is_archived, is_deleted,
                    created_at, expires_at, source_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, datetime('now'), NULL, ?)
            """, (
                u["id"],
                empresa,
                "solicitacao_agendamento",
                "clientes",
                "high",
                titulo,
                mensagem,
                mensagem,
                f"/agenda?solicitacao={solicitacao_id}",
                solicitacao_id,
                "agendamento_solicitacao",
                source_key
            ))
        conn.commit()

def marcar_notificacao_solicitacao_concluida(empresa, solicitacao_id):
    source_key = f"solicitacao_agendamento:{solicitacao_id}"
    with conectar() as conn:
        conn.execute("""
            UPDATE notifications
            SET is_read = 1,
                is_archived = 1,
                read_at = COALESCE(read_at, datetime('now')),
                archived_at = COALESCE(archived_at, datetime('now'))
            WHERE company_id = ?
              AND source_key = ?
              AND is_deleted = 0
        """, (empresa, source_key))
        conn.commit()

@app.route("/api/support-chat", methods=["POST"])
@login_required
def api_support_chat():
    data = request.get_json(silent=True) or {}
    mensagem = str(data.get("message") or "").strip()
    if not mensagem:
        return {"erro": "Mensagem vazia."}, 400
    if len(mensagem) > 600:
        mensagem = mensagem[:600]

    empresa = session.get("empresa") or "PUBLIC"
    user_id = session.get("usuario_id")
    path = str(data.get("path") or "").strip()
    contexto = data.get("context") if isinstance(data.get("context"), dict) else {}
    detect = detectar_intencao_chat(mensagem, path)
    mensagem_norm = normalizar_texto_chat(mensagem)
    solicitou_humano = (
        _quer_suporte_humano(mensagem_norm)
        or (detect.get("id") or "") == "suporte_humano"
        or _has_any(mensagem_norm, ["falar com alguem", "falar com suporte", "falar com o suporte", "quero falar com suporte"])
    )
    conversation_id = 0
    conversa_atual = None

    with conectar() as conn:
        conversation_id = _registrar_mensagem_suporte(
            conn,
            empresa=empresa,
            user_id=user_id,
            sender_type="client",
            sender_name=session.get("nome_usuario") or "",
            sender_email=session.get("email") or "",
            body=mensagem,
            path=path,
            assunto=_preview_mensagem_suporte(mensagem),
        )
        conversa_atual = conn.execute("""
            SELECT *
            FROM support_conversations
            WHERE id = ?
            LIMIT 1
        """, (conversation_id,)).fetchone()
        conn.commit()

    try:
        if solicitou_humano:
            novo_contexto = _normalizar_contexto_chat(contexto)
            novo_contexto["lastIntent"] = "suporte_humano"
            novo_contexto["lastQuestionType"] = ""
            novo_contexto["activeFlow"] = ""
            novo_contexto["flowStep"] = 0
            novo_contexto["diagnostics"] = {"screen": "", "action": "", "errorMessage": ""}
            resposta = _mensagem_aguardo_suporte_humano()

            atualizar_meta_conversa_suporte(
                conversation_id,
                status="pendente",
                prioridade="alta",
                automacao_ativa=False,
                assumir=True,
                admin_name="Equipe Goagendy",
            )
            with conectar() as conn:
                _registrar_mensagem_suporte(
                    conn,
                    empresa=empresa,
                    user_id=user_id,
                    conversation_id=conversation_id,
                    sender_type="system",
                    sender_name="Fila de atendimento",
                    sender_email="",
                    body=resposta,
                    path=path,
                    is_automation=False,
                )
                conn.commit()

            registrar_support_chat_event(
                empresa=empresa,
                user_id=user_id,
                path=path,
                event_type="chat_turn",
                status="ok",
                message_len=len(mensagem),
                detected_intent=detect.get("id") or "",
                resolved_intent="suporte_humano",
                confidence=float(detect.get("confidence") or 0.0),
                response_type="human_handoff",
                reply_source="manual_handoff",
                error_code="",
            )
            return {"reply": resposta, "silent": False, "context": novo_contexto, "conversation_id": conversation_id}

        if _conversa_suporte_em_fluxo_manual(conversa_atual):
            novo_contexto = _normalizar_contexto_chat(contexto)
            novo_contexto["lastIntent"] = "suporte_humano"
            novo_contexto["lastQuestionType"] = ""
            novo_contexto["activeFlow"] = ""
            novo_contexto["flowStep"] = 0

            registrar_support_chat_event(
                empresa=empresa,
                user_id=user_id,
                path=path,
                event_type="chat_turn",
                status="ok",
                message_len=len(mensagem),
                detected_intent=detect.get("id") or "",
                resolved_intent="manual_queue",
                confidence=float(detect.get("confidence") or 0.0),
                response_type="manual_queue_waiting",
                reply_source="silent_manual_queue",
                error_code="",
            )
            return {"reply": "", "silent": True, "context": novo_contexto, "conversation_id": conversation_id}

        resposta_regras, novo_contexto = responder_chat_suporte(mensagem, path, contexto)
        resposta = resposta_regras
        reply_source = "server_rules"

        if support_chat_ollama_ativo():
            resposta_ollama = responder_chat_suporte_ollama(mensagem, path, novo_contexto)
            if resposta_ollama:
                resposta = resposta_ollama
                reply_source = "ollama"
            else:
                reply_source = "server_rules_fallback"
        elif support_chat_openai_ativo():
            resposta_openai = responder_chat_suporte_openai(mensagem, path, novo_contexto)
            if resposta_openai:
                resposta = resposta_openai
                reply_source = "openai"
            else:
                reply_source = "server_rules_fallback"

        resolved_intent = (
            (novo_contexto.get("lastIntent") or "")
            or (detect.get("id") or "")
            or inferir_intencao_por_path(path)
        )
        response_type = "general"
        if novo_contexto.get("activeFlow") == "diagnostic" and int(novo_contexto.get("flowStep") or 0) == 1:
            response_type = "diagnostic_start"
        elif novo_contexto.get("activeFlow") == "diagnostic_implantacao" and int(novo_contexto.get("flowStep") or 0) == 1:
            response_type = "diagnostic_implantacao_start"
        elif novo_contexto.get("activeFlow") == "diagnostic_implantacao":
            response_type = "diagnostic_implantacao_step"
        elif novo_contexto.get("activeFlow") == "diagnostic":
            response_type = "diagnostic_step"
        elif "passo a passo" in (resposta or "").lower():
            response_type = "step_by_step"
        elif novo_contexto.get("lastQuestionType") == "offer_steps":
            response_type = "offer_steps"

        registrar_support_chat_event(
            empresa=empresa,
            user_id=user_id,
            path=path,
            event_type="chat_turn",
            status="ok",
            message_len=len(mensagem),
            detected_intent=detect.get("id") or "",
            resolved_intent=resolved_intent,
            confidence=float(detect.get("confidence") or 0.0),
            response_type=response_type,
            reply_source=reply_source,
            error_code="",
        )
        with conectar() as conn:
            _registrar_mensagem_suporte(
                conn,
                empresa=empresa,
                user_id=user_id,
                conversation_id=conversation_id,
                sender_type="bot",
                sender_name="Goagendy AI",
                sender_email="",
                body=resposta,
                path=path,
                is_automation=True,
            )
            conn.commit()
        return {"reply": resposta, "silent": False, "context": novo_contexto, "conversation_id": conversation_id}
    except Exception as e:
        registrar_support_chat_event(
            empresa=empresa,
            user_id=user_id,
            path=path,
            event_type="chat_turn",
            status="erro",
            message_len=len(mensagem),
            detected_intent=detect.get("id") or "",
            resolved_intent="",
            confidence=float(detect.get("confidence") or 0.0),
            response_type="",
            reply_source="",
            error_code=str(type(e).__name__)[:80],
        )
        return {"erro": "Falha ao processar chat de suporte.", "conversation_id": conversation_id}, 500


@app.route("/api/support-chat/conversation")
@login_required
def api_support_chat_conversation():
    empresa = session.get("empresa") or "PUBLIC"
    user_id = session.get("usuario_id")
    return obter_conversa_suporte_cliente(empresa, user_id)


@app.route("/api/support-chat/event", methods=["POST"])
@login_required
def api_support_chat_event():
    data = request.get_json(silent=True) or {}
    event_type = str(data.get("event_type") or "").strip().lower()
    if not event_type:
        return {"erro": "event_type obrigatorio."}, 400
    detalhes = data.get("details") if isinstance(data.get("details"), dict) else {}

    message_len = int(detalhes.get("message_len") or 0)
    if message_len < 0:
        message_len = 0
    if message_len > 2000:
        message_len = 2000

    confidence = detalhes.get("confidence")
    try:
        confidence = float(confidence) if confidence is not None else 0.0
    except Exception:
        confidence = 0.0

    registrar_support_chat_event(
        empresa=session.get("empresa") or "PUBLIC",
        user_id=session.get("usuario_id"),
        path=str(data.get("path") or "")[:240],
        event_type=event_type[:40],
        status=str(detalhes.get("status") or "ok")[:20],
        message_len=message_len,
        detected_intent=str(detalhes.get("detected_intent") or "")[:60],
        resolved_intent=str(detalhes.get("resolved_intent") or "")[:60],
        confidence=confidence,
        response_type=str(detalhes.get("response_type") or "")[:60],
        reply_source=str(detalhes.get("reply_source") or "")[:40],
        error_code=str(detalhes.get("error_code") or "")[:80],
    )
    return {"ok": True}



















# =========================
# LANDING
# =========================
@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/termos-de-uso")
def termos_uso():
    return render_template("termos_uso.html")


@app.route("/politica-de-privacidade")
def politica_privacidade():
    return render_template("politica_privacidade.html")


def renderizar_pagina_status_sistema(
    codigo,
    titulo,
    descricao,
    detalhe="",
    status_code=500,
    acao_url=None,
    acao_label=None,
    secundaria_url=None,
    secundaria_label=None,
):
    if acao_url is None:
        acao_url = url_for("init") if session.get("usuario_id") else url_for("landing")
    if acao_label is None:
        acao_label = "Voltar ao sistema" if session.get("usuario_id") else "Voltar ao inicio"
    return make_response(render_template(
        "system_status.html",
        codigo=codigo,
        titulo=titulo,
        descricao=descricao,
        detalhe=detalhe,
        acao_url=acao_url,
        acao_label=acao_label,
        secundaria_url=secundaria_url,
        secundaria_label=secundaria_label,
    ), status_code)


@app.route("/offline")
def offline_page():
    return renderizar_pagina_status_sistema(
        codigo="Sem conexao",
        titulo="Sua conexao com a internet foi interrompida",
        descricao="A Goagendy nao conseguiu carregar a proxima tela agora. Assim que a internet voltar, atualize a pagina para continuar.",
        detalhe="Se voce ja estava no sistema, parte do conteudo pode continuar visivel, mas novas telas e sincronizacoes dependem da conexao.",
        status_code=200,
        acao_url=request.args.get("next") or request.referrer or (url_for("init") if session.get("usuario_id") else url_for("landing")),
        acao_label="Tentar novamente",
        secundaria_url=url_for("landing"),
        secundaria_label="Abrir pagina inicial",
    )


@app.route("/service-worker.js")
def service_worker():
    caminho = os.path.join(app.static_folder, "js", "service-worker.js")
    response = send_file(caminho, mimetype="application/javascript")
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Service-Worker-Allowed"] = "/"
    return response


# =========================
# LOGIN
# =========================
@app.route("/login", methods=["GET", "POST"])
def login():
    def render_login_page(error_msg="", email_prefill="", remember=False):
        resp_local = make_response(render_template(
            "login.html",
            login_error=error_msg or "",
            login_email=email_prefill or "",
            remember_me=bool(remember),
        ))
        resp_local.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        resp_local.headers["Pragma"] = "no-cache"
        resp_local.headers["Expires"] = "0"
        return resp_local

    if request.method == "GET" and session.get("usuario_id"):
        # Forca exibicao do login ao acessar /login
        session.clear()
    if request.method == "POST":
        email = normalizar_email(request.form.get("login"))
        senha = normalizar_senha(request.form.get("senha"))
        lembrar_me = request.form.get("remember_me") == "1"

        # Login do dono do site: bypass de bloqueio/tentativas e do banco.
        if eh_login_dono(email, senha):
            if autenticar_login_dono():
                session.permanent = bool(lembrar_me)
                return redirect(url_for("welcome_after_login"))
            flash("Login do dono configurado com senha invalida. Verifique OWNER_LOGIN_SENHA.", "erro")
            return render_login_page("Configuracao invalida do login do dono.", email, lembrar_me)
        if OWNER_LOGIN_ENABLED and email == OWNER_LOGIN_EMAIL:
            # Ajuda a diagnosticar quando o email do dono foi digitado, mas a senha nao confere.
            flash("Senha do dono incorreta.", "erro")
            return render_login_page("Email ou senha invalidos.", email, lembrar_me)

        auth_chave = f"user:{request.remote_addr}:{email}"
        if auth_bloqueado(auth_chave):
            flash("Muitas tentativas de login. Aguarde alguns minutos e tente novamente.", "erro")
            return render_login_page("Muitas tentativas. Aguarde alguns minutos.", email, lembrar_me)

        with conectar() as conn:
            usuario = conn.execute("""
                SELECT id, empresa, senha, status_assinatura, plano, pago_em, plan_type, trial_end_date, subscription_status, is_blocked,
                       COALESCE(senha_temporaria_ativa, 0) AS senha_temporaria_ativa
                FROM usuarios
                WHERE email = ?
            """, (email,)).fetchone()

        if not usuario or not check_password_hash(usuario["senha"], senha):
            registrar_falha_auth(auth_chave)
            flash("Email ou senha incorretos", "erro")
            return render_login_page("Email ou senha invalidos.", email, lembrar_me)
        limpar_falhas_auth(auth_chave)

        plan_type = (usuario["plan_type"] or "").strip().lower()
        status_norm = normalizar_status_assinatura(usuario["status_assinatura"])
        if eh_usuario_proprietario(email):
            if status_norm != "active":
                with conectar() as conn:
                    conn.execute("""
                        UPDATE usuarios
                        SET status_assinatura = 'active', pago_em = datetime('now')
                        WHERE id = ?
                    """, (usuario["id"],))
                    conn.commit()
        elif plan_type == "trial":
            _garantir_status_trial_usuario(usuario["id"], usuario["empresa"])
        else:
            if status_norm == "active" and assinatura_expirada(usuario["pago_em"]):
                with conectar() as conn:
                    conn.execute("""
                        UPDATE usuarios
                        SET status_assinatura = 'overdue'
                        WHERE id = ?
                    """, (usuario["id"],))
                    conn.commit()
                status_norm = "overdue"

        if plan_type != "trial" and status_norm != "active":
            session["cadastro_pendente_id"] = usuario["id"]
            session["cadastro_pendente_plano"] = usuario["plano"] or ""
            flash("Assinatura inativa. Finalize o pagamento para liberar o acesso.", "erro")
            return redirect(url_for("checkout_plano", plan=usuario["plano"]))

        senha_temporaria_ativa = usuario_com_senha_temporaria(usuario)

        session.clear()
        session["usuario_id"] = usuario["id"]
        session["empresa"] = usuario["empresa"]
        session["show_init_loader"] = True
        session["show_welcome_after_login"] = _deve_exibir_boas_vindas_hoje(usuario["id"], usuario["empresa"])
        session["show_daily_notification_card"] = _deve_exibir_notificacao_card_hoje(usuario["id"], usuario["empresa"])
        if senha_temporaria_ativa:
            session["senha_temporaria_ativa"] = 1
        session.permanent = bool(lembrar_me)

        inicializar_empresa_padrao(session["empresa"])

        try:
            garantir_tabela_login_events()
            with conectar() as conn:
                info = conn.execute("""
                    SELECT nome, email
                    FROM usuarios
                    WHERE id = ? AND empresa = ?
                """, (usuario["id"], usuario["empresa"])).fetchone()
                if info:
                    conn.execute("""
                        INSERT INTO login_events
                        (user_id, user_email, user_nome, empresa, created_ts)
                        VALUES (?, ?, ?, ?, ?)
                    """, (
                        usuario["id"],
                        info["email"],
                        info["nome"],
                        usuario["empresa"],
                        int(time.time())
                    ))
                    conn.commit()
        except Exception:
            pass


        if senha_temporaria_ativa:
            flash("Crie uma nova senha para continuar. A senha temporaria exige troca obrigatoria no primeiro acesso.", "aviso")
            return redirect(url_for("senha_obrigatoria"))

        return redirect(url_for("welcome_after_login"))

    return render_login_page()


@app.route("/acesso-suporte")
@login_required
def acesso_suporte():
    return redirect(url_for("init"))


@app.route("/welcome")
@login_required
def welcome_after_login():
    if not bool(session.pop("show_welcome_after_login", False)):
        return redirect(url_for("init"))
    _marcar_boas_vindas_exibida_hoje(session.get("usuario_id"), session.get("empresa"))
    empresa_nome = (session.get("empresa") or "").strip() or "GoAgendy"
    return render_template("welcome.html", empresa_nome=empresa_nome)


@app.route("/senha/esqueci", methods=["GET", "POST"])
def esqueci_senha():
    if request.method == "POST":
        email = normalizar_email(request.form.get("email"))
        if email:
            with conectar() as conn:
                usuario = conn.execute("""
                    SELECT id, nome, email
                    FROM usuarios
                    WHERE email = ?
                """, (email,)).fetchone()
                if usuario:
                    token = secrets.token_urlsafe(32)
                    expira_em = (datetime.utcnow() + timedelta(minutes=TOKEN_RECUPERACAO_VALIDADE_MIN)).strftime("%Y-%m-%d %H:%M:%S")
                    conn.execute("""
                        UPDATE password_reset_tokens
                        SET usado_em = datetime('now')
                        WHERE email = ? AND usado_em IS NULL
                    """, (email,))
                    conn.execute("""
                        INSERT INTO password_reset_tokens
                        (usuario_id, email, token, expira_em)
                        VALUES (?, ?, ?, ?)
                    """, (usuario["id"], usuario["email"], token, expira_em))
                    conn.commit()
                    link_reset = url_for("redefinir_senha", token=token, _external=True)
                    enviar_email_recuperacao_senha(usuario["email"], usuario["nome"], link_reset)

        flash("Se o email existir, enviaremos um link de recuperacao.", "sucesso")
        return redirect(url_for("login"))

    return render_template("esqueci_senha.html")


@app.route("/senha/redefinir/<token>", methods=["GET", "POST"])
def redefinir_senha(token):
    token = (token or "").strip()
    if not token:
        flash("Link de recuperacao invalido.", "erro")
        return redirect(url_for("esqueci_senha"))

    with conectar() as conn:
        reset = conn.execute("""
            SELECT id, usuario_id, email, expira_em, usado_em
            FROM password_reset_tokens
            WHERE token = ?
        """, (token,)).fetchone()

    if not reset:
        flash("Link de recuperacao invalido.", "erro")
        return redirect(url_for("esqueci_senha"))

    if reset["usado_em"]:
        flash("Este link ja foi utilizado. Solicite um novo.", "erro")
        return redirect(url_for("esqueci_senha"))

    expira_em = (reset["expira_em"] or "").strip()
    try:
        expira_dt = datetime.strptime(expira_em, "%Y-%m-%d %H:%M:%S")
    except Exception:
        expira_dt = None
    if not expira_dt or expira_dt < datetime.utcnow():
        flash("Link expirado. Solicite um novo link de recuperacao.", "erro")
        return redirect(url_for("esqueci_senha"))

    reset_error = ""
    if request.method == "POST":
        senha = normalizar_senha(request.form.get("senha"))
        confirmar_senha = normalizar_senha(request.form.get("confirmar_senha"))

        if not senha_forte(senha):
            reset_error = "Use senha forte com ao menos 8 caracteres, letras e numeros."
        elif senha != confirmar_senha:
            reset_error = "As senhas nao conferem."
        else:
            senha_hash = gerar_hash_senha(senha)
            with conectar() as conn:
                definir_senha_usuario(conn, reset["usuario_id"], senha_hash, temporaria=False)
                conn.execute("""
                    UPDATE password_reset_tokens
                    SET usado_em = datetime('now')
                    WHERE email = ? AND usado_em IS NULL
                """, (reset["email"],))
                conn.commit()
            flash("Senha atualizada com sucesso. Faca login.", "sucesso")
            return redirect(url_for("login"))

    return render_template(
        "redefinir_senha.html",
        reset_error=reset_error,
        page_title="Goagendy - Redefinir senha",
        reset_title="Definir nova senha",
        reset_subtitle="Crie uma senha forte para continuar.",
        reset_submit_label="Salvar nova senha",
        reset_link_url=url_for("login"),
        reset_link_label="Voltar para login",
    )


@app.route("/senha/obrigatoria", methods=["GET", "POST"])
@login_required
def senha_obrigatoria():
    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")
    reset_error = ""

    with conectar() as conn:
        usuario = conn.execute("""
            SELECT id, empresa, senha, COALESCE(senha_temporaria_ativa, 0) AS senha_temporaria_ativa
            FROM usuarios
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (usuario_id, empresa)).fetchone()

    if not usuario:
        session.clear()
        flash("Sua sessao expirou. Faca login novamente.", "erro")
        return redirect(url_for("login"))

    if not usuario_com_senha_temporaria(usuario):
        session.pop("senha_temporaria_ativa", None)
        return redirect(url_for("init"))

    if request.method == "POST":
        senha = normalizar_senha(request.form.get("senha"))
        confirmar_senha = normalizar_senha(request.form.get("confirmar_senha"))

        if not senha_forte(senha):
            reset_error = "Use senha forte com ao menos 8 caracteres, letras e numeros."
        elif senha != confirmar_senha:
            reset_error = "As senhas nao conferem."
        elif check_password_hash(usuario["senha"], senha):
            reset_error = "A nova senha precisa ser diferente da senha temporaria."
        else:
            senha_hash = gerar_hash_senha(senha)
            with conectar() as conn:
                definir_senha_usuario(conn, usuario_id, senha_hash, temporaria=False)
                conn.execute("""
                    UPDATE password_reset_tokens
                    SET usado_em = datetime('now')
                    WHERE usuario_id = ? AND usado_em IS NULL
                """, (usuario_id,))
                conn.commit()
            session.pop("senha_temporaria_ativa", None)
            flash("Nova senha definida com sucesso. Agora voce ja pode acessar o sistema.", "sucesso")
            return redirect(url_for("init"))

    return render_template(
        "redefinir_senha.html",
        reset_error=reset_error,
        page_title="Goagendy - Criar nova senha",
        reset_title="Crie sua nova senha",
        reset_subtitle="Sua senha temporaria foi validada. Antes de entrar no sistema, defina uma nova senha.",
        reset_submit_label="Entrar com a nova senha",
        reset_notice="A senha temporaria invalida a anterior imediatamente e o acesso so e liberado apos esta troca.",
        reset_link_url=url_for("login"),
        reset_link_label="Sair da conta",
        force_password_reset=True,
    )





# =========================
# CADASTRO
# =========================
@app.route("/registro-trial", methods=["GET", "POST"])
def registro_trial():
    if request.method == "POST":
        nome = (request.form.get("nome") or "").strip()
        empresa = (request.form.get("empresa") or "").strip()
        whatsapp = (request.form.get("whatsapp") or "").strip()
        email = normalizar_email(request.form.get("email"))
        senha_raw = (request.form.get("senha") or "").strip()
        confirmar_raw = (request.form.get("confirmar_senha") or "").strip()
        aceitou_termos = (request.form.get("aceite_termos") or "").strip().lower() in {"on", "1", "true"}

        if not nome or not empresa or not whatsapp or not email or not senha_raw or not confirmar_raw:
            flash("Preencha todos os campos obrigatorios.", "erro")
            return redirect(url_for("registro_trial"))
        if not aceitou_termos:
            flash("Para continuar, marque que leu e concorda com os Termos de Uso e Política de Privacidade.", "erro")
            return redirect(url_for("registro_trial"))
        if not email_valido(email):
            flash("E-mail inválido.", "erro")
            return redirect(url_for("registro_trial"))
        if not whatsapp_valido(whatsapp):
            flash("WhatsApp inválido.", "erro")
            return redirect(url_for("registro_trial"))
        whatsapp = _somente_digitos(whatsapp)
        if len(senha_raw) < 6:
            flash("A senha deve ter no minimo 6 caracteres.", "erro")
            return redirect(url_for("registro_trial"))
        if senha_raw != confirmar_raw:
            flash("As senhas nao conferem.", "erro")
            return redirect(url_for("registro_trial"))

        empresa_norm = normalizar_empresa_trial(empresa)
        if not empresa_norm:
            flash("Nome da empresa inválido.", "erro")
            return redirect(url_for("registro_trial"))

        try:
            with conectar() as conn:
                email_em_uso = conn.execute("""
                    SELECT 1 FROM usuarios WHERE email = ? LIMIT 1
                """, (email,)).fetchone()
                if email_em_uso:
                    flash("Este e-mail ja esta em uso.", "erro")
                    return redirect(url_for("registro_trial"))

                trial_ja_usado = conn.execute("""
                    SELECT 1 FROM trial_empresas WHERE empresa_normalizada = ? LIMIT 1
                """, (empresa_norm,)).fetchone()
                if trial_ja_usado:
                    flash("Esta empresa já utilizou o período de trial.", "erro")
                    return redirect(url_for("registro_trial"))

                senha_hash = gerar_hash_senha(senha_raw)
                inicio = datetime.utcnow()
                fim = inicio + timedelta(days=TRIAL_DIAS_DEFAULT)
                inicio_txt = inicio.strftime("%Y-%m-%d %H:%M:%S")
                fim_txt = fim.strftime("%Y-%m-%d %H:%M:%S")
                _trial_permissoes, trial_valores = preparar_valores_permissoes_usuario(
                    permissoes_trial_operacional()
                )

                cursor = conn.execute("""
                    INSERT INTO usuarios (
                        nome, numero, email, empresa, senha,
                        pode_servicos, pode_profissionais, pode_comissoes,
                        pode_faturamento, pode_configuracoes,
                        {colunas_paginas},
                        plano,
                        status_assinatura, pago_em, plan_type,
                        trial_start_date, trial_end_date, subscription_status, is_blocked
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, {placeholders_paginas}, ?, ?, NULL, 'trial', ?, ?, 'trial', 0)
                """.format(
                    colunas_paginas=", ".join(PERMISSOES_PAGINA_COLUNAS),
                    placeholders_paginas=", ".join("?" for _ in PERMISSOES_PAGINA_COLUNAS),
                ), (
                    nome,
                    whatsapp,
                    email,
                    empresa,
                    senha_hash,
                    trial_valores["pode_servicos"],
                    trial_valores["pode_profissionais"],
                    trial_valores["pode_comissoes"],
                    trial_valores["pode_faturamento"],
                    trial_valores["pode_configuracoes"],
                    *[trial_valores[coluna] for coluna in PERMISSOES_PAGINA_COLUNAS],
                    "trial",
                    "trial",
                    inicio_txt,
                    fim_txt,
                ))
                usuario_id = cursor.lastrowid

                conn.execute("""
                    INSERT INTO trial_empresas (empresa_normalizada)
                    VALUES (?)
                """, (empresa_norm,))
                conn.commit()

            inicializar_empresa_padrao(empresa, email, whatsapp)

            flash("Conta trial criada com sucesso! Faca login para continuar.", "sucesso")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Nao foi possivel criar a conta de trial.", "erro")
            return redirect(url_for("registro_trial"))

    return render_template("registro_trial.html", trial_days=TRIAL_DIAS_DEFAULT)


@app.route("/cadastro", methods=["GET", "POST"])
def cadastro():
    if request.method == "POST":
        nome = request.form["nome"]
        numero = request.form["numero"]
        email = request.form["email"].lower()
        empresa = request.form["empresa"]
        senha_raw = request.form["senha"].strip()
        aceitou_termos = (request.form.get("aceite_termos") or "").strip().lower() in {"on", "1", "true"}
        if not aceitou_termos:
            flash("Para continuar, marque que leu e concorda com os Termos de Uso e Política de Privacidade.", "erro")
            return redirect(url_for("cadastro"))
        if not senha_forte(senha_raw):
            flash("Use senha forte com ao menos 8 caracteres, letras e numeros.", "erro")
            return redirect(url_for("cadastro"))
        senha = gerar_hash_senha(senha_raw)

        # Reserva o email da conta gestora somente quando a conta DEV
        # estiver efetivamente habilitada com senha valida.
        if eh_usuario_dev(email) and senha_forte(DEV_USER_SENHA):
            flash("Este email e reservado para conta gestora. Use a tela de login.", "erro")
            return redirect(url_for("login"))

        try:
            with conectar() as conn:
                conn.execute("""
                    INSERT INTO usuarios (nome, numero, email, empresa, senha)
                    VALUES (?, ?, ?, ?, ?)
                """, (nome, numero, email, empresa, senha))
                conn.commit()

            inicializar_empresa_padrao(empresa, email, numero)
            flash("Cadastro realizado com sucesso!", "sucesso")
            return redirect(url_for("login"))

        except sqlite3.IntegrityError:
            flash("Email ou empresa já cadastrados", "erro")

    return render_template("cadastro.html")


@app.route("/cadastro/convite/<token>", methods=["GET", "POST"])
def cadastro_convite(token):
    token = (token or "").strip()
    if not token:
        flash("Convite inválido.", "erro")
        return redirect(url_for("landing"))

    with conectar() as conn:
        convite = conn.execute("""
            SELECT id, nome, email, plano, status, token_expira_em
            FROM checkout_assinaturas
            WHERE token_cadastro = ?
        """, (token,)).fetchone()

    if not convite:
        flash("Convite inválido ou expirado.", "erro")
        return redirect(url_for("landing"))

    token_expira_em = (convite["token_expira_em"] or "").strip()
    if token_expira_em:
        try:
            expira_dt = datetime.strptime(token_expira_em, "%Y-%m-%d %H:%M:%S")
            if expira_dt < datetime.utcnow():
                flash("Convite expirado. Solicite novo link de cadastro.", "erro")
                return redirect(url_for("checkout_plano"))
        except Exception:
            pass

    if convite["status"] == "CADASTRO_CRIADO":
        flash("Cadastro ja realizado. Use seu email para entrar.", "sucesso")
        return redirect(url_for("login"))

    if convite["status"] != "APROVADO":
        flash("Pagamento ainda não confirmado para este convite.", "erro")
        return redirect(url_for("checkout_plano"))

    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        numero = request.form.get("numero", "").strip()
        empresa = request.form.get("empresa", "").strip()
        senha_raw = request.form.get("senha", "").strip()
        aceitou_termos = (request.form.get("aceite_termos") or "").strip().lower() in {"on", "1", "true"}

        if not all([nome, numero, empresa, senha_raw]):
            flash("Preencha todos os campos do cadastro.", "erro")
            return redirect(url_for("cadastro_convite", token=token))
        if not aceitou_termos:
            flash("Para continuar, marque que leu e concorda com os Termos de Uso e Política de Privacidade.", "erro")
            return redirect(url_for("cadastro_convite", token=token))
        if not senha_forte(senha_raw):
            flash("Use senha forte com ao menos 8 caracteres, letras e numeros.", "erro")
            return redirect(url_for("cadastro_convite", token=token))

        plano_cfg = obter_config_plano(convite["plano"])
        if not plano_cfg:
            flash("Plano inválido. Contate o suporte.", "erro")
            return redirect(url_for("landing"))

        with conectar() as conn:
            existente = conn.execute(
                "SELECT 1 FROM usuarios WHERE email = ?",
                (convite["email"],),
            ).fetchone()
            if existente:
                flash("Este email ja possui cadastro. Faca login.", "erro")
                return redirect(url_for("login"))

            senha_hash = gerar_hash_senha(senha_raw)
            _perms_normalizadas, valores_permissoes = preparar_valores_permissoes_usuario(plano_cfg["permissoes"])
            conn.execute("""
                INSERT INTO usuarios (
                    nome, numero, email, empresa, senha,
                    pode_servicos, pode_profissionais, pode_comissoes,
                    pode_faturamento, pode_configuracoes,
                    {colunas_paginas},
                    plano,
                    status_assinatura, pago_em, plan_type, trial_start_date,
                    trial_end_date, subscription_status, is_blocked
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, {placeholders_paginas}, ?, 'active', datetime('now'), ?, NULL, NULL, 'active', 0)
            """.format(
                colunas_paginas=", ".join(PERMISSOES_PAGINA_COLUNAS),
                placeholders_paginas=", ".join("?" for _ in PERMISSOES_PAGINA_COLUNAS),
            ), (
                nome,
                numero,
                convite["email"],
                empresa,
                senha_hash,
                valores_permissoes["pode_servicos"],
                valores_permissoes["pode_profissionais"],
                valores_permissoes["pode_comissoes"],
                valores_permissoes["pode_faturamento"],
                valores_permissoes["pode_configuracoes"],
                *[valores_permissoes[coluna] for coluna in PERMISSOES_PAGINA_COLUNAS],
                convite["plano"],
                convite["plano"],
            ))
            conn.execute("""
                UPDATE checkout_assinaturas
                SET status = 'CADASTRO_CRIADO', atualizado_em = datetime('now')
                WHERE id = ?
            """, (convite["id"],))
            conn.commit()

        inicializar_empresa_padrao(empresa, convite["email"], numero)
        flash("Cadastro criado com sucesso! Agora voce pode fazer login.", "sucesso")
        return redirect(url_for("login"))

    return render_template("cadastro_convite.html", convite=convite)


@app.route("/cadastro/landing", methods=["POST"])
def cadastro_landing():
    return redirect(url_for("registro_trial"))


# =========================
# INIT
# =========================
@app.route("/init")
@login_required
def init():
    empresa = session["empresa"]
    usuario_id = session["usuario_id"]
    show_init_loader = bool(session.pop("show_init_loader", False))
    init_view = (request.args.get("view") or "").strip().lower()
    with conectar() as conn:
        usuario_init = conn.execute("""
            SELECT nome, email, perfil_acesso
            FROM usuarios
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (usuario_id, empresa)).fetchone()

    permissoes_usuario = obter_permissoes_usuario(usuario_id)
    perfil_central = identificar_perfil_central_comando(
        row=usuario_init,
        permissoes=permissoes_usuario,
        email=(usuario_init["email"] if usuario_init else ""),
    )
    contexto_central = None
    if init_view != "principal":
        contexto_central = construir_contexto_central_comando(
            nome_usuario=(usuario_init["nome"] if usuario_init else ""),
            perfil_acesso=perfil_central,
            permissoes=permissoes_usuario,
        )

    if contexto_central:
        return render_template(
            "init_owner.html",
            show_init_loader=show_init_loader,
            **contexto_central,
        )

    if init_view != "principal":
        return redirect(url_for("init", view="principal"))

    hoje_data = date.today()
    hoje = hoje_data.strftime('%Y-%m-%d') # Pega a data atual no formato do banco (Ex: 2026-02-03)
    hoje_md = hoje_data.strftime('%m-%d')

    def _texto_contraste_hex(cor_hex):
        cor = (cor_hex or "").strip()
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", cor):
            return "#10183a"
        r = int(cor[1:3], 16)
        green = int(cor[3:5], 16)
        b = int(cor[5:7], 16)
        luminancia = (0.299 * r) + (0.587 * green) + (0.114 * b)
        return "#10183a" if luminancia > 168 else "#ffffff"

    limpar_alertas_expirados(empresa)

    with conectar() as conn:
        tutorial_row = conn.execute("""
            SELECT
                COALESCE(viu_tutorial_init, 0) AS viu_tutorial_init,
                onboarding_concluido_em
            FROM usuarios
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (usuario_id, empresa)).fetchone()

        # Buscamos os detalhes do agendamento, cliente e serviço usando JOIN
        compromissos = conn.execute("""
            SELECT 
                a.hora_inicio,
                c.nome AS cliente_nome,
                c.telefone AS cliente_numero,
                GROUP_CONCAT(s.nome, ' + ') AS servico_nome,
                p.nome AS profissional_nome,
                a.status
            FROM agendamentos a
            JOIN clientes c ON a.cliente_id = c.id
            LEFT JOIN profissionais p ON p.id = a.profissional_id
            LEFT JOIN agendamento_servicos ags
                ON ags.agendamento_id = a.id
                AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            WHERE a.data = ? AND a.empresa = ?
            GROUP BY a.id
            ORDER BY a.hora_inicio ASC
        """, (hoje, empresa)).fetchall()
        
        aniversariantes_raw = conn.execute("""
            SELECT nome, telefone, data_nascimento
            FROM clientes
            WHERE empresa = ?
              AND ativo = 1
              AND data_nascimento IS NOT NULL
              AND data_nascimento <> ''
              AND strftime('%m-%d', data_nascimento) = ?
            ORDER BY nome ASC
        """, (empresa, hoje_md)).fetchall()

        retornos_pendentes_raw = conn.execute("""
            SELECT
                ra.id,
                ra.data_retorno,
                ra.status,
                c.nome AS cliente_nome,
                c.telefone AS cliente_telefone
            FROM retorno_alertas ra
            JOIN clientes c
              ON c.id = ra.cliente_id
             AND c.empresa = ra.empresa
            WHERE ra.empresa = ?
              AND c.id NOT IN (
                SELECT cliente_id
                FROM crm_excluidos
                WHERE empresa = ?
              )
              AND ra.status IN ('AGUARDANDO', 'AGUARDANDO_RESPOSTA', 'NAO_RESPONDEU')
              AND ra.data_retorno <= date('now')
            ORDER BY ra.data_retorno ASC, ra.id ASC
            LIMIT 8
        """, (empresa, empresa)).fetchall()

        status_rows = conn.execute("""
            SELECT nome, cor
            FROM status_agendamento
            WHERE empresa = ?
              AND COALESCE(ativo, 1) = 1
        """, (empresa,)).fetchall()

        total_servicos = conn.execute("""
            SELECT COUNT(*) AS total
            FROM servicos
            WHERE empresa = ?
        """, (empresa,)).fetchone()["total"]

        total_clientes = conn.execute("""
            SELECT COUNT(*) AS total
            FROM clientes
            WHERE empresa = ?
              AND COALESCE(ativo, 1) = 1
        """, (empresa,)).fetchone()["total"]

        total_profissionais = conn.execute("""
            SELECT COUNT(*) AS total
            FROM profissionais
            WHERE empresa = ?
        """, (empresa,)).fetchone()["total"]

        total_agendamentos = conn.execute("""
            SELECT COUNT(*) AS total
            FROM agendamentos
            WHERE empresa = ?
        """, (empresa,)).fetchone()["total"]

        horario_configurado = conn.execute("""
            SELECT 1 AS ok
            FROM agenda_configuracoes
            WHERE empresa = ?
            LIMIT 1
        """, (empresa,)).fetchone()

    show_onboarding_tutorial = bool(tutorial_row) and int(tutorial_row["viu_tutorial_init"] or 0) == 0

    aniversariantes = []
    for row in aniversariantes_raw or []:
        data_nasc = row["data_nascimento"]
        data_fmt = data_nasc
        if data_nasc:
            try:
                data_fmt = datetime.strptime(data_nasc, "%Y-%m-%d").strftime("%d/%m")
            except Exception:
                data_fmt = data_nasc
        aniversariantes.append({
            "nome": row["nome"],
            "telefone": row["telefone"],
            "data_nascimento": data_fmt,
        })

    retornos_pendentes = []
    for row in retornos_pendentes_raw or []:
        data_retorno = (row["data_retorno"] or "").strip()
        data_fmt = data_retorno
        atraso_dias = None
        if data_retorno:
            try:
                dt_retorno = datetime.strptime(data_retorno[:10], "%Y-%m-%d").date()
                data_fmt = dt_retorno.strftime("%d/%m")
                atraso_dias = (hoje_data - dt_retorno).days
            except Exception:
                data_fmt = data_retorno
        retornos_pendentes.append({
            "id": row["id"],
            "cliente_nome": row["cliente_nome"],
            "cliente_telefone": row["cliente_telefone"],
            "status": row["status"],
            "data_retorno": data_fmt,
            "atraso_dias": atraso_dias,
        })

    status_cores = {}
    for row in status_rows or []:
        nome = (row["nome"] or "").strip().lower()
        cor = (row["cor"] or "").strip()
        if not nome or not re.fullmatch(r"#[0-9a-fA-F]{6}", cor):
            continue
        status_cores[nome] = {
            "bg": cor,
            "fg": _texto_contraste_hex(cor),
        }

    onboarding_steps = [
        {
            "id": "servico",
            "label": "Criar primeiro servi\u00e7o",
            "done": total_servicos > 0,
            "url": url_for("servicos_novo"),
        },
        {
            "id": "cliente",
            "label": "Cadastrar primeiro cliente",
            "done": total_clientes > 0,
            "url": url_for("addcliente"),
        },
        {
            "id": "profissional",
            "label": "Cadastrar um profissional",
            "done": total_profissionais > 0,
            "url": url_for("config_profissionais"),
        },
        {
            "id": "horario",
            "label": "Definir hor\u00e1rio de atendimento",
            "done": bool(horario_configurado),
            "url": url_for("config_horarios"),
        },
        {
            "id": "agendamento",
            "label": "Fazer primeiro agendamento",
            "done": total_agendamentos > 0,
            "url": url_for("agenda"),
        },
    ]
    onboarding_done = sum(1 for step in onboarding_steps if step["done"])
    onboarding_total = len(onboarding_steps)

    permissoes_usuario = obter_permissoes_usuario(usuario_id)
    onboarding_total_view = onboarding_total
    onboarding_done_view = onboarding_done
    if not permissoes_usuario.get("servicos"):
        onboarding_total_view -= 1
        onboarding_done_view += 1
    if not permissoes_usuario.get("clientes"):
        onboarding_total_view -= 1
        onboarding_done_view += 1
    if not permissoes_usuario.get("profissionais"):
        onboarding_total_view -= 1
        onboarding_done_view += 1
    if not permissoes_usuario.get("configuracoes"):
        onboarding_total_view -= 1
        onboarding_done_view += 1
    if not permissoes_usuario.get("agenda"):
        onboarding_total_view -= 1
        onboarding_done_view += 1

    show_onboarding_card = True
    onboarding_concluido_em_txt = ""
    if tutorial_row and tutorial_row["onboarding_concluido_em"]:
        onboarding_concluido_em_txt = str(tutorial_row["onboarding_concluido_em"]).strip()

    onboarding_concluido = onboarding_total_view > 0 and onboarding_done_view >= onboarding_total_view
    if onboarding_concluido:
        concluido_em = _parse_sqlite_dt(onboarding_concluido_em_txt)
        if not concluido_em:
            with conectar() as conn:
                conn.execute("""
                    UPDATE usuarios
                    SET onboarding_concluido_em = datetime('now')
                    WHERE id = ? AND empresa = ?
                """, (usuario_id, empresa))
                conn.commit()
        else:
            show_onboarding_card = (datetime.utcnow() - concluido_em) < timedelta(hours=24)
    elif onboarding_concluido_em_txt:
        with conectar() as conn:
            conn.execute("""
                UPDATE usuarios
                SET onboarding_concluido_em = NULL
                WHERE id = ? AND empresa = ?
            """, (usuario_id, empresa))
            conn.commit()

    link_agendamento = url_for("agendamento_online", _external=True, empresa=empresa)
    link_cliente_portal = url_for("cliente_portal_login", _external=True, empresa=empresa)
    try:
        with conectar() as conn:
            pendentes = conn.execute("""
                SELECT COUNT(*) AS total
                FROM agendamento_solicitacoes
                WHERE empresa = ? AND status = 'PENDENTE'
            """, (empresa,)).fetchone()
            if pendentes and int(pendentes["total"] or 0) > 0:
                session["show_daily_notification_card"] = True
    except Exception:
        pass

    # Agora passamos a lista 'compromissos' para o HTML
    return render_template(
        "init.html",
        compromissos=compromissos,
        aniversariantes=aniversariantes,
        retornos_pendentes=retornos_pendentes,
        status_cores=status_cores,
        onboarding_steps=onboarding_steps,
        onboarding_done=onboarding_done,
        onboarding_total=onboarding_total,
        show_onboarding_card=show_onboarding_card,
        show_onboarding_tutorial=show_onboarding_tutorial,
        link_agendamento=link_agendamento,
        link_cliente_portal=link_cliente_portal,
        show_init_loader=show_init_loader
    )


# =========================
# AGENDAMENTO ONLINE (PUBLICO)
# =========================
@app.route("/agendamento-online")
def agendamento_online():
    empresa = (request.args.get("empresa") or "").strip()
    empresa_dados = None

    if empresa:
        with conectar() as conn:
            empresa_dados = conn.execute("""
                SELECT nome_fantasia, telefone, endereco, numero, bairro, cidade, estado, logo
                FROM empresa_dados
                WHERE empresa = ?
            """, (empresa,)).fetchone()

    return render_template(
        "agendamento_online.html",
        empresa=empresa or "",
        empresa_dados=dict(empresa_dados) if empresa_dados else None
    )


@app.route("/api/public/agendamento/dados")
def api_public_agendamento_dados():
    empresa = (request.args.get("empresa") or "").strip()
    if not empresa:
        return {"erro": "Empresa nao informada."}, 400

    with conectar() as conn:
        empresa_ok = conn.execute(
            "SELECT 1 FROM usuarios WHERE empresa = ? LIMIT 1",
            (empresa,)
        ).fetchone()
        if not empresa_ok:
            return {"erro": "Empresa nao encontrada."}, 404

        dados_empresa = conn.execute("""
            SELECT nome_fantasia, telefone, endereco, numero, bairro, cidade, estado, logo
            FROM empresa_dados
            WHERE empresa = ?
        """, (empresa,)).fetchone()

        servicos = conn.execute("""
            SELECT id, nome, valor, duracao
            FROM servicos
            WHERE empresa = ?
            ORDER BY nome
        """, (empresa,)).fetchall()

        profissionais = conn.execute("""
            SELECT id, nome, funcao, foto
            FROM profissionais
            WHERE empresa = ?
            ORDER BY nome
        """, (empresa,)).fetchall()

    return {
        "empresa": empresa,
        "empresa_dados": dict(dados_empresa) if dados_empresa else None,
        "servicos": [dict(s) for s in servicos],
        "profissionais": [dict(p) for p in profissionais]
    }


@app.route("/api/public/agendamento/clientes")
def api_public_agendamento_clientes():
    empresa = (request.args.get("empresa") or "").strip()
    q = (request.args.get("q") or "").strip()
    if not empresa or not q:
        return {"erro": "Parametros obrigatorios ausentes."}, 400
    q_norm = " ".join(q.split())

    def mascarar_numero(numero):
        if not numero:
            return ""
        digits_seen = 0
        chars = list(numero)
        for i in range(len(chars) - 1, -1, -1):
            if chars[i].isdigit():
                digits_seen += 1
                if digits_seen > 4:
                    chars[i] = "*"
        return "".join(chars)

    with conectar() as conn:
        empresa_ok = conn.execute(
            "SELECT 1 FROM usuarios WHERE empresa = ? LIMIT 1",
            (empresa,)
        ).fetchone()
        if not empresa_ok:
            return {"erro": "Empresa nao encontrada."}, 404

        like = f"%{q_norm}%"
        rows = conn.execute("""
            SELECT id, nome, telefone
            FROM clientes
            WHERE empresa = ? AND ativo = 1 AND UPPER(nome) LIKE UPPER(?)
            ORDER BY nome
            LIMIT 10
        """, (empresa, like)).fetchall()

    clientes = []
    for r in rows:
        item = dict(r)
        item["telefone"] = mascarar_numero(item.get("telefone"))
        clientes.append(item)

    return {"clientes": clientes}


@app.route("/api/tutorial/init/concluir", methods=["POST"])
@login_required
def api_tutorial_init_concluir():
    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")
    if not usuario_id or not empresa:
        return {"erro": "Sessao invalida."}, 401

    payload = request.get_json(silent=True) or {}
    acao = (payload.get("acao") or "").strip().lower()
    if acao not in {"concluir", "pular"}:
        acao = "concluir"

    with conectar() as conn:
        conn.execute("""
            UPDATE usuarios
            SET viu_tutorial_init = 1
            WHERE id = ? AND empresa = ?
        """, (usuario_id, empresa))
        conn.commit()

    return {"ok": True, "acao": acao}


@app.route("/api/tutorial/init/reiniciar", methods=["POST"])
@login_required
def api_tutorial_init_reiniciar():
    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")
    if not usuario_id or not empresa:
        return {"erro": "Sessao invalida."}, 401

    with conectar() as conn:
        conn.execute("""
            UPDATE usuarios
            SET viu_tutorial_init = 0
            WHERE id = ? AND empresa = ?
        """, (usuario_id, empresa))
        conn.commit()

    return {"ok": True}


@app.route("/api/qr")
@login_required
def api_qr():
    data = (request.args.get("data") or "").strip()
    size = (request.args.get("size") or "160").strip()
    name = (request.args.get("name") or "qrcode").strip()
    if not data:
        return {"erro": "Dados ausentes."}, 400
    try:
        size_int = int(size)
        size_int = max(80, min(512, size_int))
    except Exception:
        size_int = 160

    try:
        qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size={size_int}x{size_int}&data={quote(data)}"
        resp = requests.get(qr_url, timeout=8)
        if resp.status_code != 200:
            return {"erro": "Falha ao gerar QR Code."}, 502
        saida = make_response(resp.content)
        saida.headers["Content-Type"] = "image/png"
        if (request.args.get("download") or "").strip() == "1":
            safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "-", name).strip("-") or "qrcode"
            saida.headers["Content-Disposition"] = f'attachment; filename="{safe_name}.png"'
        return saida
    except Exception:
        return {"erro": "Falha ao gerar QR Code."}, 500


@app.route("/api/public/agendamento/horarios")
def api_public_agendamento_horarios():
    empresa = (request.args.get("empresa") or "").strip()
    data_ag = (request.args.get("data") or "").strip()
    servico_id = request.args.get("servico_id")
    profissional_id = request.args.get("profissional_id")

    if not empresa or not data_ag or not servico_id or not profissional_id:
        return {"erro": "Parametros obrigatorios ausentes."}, 400

    hoje = date.today().strftime("%Y-%m-%d")
    if data_ag < hoje:
        return {"erro": "Data invalida."}, 400

    dia_semana = int(
        sqlite3.connect(":memory:")
        .execute("SELECT strftime('%w', ?)", (data_ag,))
        .fetchone()[0]
    )

    horarios, intervalos = obter_horarios_empresa(empresa)
    intervalo_agenda = obter_intervalo_agenda_empresa(empresa)
    horario_dia = next((h for h in horarios if h["dia_semana"] == dia_semana), None)

    if not horario_dia or horario_dia["fechado"]:
        return {"fechado": True, "horarios": [], "intervalo_agenda": intervalo_agenda}

    with conectar() as conn:
        servico = conn.execute("""
            SELECT duracao
            FROM servicos
            WHERE empresa = ? AND id = ?
        """, (empresa, servico_id)).fetchone()

        if not servico:
            return {"erro": "Servico invalido."}, 400

        agendamentos = conn.execute("""
            SELECT hora_inicio, hora_fim
            FROM agendamentos
            WHERE empresa = ? AND profissional_id = ? AND data = ?
        """, (empresa, profissional_id, data_ag)).fetchall()

    duracao = parse_duracao_minutos(servico["duracao"])
    if not duracao:
        return {"erro": "Duracao invalida."}, 400

    inicio_min = _hora_para_minutos(horario_dia["hora_inicio"])
    fim_min = _hora_para_minutos(horario_dia["hora_fim"])
    intervalos_dia = [i for i in intervalos if i["dia_semana"] == dia_semana]
    ocupados = [(_hora_para_minutos(a["hora_inicio"]), _hora_para_minutos(a["hora_fim"])) for a in agendamentos]

    horarios_disponiveis = []
    passo = intervalo_agenda
    for inicio in range(inicio_min, fim_min - duracao + 1, passo):
        fim = inicio + duracao

        if fim > fim_min:
            continue

        bloqueado = False
        for inter in intervalos_dia:
            if _intervalo_sobrepoe(inicio, fim, _hora_para_minutos(inter["inicio"]), _hora_para_minutos(inter["fim"])):
                bloqueado = True
                break
        if bloqueado:
            continue

        for ag_inicio, ag_fim in ocupados:
            if _intervalo_sobrepoe(inicio, fim, ag_inicio, ag_fim):
                bloqueado = True
                break
        if bloqueado:
            continue

        horarios_disponiveis.append(_minutos_para_hora(inicio))

    return {"fechado": False, "horarios": horarios_disponiveis, "intervalo_agenda": intervalo_agenda}


@app.route("/api/public/agendamento", methods=["POST"])
def api_public_agendamento():
    data = request.get_json() or {}
    empresa = (data.get("empresa") or "").strip()
    cliente_id = data.get("cliente_id")
    servico_id = data.get("servico_id")
    profissional_id = data.get("profissional_id")
    data_ag = (data.get("data") or "").strip()
    hora_inicio = (data.get("hora_inicio") or "").strip()

    if not empresa or not cliente_id or not servico_id or not profissional_id or not data_ag or not hora_inicio:
        return {"erro": "Preencha todos os campos obrigatorios."}, 400

    hoje = date.today().strftime("%Y-%m-%d")
    if data_ag < hoje:
        return {"erro": "Data invalida."}, 400

    dia_semana = int(
        sqlite3.connect(":memory:")
        .execute("SELECT strftime('%w', ?)", (data_ag,))
        .fetchone()[0]
    )

    horarios, intervalos = obter_horarios_empresa(empresa)
    intervalo_agenda = obter_intervalo_agenda_empresa(empresa)
    horario_dia = next((h for h in horarios if h["dia_semana"] == dia_semana), None)
    if not horario_dia or horario_dia["fechado"]:
        return {"erro": "Dia fechado."}, 400

    hora_inicio = ajustar_hora_inicio_para_intervalo(hora_inicio, intervalo_agenda)

    if not (horario_dia["hora_inicio"] <= hora_inicio < horario_dia["hora_fim"]):
        return {"erro": "Fora do horario de atendimento."}, 400

    with conectar() as conn:
        empresa_ok = conn.execute(
            "SELECT 1 FROM usuarios WHERE empresa = ? LIMIT 1",
            (empresa,)
        ).fetchone()
        if not empresa_ok:
            return {"erro": "Empresa nao encontrada."}, 404

        servico = conn.execute("""
            SELECT id, duracao
            FROM servicos
            WHERE empresa = ? AND id = ?
        """, (empresa, servico_id)).fetchone()
        if not servico:
            return {"erro": "Servico invalido."}, 400

        profissional = conn.execute("""
            SELECT id, nome
            FROM profissionais
            WHERE empresa = ? AND id = ?
        """, (empresa, profissional_id)).fetchone()
        if not profissional:
            return {"erro": "Profissional invalido."}, 400

        cliente = conn.execute("""
            SELECT id, nome, telefone
            FROM clientes
            WHERE id = ? AND empresa = ? AND ativo = 1
        """, (cliente_id, empresa)).fetchone()
        if not cliente:
            return {"erro": "Cliente nao encontrado."}, 404

        total_duracao = parse_duracao_minutos(servico["duracao"])
        if not total_duracao:
            return {"erro": "Duracao invalida."}, 400
        hora_fim = calcular_hora_fim(hora_inicio, total_duracao)

        if hora_fim > horario_dia["hora_fim"]:
            return {"erro": "Fora do horario de atendimento."}, 400

        for i in intervalos:
            if i["dia_semana"] == dia_semana:
                if i["inicio"] < hora_fim and hora_inicio < i["fim"]:
                    return {"erro": "Horario em intervalo."}, 400

        conflitos = conn.execute("""
            SELECT hora_inicio, hora_fim
            FROM agendamentos
            WHERE empresa = ? AND profissional_id = ? AND data = ?
        """, (empresa, profissional_id, data_ag)).fetchall()

        novo_inicio = _hora_para_minutos(hora_inicio)
        novo_fim = _hora_para_minutos(hora_fim)
        for c in conflitos:
            if _intervalo_sobrepoe(
                novo_inicio, novo_fim,
                _hora_para_minutos(c["hora_inicio"]),
                _hora_para_minutos(c["hora_fim"])
            ):
                return {"erro": "Horario indisponivel."}, 400

        solicitacao_existente = conn.execute("""
            SELECT id
            FROM agendamento_solicitacoes
            WHERE empresa = ?
              AND profissional_id = ?
              AND data = ?
              AND hora_inicio = ?
              AND status = 'PENDENTE'
            LIMIT 1
        """, (empresa, profissional_id, data_ag, hora_inicio)).fetchone()
        if solicitacao_existente:
            return {"erro": "Ja existe solicitacao pendente para este horario."}, 400

        cursor = conn.execute("""
            INSERT INTO agendamento_solicitacoes
            (empresa, cliente_id, servico_id, profissional_id, data, hora_inicio, hora_fim, status, origem)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDENTE', 'ONLINE')
        """, (
            empresa,
            cliente_id,
            servico_id,
            profissional_id,
            data_ag,
            hora_inicio,
            hora_fim
        ))
        solicitacao_id = cursor.lastrowid
        conn.commit()

    criar_notificacao_solicitacao_agendamento(
        empresa=empresa,
        solicitacao_id=solicitacao_id,
        cliente_nome=cliente["nome"],
        data_ag=data_ag,
        hora_inicio=hora_inicio,
        profissional_nome=profissional["nome"] if profissional else "Profissional"
    )

    return {"ok": True, "status": "pendente", "solicitacao_id": solicitacao_id}


# =========================
# PORTAL DO CLIENTE
# =========================
@app.route("/cliente/<empresa>", methods=["GET", "POST"])
def cliente_portal_login(empresa):
    empresa = (empresa or "").strip()
    if not empresa:
        return render_template("cliente_login.html", empresa="", empresa_dados=None, erro="Link invalido.")

    with conectar() as conn:
        empresa_ok = conn.execute(
            "SELECT 1 FROM usuarios WHERE empresa = ? LIMIT 1",
            (empresa,)
        ).fetchone()
    if not empresa_ok:
        return render_template("cliente_login.html", empresa=empresa, empresa_dados=None, erro="Empresa nao encontrada.")

    if (
        session.get("cliente_portal_id")
        and session.get("cliente_portal_empresa") == empresa
        and not _cliente_portal_sessao_expirada()
    ):
        _atualizar_sessao_cliente_portal()
        return redirect(url_for("cliente_portal_home", empresa=empresa))
    if session.get("cliente_portal_empresa") == empresa and _cliente_portal_sessao_expirada():
        _limpar_sessao_cliente_portal()

    empresa_dados = None
    with conectar() as conn:
        empresa_dados = conn.execute("""
            SELECT nome_fantasia, telefone, endereco, numero, bairro, cidade, estado, logo
            FROM empresa_dados
            WHERE empresa = ?
        """, (empresa,)).fetchone()

    erro = ""
    if request.method == "POST":
        nome = " ".join((request.form.get("nome") or "").split())
        telefone = (request.form.get("telefone") or "").strip()
        if not nome or not telefone:
            erro = "Informe nome completo e telefone."
        else:
            telefone_dig = _somente_digitos(telefone)
            with conectar() as conn:
                rows = conn.execute("""
                    SELECT id, nome, telefone
                    FROM clientes
                    WHERE empresa = ? AND ativo = 1 AND UPPER(nome) = UPPER(?)
                """, (empresa, nome)).fetchall()
            cliente_ok = None
            for r in rows:
                if _somente_digitos(r["telefone"]) == telefone_dig:
                    cliente_ok = r
                    break
            if not cliente_ok:
                erro = "Cliente nao encontrado. Verifique nome e telefone ou solicite cadastro ao estabelecimento."
            else:
                session["cliente_portal_id"] = int(cliente_ok["id"])
                session["cliente_portal_empresa"] = empresa
                session["cliente_portal_nome"] = (cliente_ok["nome"] or "").strip()
                session["cliente_portal_telefone"] = (cliente_ok["telefone"] or "").strip()
                _atualizar_sessao_cliente_portal()
                return redirect(url_for("cliente_portal_home", empresa=empresa))

    return render_template(
        "cliente_login.html",
        empresa=empresa,
        empresa_dados=dict(empresa_dados) if empresa_dados else None,
        erro=erro
    )


@app.route("/cliente/<empresa>/portal")
@cliente_portal_required
def cliente_portal_home(empresa):
    empresa_dados = None
    with conectar() as conn:
        empresa_dados = conn.execute("""
            SELECT nome_fantasia, telefone, endereco, numero, bairro, cidade, estado, logo
            FROM empresa_dados
            WHERE empresa = ?
        """, (empresa,)).fetchone()

    return render_template(
        "cliente_portal.html",
        empresa=empresa,
        empresa_dados=dict(empresa_dados) if empresa_dados else None,
        cliente_nome=session.get("cliente_portal_nome") or ""
    )


@app.route("/cliente/<empresa>/agendar")
@cliente_portal_required
def cliente_portal_agendar(empresa):
    empresa_dados = None
    with conectar() as conn:
        empresa_dados = conn.execute("""
            SELECT nome_fantasia, telefone, endereco, numero, bairro, cidade, estado, logo
            FROM empresa_dados
            WHERE empresa = ?
        """, (empresa,)).fetchone()

    return render_template(
        "agendamento_online.html",
        empresa=empresa,
        empresa_dados=dict(empresa_dados) if empresa_dados else None,
        cliente_portal=True,
        cliente_portal_id=session.get("cliente_portal_id"),
        cliente_portal_nome=session.get("cliente_portal_nome") or ""
    )


@app.route("/cliente/<empresa>/agendamentos")
@cliente_portal_required
def cliente_portal_agendamentos(empresa):
    empresa_dados = None
    with conectar() as conn:
        empresa_dados = conn.execute("""
            SELECT nome_fantasia, telefone, endereco, numero, bairro, cidade, estado, logo
            FROM empresa_dados
            WHERE empresa = ?
        """, (empresa,)).fetchone()

    return render_template(
        "cliente_agendamentos.html",
        empresa=empresa,
        empresa_dados=dict(empresa_dados) if empresa_dados else None,
        cliente_nome=session.get("cliente_portal_nome") or ""
    )


@app.route("/cliente/<empresa>/logout", methods=["POST"])
@cliente_portal_required
def cliente_portal_logout(empresa):
    _limpar_sessao_cliente_portal()
    return redirect(url_for("cliente_portal_login", empresa=empresa))


@app.route("/api/cliente/agendamentos")
@cliente_portal_required
def api_cliente_agendamentos():
    empresa = session.get("cliente_portal_empresa")
    cliente_id = session.get("cliente_portal_id")
    hoje = date.today().strftime("%Y-%m-%d")

    status_map = {
        "AGENDADO": "Agendado",
        "CONFIRMADO": "Confirmado",
        "ATENDIDO": "Atendido",
        "CONCLUIDO": "Atendido",
        "FINALIZADO": "Atendido",
        CHECKIN_STATUS: "Check-in",
        CHECKIN_STATUS_EXPIRADO: "Check-in expirado"
    }

    with conectar() as conn:
        atualizar_checkins_expirados(conn, empresa)
        rows = conn.execute("""
            SELECT
                a.id,
                a.data,
                a.hora_inicio,
                a.status,
                a.checkin_status,
                a.checkin_at,
                a.checkin_expira_em,
                p.nome AS profissional,
                COALESCE(GROUP_CONCAT(s.nome, ' + '), '') AS servicos
            FROM agendamentos a
            LEFT JOIN profissionais p ON p.id = a.profissional_id
            LEFT JOIN agendamento_servicos ags
                ON ags.agendamento_id = a.id
                AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            WHERE a.empresa = ? AND a.cliente_id = ?
            GROUP BY a.id
            ORDER BY a.data ASC, a.hora_inicio ASC
        """, (empresa, cliente_id)).fetchall()

    agora = datetime.now()
    resposta = []
    for r in rows:
        status_raw = (r["status"] or "").strip()
        status_norm = status_raw.upper()
        checkin_status = (r["checkin_status"] or "").strip()
        checkin_at = r["checkin_at"]
        checkin_expira_em = r["checkin_expira_em"]

        try:
            dt_ag = datetime.strptime(f"{r['data']} {r['hora_inicio']}", "%Y-%m-%d %H:%M")
            if dt_ag + timedelta(hours=24) < agora:
                continue
        except Exception:
            dt_ag = None
        pode_checkin = False

        if status_norm in {"ATENDIDO", "CONCLUIDO", "FINALIZADO"} or "ATEND" in status_norm or "CONCL" in status_norm:
            checkin_status = ""
            checkin_at = None
            checkin_expira_em = None
        elif r["data"] == hoje and ("AGEND" in status_norm or "CONFIRM" in status_norm) and not checkin_status:
            try:
                dt_ref = dt_ag or datetime.strptime(f"{r['data']} {r['hora_inicio']}", "%Y-%m-%d %H:%M")
                janela_inicio = dt_ref - timedelta(minutes=CHECKIN_ANTECEDENCIA_MINUTOS)
                limite = dt_ref + timedelta(minutes=CHECKIN_VALIDADE_MINUTOS)
                if janela_inicio <= agora <= limite:
                    pode_checkin = True
            except Exception:
                pode_checkin = False

        resposta.append({
            "id": r["id"],
            "data": r["data"],
            "hora_inicio": r["hora_inicio"],
            "servicos": r["servicos"] or "-",
            "profissional": r["profissional"] or "-",
            "status": status_raw or "-",
            "status_label": status_map.get(status_raw, status_raw or "-"),
            "checkin_status": checkin_status,
            "checkin_at": checkin_at,
            "checkin_expira_em": checkin_expira_em,
            "pode_checkin": pode_checkin
        })

    return {"agendamentos": resposta}


@app.route("/api/cliente/checkin", methods=["POST"])
@cliente_portal_required
def api_cliente_checkin():
    empresa = session.get("cliente_portal_empresa")
    cliente_id = session.get("cliente_portal_id")
    data = request.get_json(silent=True) or {}
    agendamento_id = data.get("agendamento_id")

    try:
        agendamento_id = int(agendamento_id)
    except Exception:
        return {"erro": "Agendamento invalido."}, 400

    with conectar() as conn:
        atualizar_checkins_expirados(conn, empresa)
        ag = conn.execute("""
            SELECT id, data, hora_inicio, status, checkin_status
            FROM agendamentos
            WHERE id = ? AND empresa = ? AND cliente_id = ?
            LIMIT 1
        """, (agendamento_id, empresa, cliente_id)).fetchone()

        if not ag:
            return {"erro": "Agendamento nao encontrado."}, 404

        hoje = date.today().strftime("%Y-%m-%d")
        if ag["data"] != hoje:
            return {"erro": "Check-in permitido apenas no dia do agendamento."}, 400

        status_norm = (ag["status"] or "").strip().upper()
        if not ("AGEND" in status_norm or "CONFIRM" in status_norm):
            return {"erro": "Agendamento nao esta disponivel para check-in."}, 400

        if ag["checkin_status"]:
            return {"erro": "Check-in ja realizado."}, 400

        try:
            dt_ag = datetime.strptime(f"{ag['data']} {ag['hora_inicio']}", "%Y-%m-%d %H:%M")
        except Exception:
            return {"erro": "Horario invalido."}, 400

        agora = datetime.now()
        janela_inicio = dt_ag - timedelta(minutes=CHECKIN_ANTECEDENCIA_MINUTOS)
        limite = dt_ag + timedelta(minutes=CHECKIN_VALIDADE_MINUTOS)
        if agora < janela_inicio:
            return {"erro": f"Check-in liberado apenas {CHECKIN_ANTECEDENCIA_MINUTOS} minutos antes do horario."}, 400
        if agora > limite:
            return {"erro": "Horario limite para check-in foi excedido."}, 400

        checkin_at = datetime.now()
        checkin_expira = checkin_at + timedelta(minutes=CHECKIN_VALIDADE_MINUTOS)
        checkin_at_txt = checkin_at.strftime("%Y-%m-%d %H:%M:%S")
        checkin_expira_txt = checkin_expira.strftime("%Y-%m-%d %H:%M:%S")

        conn.execute("""
            UPDATE agendamentos
            SET status = ?, checkin_status = ?, checkin_at = ?, checkin_expira_em = ?
            WHERE id = ? AND empresa = ? AND cliente_id = ?
        """, (
            CHECKIN_STATUS,
            CHECKIN_STATUS,
            checkin_at_txt,
            checkin_expira_txt,
            agendamento_id,
            empresa,
            cliente_id
        ))
        conn.commit()

    return {
        "ok": True,
        "checkin_status": CHECKIN_STATUS,
        "checkin_at": checkin_at_txt,
        "checkin_expira_em": checkin_expira_txt
    }


@app.route("/api/cliente/agendamento", methods=["POST"])
@cliente_portal_required
def api_cliente_agendamento():
    data = request.get_json() or {}
    empresa = session.get("cliente_portal_empresa")
    cliente_id = session.get("cliente_portal_id")
    servico_id = data.get("servico_id")
    profissional_id = data.get("profissional_id")
    data_ag = (data.get("data") or "").strip()
    hora_inicio = (data.get("hora_inicio") or "").strip()

    if not empresa or not cliente_id or not servico_id or not profissional_id or not data_ag or not hora_inicio:
        return {"erro": "Preencha todos os campos obrigatorios."}, 400

    hoje = date.today().strftime("%Y-%m-%d")
    if data_ag < hoje:
        return {"erro": "Data invalida."}, 400

    dia_semana = int(
        sqlite3.connect(":memory:")
        .execute("SELECT strftime('%w', ?)", (data_ag,))
        .fetchone()[0]
    )

    horarios, intervalos = obter_horarios_empresa(empresa)
    intervalo_agenda = obter_intervalo_agenda_empresa(empresa)
    horario_dia = next((h for h in horarios if h["dia_semana"] == dia_semana), None)
    if not horario_dia or horario_dia["fechado"]:
        return {"erro": "Dia fechado."}, 400

    hora_inicio = ajustar_hora_inicio_para_intervalo(hora_inicio, intervalo_agenda)

    if not (horario_dia["hora_inicio"] <= hora_inicio < horario_dia["hora_fim"]):
        return {"erro": "Fora do horario de atendimento."}, 400

    with conectar() as conn:
        servico = conn.execute("""
            SELECT id, duracao
            FROM servicos
            WHERE empresa = ? AND id = ?
        """, (empresa, servico_id)).fetchone()
        if not servico:
            return {"erro": "Servico invalido."}, 400

        profissional = conn.execute("""
            SELECT id, nome
            FROM profissionais
            WHERE empresa = ? AND id = ?
        """, (empresa, profissional_id)).fetchone()
        if not profissional:
            return {"erro": "Profissional invalido."}, 400

        cliente = conn.execute("""
            SELECT id, nome, telefone
            FROM clientes
            WHERE id = ? AND empresa = ? AND ativo = 1
        """, (cliente_id, empresa)).fetchone()
        if not cliente:
            return {"erro": "Cliente nao encontrado."}, 404

        total_duracao = parse_duracao_minutos(servico["duracao"])
        if not total_duracao:
            return {"erro": "Duracao invalida."}, 400
        hora_fim = calcular_hora_fim(hora_inicio, total_duracao)

        if hora_fim > horario_dia["hora_fim"]:
            return {"erro": "Fora do horario de atendimento."}, 400

        for i in intervalos:
            if i["dia_semana"] == dia_semana:
                if i["inicio"] < hora_fim and hora_inicio < i["fim"]:
                    return {"erro": "Horario em intervalo."}, 400

        conflitos = conn.execute("""
            SELECT hora_inicio, hora_fim
            FROM agendamentos
            WHERE empresa = ? AND profissional_id = ? AND data = ?
        """, (empresa, profissional_id, data_ag)).fetchall()

        novo_inicio = _hora_para_minutos(hora_inicio)
        novo_fim = _hora_para_minutos(hora_fim)
        for c in conflitos:
            if _intervalo_sobrepoe(
                novo_inicio, novo_fim,
                _hora_para_minutos(c["hora_inicio"]),
                _hora_para_minutos(c["hora_fim"])
            ):
                return {"erro": "Horario indisponivel."}, 400

        solicitacao_existente = conn.execute("""
            SELECT id
            FROM agendamento_solicitacoes
            WHERE empresa = ?
              AND profissional_id = ?
              AND data = ?
              AND hora_inicio = ?
              AND status = 'PENDENTE'
            LIMIT 1
        """, (empresa, profissional_id, data_ag, hora_inicio)).fetchone()
        if solicitacao_existente:
            return {"erro": "Ja existe solicitacao pendente para este horario."}, 400

        cursor = conn.execute("""
            INSERT INTO agendamento_solicitacoes
            (empresa, cliente_id, servico_id, profissional_id, data, hora_inicio, hora_fim, status, origem)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDENTE', 'ONLINE')
        """, (
            empresa,
            cliente_id,
            servico_id,
            profissional_id,
            data_ag,
            hora_inicio,
            hora_fim
        ))
        solicitacao_id = cursor.lastrowid
        conn.commit()

    criar_notificacao_solicitacao_agendamento(
        empresa=empresa,
        solicitacao_id=solicitacao_id,
        cliente_nome=cliente["nome"],
        data_ag=data_ag,
        hora_inicio=hora_inicio,
        profissional_nome=profissional["nome"] if profissional else "Profissional"
    )

    return {"ok": True, "status": "pendente", "solicitacao_id": solicitacao_id}


@app.route("/api/agenda/solicitacoes/pendentes")
@login_required
def api_agenda_solicitacoes_pendentes():
    empresa = session["empresa"]
    limite = request.args.get("limit", "5")
    try:
        limite = max(1, min(20, int(limite)))
    except Exception:
        limite = 5

    with conectar() as conn:
        rows = conn.execute("""
            SELECT
                s.id,
                s.data,
                s.hora_inicio,
                s.hora_fim,
                s.cliente_id,
                s.profissional_id,
                s.servico_id,
                c.nome AS cliente_nome,
                p.nome AS profissional_nome,
                sv.nome AS servico_nome,
                s.criado_em
            FROM agendamento_solicitacoes s
            JOIN clientes c ON c.id = s.cliente_id AND c.empresa = s.empresa
            JOIN profissionais p ON p.id = s.profissional_id AND p.empresa = s.empresa
            JOIN servicos sv ON sv.id = s.servico_id AND sv.empresa = s.empresa
            WHERE s.empresa = ?
              AND s.status = 'PENDENTE'
            ORDER BY s.criado_em ASC
            LIMIT ?
        """, (empresa, limite)).fetchall()

    return {"solicitacoes": [dict(r) for r in rows]}


@app.route("/api/agenda/solicitacoes/<int:solicitacao_id>/confirmar", methods=["POST"])
@login_required
def api_agenda_confirmar_solicitacao(solicitacao_id):
    empresa = session["empresa"]
    usuario_id = session.get("usuario_id")

    with conectar() as conn:
        s = conn.execute("""
            SELECT *
            FROM agendamento_solicitacoes
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (solicitacao_id, empresa)).fetchone()
        if not s:
            return {"erro": "Solicitacao nao encontrada."}, 404
        if (s["status"] or "").upper() != "PENDENTE":
            return {"erro": "Solicitacao ja processada."}, 400

        data_ag = s["data"]
        hora_inicio = s["hora_inicio"]
        hora_fim = s["hora_fim"]
        profissional_id = s["profissional_id"]
        cliente_id = s["cliente_id"]
        servico_id = s["servico_id"]

        cliente_row = conn.execute("""
            SELECT nome, telefone
            FROM clientes
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (cliente_id, empresa)).fetchone()
        profissional_row = conn.execute("""
            SELECT nome
            FROM profissionais
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (profissional_id, empresa)).fetchone()
        servico_row = conn.execute("""
            SELECT nome
            FROM servicos
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (servico_id, empresa)).fetchone()

        dia_semana = int(
            sqlite3.connect(":memory:")
            .execute("SELECT strftime('%w', ?)", (data_ag,))
            .fetchone()[0]
        )

        horarios, intervalos = obter_horarios_empresa(empresa)
        horario_dia = next((h for h in horarios if h["dia_semana"] == dia_semana), None)
        if not horario_dia or horario_dia["fechado"]:
            return {"erro": "Dia fechado para este profissional."}, 400

        if not (horario_dia["hora_inicio"] <= hora_inicio < horario_dia["hora_fim"]):
            return {"erro": "Horario fora do atendimento."}, 400
        if hora_fim > horario_dia["hora_fim"]:
            return {"erro": "Horario fora do atendimento."}, 400

        for i in intervalos:
            if i["dia_semana"] == dia_semana and i["inicio"] < hora_fim and hora_inicio < i["fim"]:
                return {"erro": "Horario em intervalo."}, 400

        conflitos = conn.execute("""
            SELECT hora_inicio, hora_fim
            FROM agendamentos
            WHERE empresa = ? AND profissional_id = ? AND data = ?
        """, (empresa, profissional_id, data_ag)).fetchall()

        novo_inicio = _hora_para_minutos(hora_inicio)
        novo_fim = _hora_para_minutos(hora_fim)
        for c in conflitos:
            if _intervalo_sobrepoe(
                novo_inicio, novo_fim,
                _hora_para_minutos(c["hora_inicio"]),
                _hora_para_minutos(c["hora_fim"])
            ):
                return {"erro": "Horario ficou indisponivel. Atualize a agenda."}, 400

        cursor = conn.execute("""
            INSERT INTO agendamentos
            (cliente_id, servico_id, profissional_id, data, hora_inicio, hora_fim, status, empresa)
            VALUES (?, ?, ?, ?, ?, ?, 'AGENDADO', ?)
        """, (
            cliente_id,
            servico_id,
            profissional_id,
            data_ag,
            hora_inicio,
            hora_fim,
            empresa
        ))
        agendamento_id = cursor.lastrowid

        conn.execute("""
            INSERT OR IGNORE INTO agendamento_servicos
            (agendamento_id, servico_id, empresa)
            VALUES (?, ?, ?)
        """, (agendamento_id, servico_id, empresa))

        conn.execute("""
            UPDATE agendamento_solicitacoes
            SET status = 'CONFIRMADA',
                agendamento_id = ?,
                respondido_em = datetime('now'),
                respondido_por = ?
            WHERE id = ? AND empresa = ?
        """, (agendamento_id, usuario_id, solicitacao_id, empresa))
        conn.commit()

    marcar_notificacao_solicitacao_concluida(empresa, solicitacao_id)
    return {
        "ok": True,
        "agendamento_id": agendamento_id,
        "whatsapp": {
            "cliente": (cliente_row["nome"] if cliente_row else ""),
            "telefone": (cliente_row["telefone"] if cliente_row else ""),
            "servico": (servico_row["nome"] if servico_row else ""),
            "profissional": (profissional_row["nome"] if profissional_row else ""),
            "data": data_ag,
            "hora": hora_inicio
        }
    }

# =========================
# CLIENTES
# =========================
@app.route("/clientes")
@login_required
@permissao_pagina_required("clientes")
def clientes():
    empresa = session["empresa"]
    status = request.args.get("status", "ativos")

    with conectar() as conn:
        if status == "inativos":
            clientes = conn.execute("""
                SELECT * FROM clientes
                WHERE empresa = ? AND ativo = 0
                ORDER BY nome
            """, (empresa,)).fetchall()
        else:
            clientes = conn.execute("""
                SELECT * FROM clientes
                WHERE empresa = ? AND ativo = 1
                ORDER BY nome
            """, (empresa,)).fetchall()

    return render_template("clientes.html", clientes=clientes, status=status)


@app.route("/clientes/<int:id>")
@login_required
@permissao_pagina_required("clientes")
def cliente_perfil(id):
    empresa = session["empresa"]
    garantir_colunas_clientes_extra()
    garantir_coluna_foto_cliente()
    garantir_tabela_clientes_fotos()
    garantir_tabela_clientes_observacoes()

    def formatar_data_br(data_txt):
        if not data_txt:
            return None
        try:
            return datetime.strptime(data_txt[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
        except Exception:
            return data_txt

    def formatar_moeda_br(valor):
        try:
            valor_num = float(valor or 0)
        except Exception:
            valor_num = 0.0
        return f"R$ {valor_num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    with conectar() as conn:
        cliente = conn.execute("""
            SELECT id, nome, telefone, email, data_nascimento, endereco, foto, observacoes, criado_em
            FROM clientes
            WHERE id = ? AND empresa = ? AND ativo = 1
        """, (id, empresa)).fetchone()

        if not cliente:
            flash("Cliente nao encontrado.", "erro")
            return redirect(url_for("clientes"))

        agendamentos = conn.execute("""
            SELECT
                a.id,
                a.data,
                a.hora_inicio,
                a.status,
                p.nome AS profissional,
                COALESCE(GROUP_CONCAT(s.nome, ' + '), '') AS servicos,
                COALESCE(SUM(COALESCE(s.valor, 0)), 0) AS valor_total
            FROM agendamentos a
            LEFT JOIN profissionais p ON p.id = a.profissional_id
            LEFT JOIN agendamento_servicos ags
                ON ags.agendamento_id = a.id
                AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            WHERE a.cliente_id = ? AND a.empresa = ?
            GROUP BY a.id
            ORDER BY a.data DESC, a.hora_inicio DESC
            LIMIT 8
        """, (id, empresa)).fetchall()

        fotos = conn.execute("""
            SELECT id, arquivo
            FROM clientes_fotos
            WHERE cliente_id = ? AND empresa = ?
            ORDER BY id DESC
        """, (id, empresa)).fetchall()

        observacoes_lista = conn.execute("""
            SELECT id, observacao, usuario_nome, criado_em
            FROM clientes_observacoes
            WHERE cliente_id = ? AND empresa = ?
            ORDER BY id DESC
            LIMIT 12
        """, (id, empresa)).fetchall()

        status_ok = ("ATENDIDO", "CONCLUIDO", "FINALIZADO")

        pagamentos = conn.execute("""
            SELECT
                ch.id,
                ch.data_pagamento,
                ch.valor,
                ch.forma_pagamento,
                a.id AS agendamento_id,
                a.data,
                a.hora_inicio,
                p.nome AS profissional,
                COALESCE(GROUP_CONCAT(s.nome, ' + '), '') AS servicos
            FROM checkout ch
            JOIN agendamentos a
                ON a.id = ch.agendamento_id
                AND a.empresa = ch.empresa
            LEFT JOIN profissionais p ON p.id = a.profissional_id
            LEFT JOIN agendamento_servicos ags
                ON ags.agendamento_id = a.id
                AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            WHERE a.cliente_id = ? AND ch.empresa = ?
              AND UPPER(a.status) IN (?, ?, ?)
            GROUP BY ch.id
            ORDER BY ch.data_pagamento DESC
            LIMIT 8
        """, (id, empresa, *status_ok)).fetchall()

        pendentes = conn.execute("""
            SELECT
                a.id,
                a.data,
                a.hora_inicio,
                a.status,
                p.nome AS profissional,
                COALESCE(GROUP_CONCAT(s.nome, ' + '), '') AS servicos,
                COALESCE(SUM(COALESCE(s.valor, 0)), 0) AS valor_total
            FROM agendamentos a
            LEFT JOIN profissionais p ON p.id = a.profissional_id
            LEFT JOIN agendamento_servicos ags
                ON ags.agendamento_id = a.id
                AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            LEFT JOIN checkout ch
                ON ch.agendamento_id = a.id
                AND ch.empresa = a.empresa
            WHERE a.cliente_id = ? AND a.empresa = ? AND ch.id IS NULL
              AND UPPER(a.status) IN (?, ?, ?)
            GROUP BY a.id
            ORDER BY a.data DESC, a.hora_inicio DESC
            LIMIT 8
        """, (id, empresa, *status_ok)).fetchall()

        usuario_nome = conn.execute("""
            SELECT nome FROM usuarios WHERE id = ? AND empresa = ?
        """, (session["usuario_id"], empresa)).fetchone()

    telefone_raw = (cliente["telefone"] or "").strip()
    telefone_digits = re.sub(r"\D", "", telefone_raw)
    whatsapp_link = f"https://wa.me/55{telefone_digits}" if telefone_digits else None

    status_map = {
        "ATENDIDO": "Realizado",
        "CONCLUIDO": "Realizado",
        "FINALIZADO": "Realizado",
        "CANCELADO": "Cancelado",
        "CANCELADA": "Cancelado",
        "AGENDADO": "Agendado",
        "CONFIRMADO": "Agendado"
    }

    agendamentos_view = []
    for ag in agendamentos:
        status_raw = (ag["status"] or "").strip().upper()
        agendamentos_view.append({
            "data": formatar_data_br(ag["data"]),
            "hora": ag["hora_inicio"] or "-",
            "servicos": ag["servicos"] or "-",
            "profissional": ag["profissional"] or "-",
            "valor": formatar_moeda_br(ag["valor_total"]),
            "status": status_map.get(status_raw, ag["status"] or "-"),
            "status_key": status_map.get(status_raw, ag["status"] or "").lower().replace(" ", "-")
        })

    cliente_view = dict(cliente)
    cliente_view["data_nascimento_fmt"] = formatar_data_br(cliente_view.get("data_nascimento"))
    cliente_view["observacoes"] = cliente_view.get("observacoes") or ""
    cliente_view["criado_em_fmt"] = formatar_data_br(cliente_view.get("criado_em"))

    observacoes_view = []
    if cliente_view["observacoes"]:
        observacoes_view.append({
            "observacao": cliente_view["observacoes"],
            "usuario_nome": "-",
            "criado_em": "-"
        })
    for obs in observacoes_lista:
        observacoes_view.append({
            "observacao": obs["observacao"],
            "usuario_nome": obs["usuario_nome"] or "-",
            "criado_em": formatar_data_br(obs["criado_em"]) or "-"
        })

    pagamentos_view = []
    total_pago = 0.0
    total_pendente = 0.0
    for pg in pagamentos:
        valor_pg = float(pg["valor"] or 0)
        forma_pg = (pg["forma_pagamento"] or "").upper().replace("_", " ")
        is_pago = bool(forma_pg and forma_pg != "MANUAL")
        if is_pago:
            total_pago += valor_pg
        else:
            total_pendente += valor_pg
        pagamentos_view.append({
            "data": formatar_data_br(pg["data_pagamento"]),
            "servicos": pg["servicos"] or "-",
            "profissional": pg["profissional"] or "-",
            "valor": formatar_moeda_br(pg["valor"]),
            "valor_raw": float(pg["valor"] or 0),
            "forma": forma_pg or "-",
            "status": "Pago" if is_pago else "Pendente",
            "status_key": "pago" if is_pago else "pendente",
            "agendamento_id": pg["agendamento_id"]
        })

    pendentes_view = []
    for pe in pendentes:
        status_raw = (pe["status"] or "").strip().upper()
        status_label = status_map.get(status_raw, pe["status"] or "-")
        if status_label.lower() != "cancelado":
            total_pendente += float(pe["valor_total"] or 0)
        pendentes_view.append({
            "data": formatar_data_br(pe["data"]),
            "servicos": pe["servicos"] or "-",
            "profissional": pe["profissional"] or "-",
            "valor": formatar_moeda_br(pe["valor_total"]),
            "valor_raw": float(pe["valor_total"] or 0),
            "forma": "-",
            "status": "Pendente" if status_label.lower() != "cancelado" else "Cancelado",
            "status_key": "pendente" if status_label.lower() != "cancelado" else "cancelado",
            "agendamento_id": pe["id"]
        })

    total_gasto = total_pago + total_pendente

    return render_template(
        "cliente_perfil.html",
        cliente=cliente_view,
        whatsapp_link=whatsapp_link,
        agendamentos=agendamentos_view,
        fotos=[dict(f) for f in fotos],
        observacoes=observacoes_view,
        pagamentos=pagamentos_view,
        pendentes=pendentes_view,
        financeiro_resumo={
            "total_gasto": formatar_moeda_br(total_gasto),
            "total_pago": formatar_moeda_br(total_pago),
            "total_pendente": formatar_moeda_br(total_pendente)
        },
        usuario_nome=(usuario_nome["nome"] if usuario_nome else "")
    )


@app.route("/clientes/<int:id>/observacoes", methods=["POST"])
@login_required
@permissao_pagina_required("clientes")
def salvar_observacoes_cliente(id):
    empresa = session["empresa"]
    garantir_colunas_clientes_extra()
    garantir_tabela_clientes_observacoes()
    observacoes = (request.form.get("observacoes") or "").strip()
    usuario_nome = ""
    with conectar() as conn:
        cliente = conn.execute("""
            SELECT id
            FROM clientes
            WHERE id = ? AND empresa = ? AND ativo = 1
        """, (id, empresa)).fetchone()
        if not cliente:
            flash("Cliente nao encontrado.", "erro")
            return redirect(url_for("clientes"))
        if observacoes:
            user_row = conn.execute("""
                SELECT nome FROM usuarios WHERE id = ? AND empresa = ?
            """, (session["usuario_id"], empresa)).fetchone()
            usuario_nome = user_row["nome"] if user_row else ""
            conn.execute("""
                INSERT INTO clientes_observacoes (cliente_id, usuario_nome, observacao, empresa)
                VALUES (?, ?, ?, ?)
            """, (id, usuario_nome, observacoes, empresa))
        conn.execute("""
            UPDATE clientes
            SET observacoes = ?
            WHERE id = ? AND empresa = ?
        """, (observacoes, id, empresa))
        conn.commit()
    flash("Observacoes atualizadas com sucesso.", "sucesso")
    return redirect(url_for("cliente_perfil", id=id))


@app.route("/clientes/<int:id>/pagamentos/marcar", methods=["POST"])
@login_required
@permissao_pagina_required("clientes")
def marcar_pagamento_cliente(id):
    empresa = session["empresa"]
    agendamento_id = request.form.get("agendamento_id")
    valor = request.form.get("valor")
    forma = (request.form.get("forma_pagamento") or "MANUAL").strip().upper()
    if not agendamento_id:
        flash("Agendamento invalido para pagamento.", "erro")
        return redirect(url_for("cliente_perfil", id=id))
    try:
        valor_num = float(str(valor).replace(",", "."))
    except Exception:
        valor_num = 0.0
    with conectar() as conn:
        ag = conn.execute("""
            SELECT a.id
            FROM agendamentos a
            WHERE a.id = ? AND a.cliente_id = ? AND a.empresa = ?
        """, (agendamento_id, id, empresa)).fetchone()
        if not ag:
            flash("Agendamento nao encontrado.", "erro")
            return redirect(url_for("cliente_perfil", id=id))

        existe = conn.execute("""
            SELECT 1 FROM checkout
            WHERE agendamento_id = ? AND empresa = ?
        """, (agendamento_id, empresa)).fetchone()
        if existe:
            flash("Pagamento ja registrado para este agendamento.", "aviso")
            return redirect(url_for("cliente_perfil", id=id))

        conn.execute("""
            INSERT INTO checkout (agendamento_id, valor, forma_pagamento, parcelas, observacao, data_pagamento, empresa)
            VALUES (?, ?, ?, 1, 'Pagamento registrado pelo perfil do cliente', datetime('now'), ?)
        """, (agendamento_id, valor_num, forma, empresa))
        conn.commit()

    flash("Pagamento registrado com sucesso.", "sucesso")
    return redirect(url_for("cliente_perfil", id=id))


@app.route("/api/clientes/<int:cliente_id>/resumo")
@login_required
@permissao_pagina_required("clientes")
def cliente_resumo(cliente_id):
    empresa = session["empresa"]
    garantir_colunas_clientes_extra()
    garantir_coluna_foto_cliente()
    garantir_tabela_clientes_fotos()

    with conectar() as conn:
        cliente = conn.execute("""
            SELECT id, nome, telefone, data_nascimento, endereco, foto
            FROM clientes
            WHERE id = ? AND empresa = ?
        """, (cliente_id, empresa)).fetchone()

        if not cliente:
            return {"erro": "Cliente nao encontrado."}, 404

        agendamentos = conn.execute("""
            SELECT
                a.id,
                a.data,
                a.hora_inicio,
                a.status,
                p.nome AS profissional,
                COALESCE(GROUP_CONCAT(s.nome, ' + '), '') AS servicos
            FROM agendamentos a
            LEFT JOIN profissionais p ON p.id = a.profissional_id
            LEFT JOIN agendamento_servicos ags
                ON ags.agendamento_id = a.id
                AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            WHERE a.cliente_id = ? AND a.empresa = ?
            GROUP BY a.id
            ORDER BY a.data DESC, a.hora_inicio DESC
            LIMIT 5
        """, (cliente_id, empresa)).fetchall()

        servicos_top = conn.execute("""
            SELECT s.nome, COUNT(*) AS total
            FROM agendamentos a
            JOIN agendamento_servicos ags
                ON ags.agendamento_id = a.id
                AND ags.empresa = a.empresa
            JOIN servicos s ON s.id = ags.servico_id
            WHERE a.cliente_id = ?
              AND a.empresa = ?
              AND a.status = 'ATENDIDO'
            GROUP BY s.id
            ORDER BY total DESC, s.nome ASC
            LIMIT 5
          """, (cliente_id, empresa)).fetchall()

        fotos = conn.execute("""
            SELECT id, arquivo
            FROM clientes_fotos
            WHERE cliente_id = ? AND empresa = ?
            ORDER BY id DESC
        """, (cliente_id, empresa)).fetchall()

    return {
        "cliente": dict(cliente),
        "agendamentos": [dict(a) for a in agendamentos],
        "servicos_top": [dict(s) for s in servicos_top],
        "fotos": [dict(f) for f in fotos]
    }


@app.route("/addcliente")
@login_required
@permissao_pagina_required("clientes")
def addcliente():
    return render_template("addcliente.html")


@app.route("/clientes/novo", methods=["POST"])
@login_required
@permissao_pagina_required("clientes")
def novo_cliente():
    nome = request.form["nome"]
    telefone = request.form["telefone"]
    data_nascimento = request.form.get("data_nascimento") or None
    endereco = (request.form.get("endereco") or "").strip() or None
    foto_cliente = request.files.get("foto_cliente")
    empresa = session["empresa"]
    if nome != remover_acentos(nome):
        flash("Nome do cliente não pode conter acentos. Exemplo: use JOAO em vez de JOÃO.", "erro")
        return redirect(url_for("addcliente"))

    try:
        with conectar() as conn:
            cursor = conn.execute("""
                INSERT INTO clientes (nome, telefone, data_nascimento, endereco, email, criado_em, empresa)
                VALUES (?, ?, ?, ?, ?, datetime('now'), ?)
            """, (nome, telefone, data_nascimento, endereco, None, empresa))
            cliente_id = cursor.lastrowid

            if foto_cliente and foto_cliente.filename:
                if not arquivo_imagem_valido(foto_cliente):
                    flash("Formato de foto invalido. Use PNG, JPG, JPEG, WEBP ou GIF.", "erro")
                    return redirect(url_for("addcliente"))
                ext = os.path.splitext(secure_filename(foto_cliente.filename))[1].lower()
                nome_arquivo = f"cliente_{secure_filename(empresa)}_{cliente_id}_{int(time.time())}{ext}"
                caminho = os.path.join(CLIENTES_UPLOAD_FOLDER, nome_arquivo)
                foto_cliente.save(caminho)
                conn.execute("""
                    UPDATE clientes
                    SET foto = ?
                    WHERE id = ? AND empresa = ?
                """, (nome_arquivo, cliente_id, empresa))
            conn.commit()

        flash("Cliente cadastrado com sucesso!", "sucesso")
        return redirect(url_for("clientes"))

    except sqlite3.IntegrityError:
        flash("Não foi possível cadastrar o cliente.", "erro")
        return redirect(url_for("addcliente"))


@app.route("/clientes/importar", methods=["POST"])
@login_required
@permissao_pagina_required("clientes")
def importar_clientes_excel():
    aceita_json = "application/json" in (request.headers.get("Accept", "") or "").lower()
    inicio_processamento = time.time()

    def resposta_importacao(ok, status=200, erro=None, importados=0, com_erro=0, erros=None, total_linhas=0):
        if not ok:
            try:
                print(f"[IMPORT_CLIENTES][ERRO] status={status} erro={repr(erro)} total_linhas={total_linhas} com_erro={com_erro}")
            except Exception:
                pass
        payload = {
            "ok": ok,
            "erro": erro,
            "importados": importados,
            "com_erro": com_erro,
            "erros": erros or [],
            "total_linhas": total_linhas
        }
        if aceita_json:
            return payload, status

        # Mantem feedback visual de importacao perceptivel na interface web.
        decorrido = time.time() - inicio_processamento
        minimo_visual = 2.2
        if decorrido < minimo_visual:
            time.sleep(minimo_visual - decorrido)

        if ok:
            msg = f"{importados} cliente(s) importado(s) com sucesso."
            if com_erro:
                msg += f" {com_erro} linha(s) com erro."
            flash(msg, "sucesso")
            if erros:
                resumo = "; ".join([f"L{e.get('linha')}: {e.get('erro')}" for e in erros[:5]])
                flash(f"Erros na importação: {resumo}", "erro")
        else:
            mensagem_erro = (str(erro or "").strip() or "Não foi possível importar o arquivo.")
            flash(mensagem_erro, "erro")
        return redirect(url_for("clientes"))

    empresa = session["empresa"]
    arquivo = request.files.get("arquivo_clientes")

    if not arquivo or not arquivo.filename:
        return resposta_importacao(False, status=400, erro="Selecione um arquivo para importar.")

    nome_seguro = secure_filename(arquivo.filename)
    ext = os.path.splitext(nome_seguro)[1].lower()
    if ext not in {".xlsx", ".csv"}:
        return resposta_importacao(False, status=400, erro="Formato inválido. Envie arquivo .xlsx ou .csv.")

    linhas = []
    erro_estrutura = None

    def encontrar_indice(cabecalho, aliases):
        for nome in aliases:
            if nome in cabecalho:
                return cabecalho.index(nome)
        return None

    if ext == ".xlsx":
        if load_workbook is None:
            return resposta_importacao(False, status=500, erro="Biblioteca openpyxl não instalada no servidor.")
        wb = None
        try:
            arquivo.stream.seek(0)
            wb = load_workbook(filename=arquivo.stream, data_only=True, read_only=True)
            ws = wb.active
            header = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
            if not header:
                erro_estrutura = "Planilha vazia."
            else:
                cabecalho = [normalizar_cabecalho_planilha(v) for v in header]
                idx_nome = encontrar_indice(cabecalho, ["NOME"])
                idx_telefone = encontrar_indice(cabecalho, ["TELEFONE", "NUMERO", "CELULAR", "WHATSAPP"])
                if idx_nome is None or idx_telefone is None:
                    erro_estrutura = "Modelo inválido. A primeira linha deve conter NOME e TELEFONE (ou NUMERO)."
                else:
                    idx_cpf = cabecalho.index("CPF") if "CPF" in cabecalho else None
                    for row_number, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                        nome = _valor_texto_planilha(row[idx_nome]) if idx_nome < len(row) else ""
                        telefone = _valor_texto_planilha(row[idx_telefone]) if idx_telefone < len(row) else ""
                        cpf = _valor_texto_planilha(row[idx_cpf]) if idx_cpf is not None and idx_cpf < len(row) else ""
                        linhas.append({
                            "linha": row_number,
                            "nome": nome,
                            "telefone": telefone,
                            "cpf": cpf
                        })
        except Exception:
            return resposta_importacao(False, status=400, erro="Não foi possível ler a planilha. Verifique se o arquivo está válido.")
        finally:
            try:
                if wb is not None:
                    wb.close()
            except Exception:
                pass
    else:
        try:
            arquivo.stream.seek(0)
            bruto = arquivo.stream.read()
            try:
                texto = bruto.decode("utf-8-sig")
            except UnicodeDecodeError:
                texto = bruto.decode("latin-1")

            linhas_csv = [l for l in texto.splitlines() if l.strip()]
            if not linhas_csv:
                erro_estrutura = "Arquivo CSV vazio."
            else:
                primeira = linhas_csv[0]
                delimitador = ";" if primeira.count(";") > primeira.count(",") else ","
                reader = csv.reader(linhas_csv, delimiter=delimitador)
                dados = list(reader)
                if not dados:
                    erro_estrutura = "Arquivo CSV vazio."
                else:
                    cabecalho = [normalizar_cabecalho_planilha(v) for v in dados[0]]
                    idx_nome = encontrar_indice(cabecalho, ["NOME"])
                    idx_telefone = encontrar_indice(cabecalho, ["TELEFONE", "NUMERO", "CELULAR", "WHATSAPP"])
                    if idx_nome is None or idx_telefone is None:
                        erro_estrutura = "Modelo inválido. O cabeçalho deve conter NOME e TELEFONE (ou NUMERO)."
                    else:
                        idx_cpf = cabecalho.index("CPF") if "CPF" in cabecalho else None
                        for row_number, row in enumerate(dados[1:], start=2):
                            nome = _valor_texto_planilha(row[idx_nome]) if idx_nome < len(row) else ""
                            telefone = _valor_texto_planilha(row[idx_telefone]) if idx_telefone < len(row) else ""
                            cpf = _valor_texto_planilha(row[idx_cpf]) if idx_cpf is not None and idx_cpf < len(row) else ""
                            linhas.append({
                                "linha": row_number,
                                "nome": nome,
                                "telefone": telefone,
                                "cpf": cpf
                            })
        except Exception:
            return resposta_importacao(False, status=400, erro="Não foi possível ler o CSV. Verifique encoding e formato.")

    if erro_estrutura:
        return resposta_importacao(False, status=400, erro=erro_estrutura)

    if not linhas:
        return resposta_importacao(False, status=400, erro="Nenhuma linha encontrada para importar.")

    with conectar() as conn:
        existentes = conn.execute("""
            SELECT telefone
            FROM clientes
            WHERE empresa = ?
        """, (empresa,)).fetchall()
        telefones_existentes = {_somente_digitos(r["telefone"]) for r in existentes if _somente_digitos(r["telefone"])}

        registros = []
        erros = []
        telefone_lote = set()
        cpf_lote = set()

        for item in linhas:
            linha = item["linha"]
            nome = remover_acentos((item.get("nome") or "").strip())
            telefone = _somente_digitos(item.get("telefone"))
            cpf = _somente_digitos(item.get("cpf"))

            if not nome:
                erros.append({"linha": linha, "erro": "Nome obrigatório."})
                continue
            if not telefone:
                erros.append({"linha": linha, "erro": "Telefone obrigatório."})
                continue
            if len(telefone) < 8:
                erros.append({"linha": linha, "erro": "Telefone inválido."})
                continue
            if telefone in telefones_existentes:
                erros.append({"linha": linha, "erro": "Telefone já cadastrado no sistema."})
                continue
            if telefone in telefone_lote:
                erros.append({"linha": linha, "erro": "Telefone duplicado no arquivo."})
                continue
            if cpf:
                if len(cpf) not in {11, 14}:
                    erros.append({"linha": linha, "erro": "CPF/CNPJ inválido."})
                    continue
                if cpf in cpf_lote:
                    erros.append({"linha": linha, "erro": "CPF/CNPJ duplicado no arquivo."})
                    continue
                cpf_lote.add(cpf)

            telefone_lote.add(telefone)
            registros.append((nome, telefone, empresa))

        if registros:
            conn.executemany("""
                INSERT INTO clientes (nome, telefone, empresa, criado_em)
                VALUES (?, ?, ?, datetime('now'))
            """, registros)
            conn.commit()

    return resposta_importacao(
        True,
        importados=len(registros),
        com_erro=len(erros),
        erros=erros[:100],
        total_linhas=len(linhas)
    )


@app.route("/clientes/importar/modelo")
@login_required
@permissao_pagina_required("clientes")
def baixar_modelo_importacao_clientes():
    if Workbook is None:
        flash("Biblioteca openpyxl não instalada no servidor.", "erro")
        return redirect(url_for("clientes"))

    wb = Workbook()
    ws = wb.active
    ws.title = "Clientes"
    ws.append(["NOME", "TELEFONE"])
    ws.append(["MARIA SILVA", "(75) 99999-0000"])

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    wb.close()

    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="modelo_importacao_clientes.xlsx"
    )


@app.route("/editar_cliente/<int:id>", methods=["GET", "POST"])
@login_required
@permissao_pagina_required("clientes")
def editar_cliente(id):
    empresa = session["empresa"]

    with conectar() as conn:
        cliente = conn.execute("""
            SELECT * FROM clientes
            WHERE id = ? AND empresa = ?
        """, (id, empresa)).fetchone()

    if not cliente:
        return redirect(url_for("clientes"))

    if request.method == "POST":
        nome = request.form["nome"]
        telefone = request.form["telefone"]
        data_nascimento = request.form.get("data_nascimento") or None
        endereco = (request.form.get("endereco") or "").strip() or None
        foto_cliente = request.files.get("foto_cliente")
        if nome != remover_acentos(nome):
            flash("Nome do cliente não pode conter acentos. Exemplo: use JOAO em vez de JOÃO.", "erro")
            return redirect(url_for("editar_cliente", id=id))

        try:
            with conectar() as conn:
                if foto_cliente and foto_cliente.filename:
                    if not arquivo_imagem_valido(foto_cliente):
                        flash("Formato de foto invalido. Use PNG, JPG, JPEG, WEBP ou GIF.", "erro")
                        return redirect(url_for("editar_cliente", id=id))
                    ext = os.path.splitext(secure_filename(foto_cliente.filename))[1].lower()
                    nome_arquivo = f"cliente_{secure_filename(empresa)}_{id}_{int(time.time())}{ext}"
                    caminho = os.path.join(CLIENTES_UPLOAD_FOLDER, nome_arquivo)
                    foto_cliente.save(caminho)
                    conn.execute("""
                        UPDATE clientes
                        SET nome = ?, telefone = ?, data_nascimento = ?, endereco = ?, foto = ?
                        WHERE id = ? AND empresa = ?
                    """, (nome, telefone, data_nascimento, endereco, nome_arquivo, id, empresa))
                else:
                    conn.execute("""
                        UPDATE clientes
                        SET nome = ?, telefone = ?, data_nascimento = ?, endereco = ?
                        WHERE id = ? AND empresa = ?
                    """, (nome, telefone, data_nascimento, endereco, id, empresa))
                conn.commit()

            flash("Cliente atualizado com sucesso!", "sucesso")
            return redirect(url_for("clientes"))

        except sqlite3.IntegrityError:
            flash("Não foi possível atualizar o cliente.", "erro")

    return render_template("editar_cliente.html", cliente=cliente)


@app.route("/excluir_cliente/<int:id>", methods=["POST"])
@login_required
def excluir_cliente(id):
    empresa = session["empresa"]

    with conectar() as conn:
        conn.execute("""
            UPDATE clientes
            SET ativo = 0
            WHERE id = ? AND empresa = ?
        """, (id, empresa))
        conn.commit()

    flash("Cliente inativado com sucesso!", "sucesso")
    return redirect(url_for("clientes"))


@app.route("/clientes/<int:id>/foto", methods=["POST"])
@login_required
def atualizar_foto_cliente(id):
    empresa = session["empresa"]
    foto_cliente = request.files.get("foto_cliente")
    if not foto_cliente or not foto_cliente.filename:
        flash("Selecione uma foto válida.", "erro")
        return redirect(url_for("clientes"))
    if not arquivo_imagem_valido(foto_cliente):
        flash("Formato de foto invalido. Use PNG, JPG, JPEG, WEBP ou GIF.", "erro")
        return redirect(url_for("clientes"))

    ext = os.path.splitext(secure_filename(foto_cliente.filename))[1].lower()
    nome_arquivo = f"cliente_{secure_filename(empresa)}_{id}_{int(time.time())}{ext}"
    caminho = os.path.join(CLIENTES_UPLOAD_FOLDER, nome_arquivo)
    foto_cliente.save(caminho)

    with conectar() as conn:
        conn.execute("""
            UPDATE clientes
            SET foto = ?
            WHERE id = ? AND empresa = ?
        """, (nome_arquivo, id, empresa))
        conn.commit()

    flash("Foto do cliente atualizada com sucesso!", "sucesso")
    return redirect(url_for("clientes"))


@app.route("/clientes/<int:id>/fotos", methods=["POST"])
@login_required
def adicionar_fotos_cliente(id):
    empresa = session["empresa"]
    garantir_tabela_clientes_fotos()

    arquivos = request.files.getlist("fotos_cliente")
    if not arquivos:
        if "application/json" in (request.headers.get("Accept") or ""):
            return {"erro": "Selecione ao menos uma foto."}, 400
        flash("Selecione ao menos uma foto.", "erro")
        return redirect(url_for("clientes"))

    with conectar() as conn:
        cliente = conn.execute("""
            SELECT id
            FROM clientes
            WHERE id = ? AND empresa = ? AND ativo = 1
        """, (id, empresa)).fetchone()
        if not cliente:
            if "application/json" in (request.headers.get("Accept") or ""):
                return {"erro": "Cliente não encontrado."}, 404
            flash("Cliente não encontrado.", "erro")
            return redirect(url_for("clientes"))

        total = conn.execute("""
            SELECT COUNT(*) AS total
            FROM clientes_fotos
            WHERE cliente_id = ? AND empresa = ?
        """, (id, empresa)).fetchone()["total"]

        vagas = max(0, 5 - total)
        if vagas <= 0:
            if "application/json" in (request.headers.get("Accept") or ""):
                return {"erro": "Limite de 5 fotos atingido."}, 400
            flash("Limite de 5 fotos atingido.", "erro")
            return redirect(url_for("clientes"))

        salvas = []
        for arquivo in arquivos:
            if len(salvas) >= vagas:
                break
            if not arquivo or not arquivo.filename:
                continue
            if not arquivo_imagem_valido(arquivo):
                continue
            ext = os.path.splitext(secure_filename(arquivo.filename))[1].lower()
            nome_arquivo = f"cliente_{secure_filename(empresa)}_{id}_{int(time.time())}_{uuid.uuid4().hex[:6]}{ext}"
            caminho = os.path.join(CLIENTES_UPLOAD_FOLDER, nome_arquivo)
            arquivo.save(caminho)
            conn.execute("""
                INSERT INTO clientes_fotos (cliente_id, arquivo, empresa)
                VALUES (?, ?, ?)
            """, (id, nome_arquivo, empresa))
            salvas.append(nome_arquivo)

        conn.commit()

    if "application/json" in (request.headers.get("Accept") or ""):
        return {"ok": True, "salvas": salvas}
    flash("Fotos adicionadas com sucesso!", "sucesso")
    return redirect(url_for("clientes"))


@app.route("/clientes/<int:id>/fotos/<int:foto_id>", methods=["DELETE"])
@login_required
def excluir_foto_cliente(id, foto_id):
    empresa = session["empresa"]
    garantir_tabela_clientes_fotos()

    with conectar() as conn:
        foto = conn.execute("""
            SELECT id, arquivo
            FROM clientes_fotos
            WHERE id = ? AND cliente_id = ? AND empresa = ?
        """, (foto_id, id, empresa)).fetchone()
        if not foto:
            return {"erro": "Foto não encontrada."}, 404

        conn.execute("""
            DELETE FROM clientes_fotos
            WHERE id = ? AND cliente_id = ? AND empresa = ?
        """, (foto_id, id, empresa))
        conn.commit()

    try:
        caminho = os.path.join(CLIENTES_UPLOAD_FOLDER, foto["arquivo"])
        if os.path.exists(caminho):
            os.remove(caminho)
    except Exception:
        pass

    return {"ok": True}


@app.route("/clientes/reativar/<int:id>", methods=["POST"])
@login_required
def reativar_cliente(id):
    empresa = session["empresa"]
    with conectar() as conn:
        conn.execute("""
            UPDATE clientes
            SET ativo = 1
            WHERE id = ? AND empresa = ?
        """, (id, empresa))
        conn.commit()
    flash("Cliente reativado com sucesso!", "sucesso")
    return redirect(url_for("clientes", status="inativos"))


# =========================
# PÁGINAS
# =========================
@app.route("/agenda")
@login_required
@permissao_pagina_required("agenda")
def agenda():
    return render_template("agenda.html")

@app.route("/editar_servicos")
@login_required
@permissao_required("pode_servicos")
def editar_servicos():
    return redirect(url_for("servicos_meus"))



@app.route("/configuracao/horarios")
@login_required
@permissao_pagina_required("config_horarios")
def config_horarios():
    return render_template("config_horarios.html")


@app.route("/configuracao/status")
@login_required
@permissao_pagina_required("config_status")
def config_status():
    return render_template("config_status.html")


@app.route("/configuracao/notificacoes")
@login_required
@permissao_pagina_required("config_notificacoes")
def config_notificacoes():
    empresa = session["empresa"]
    criar_notificacoes_padrao(empresa)
    with conectar() as conn:
        notif_online = conn.execute("""
            SELECT mensagem, ativa
            FROM notificacoes
            WHERE tipo = 'CONFIRMACAO_ONLINE' AND empresa = ?
            LIMIT 1
        """, (empresa,)).fetchone()
    return render_template(
        "config_notificacoes.html",
        msg_confirmacao_online=(notif_online["mensagem"] if notif_online else ""),
        ativa_confirmacao_online=(1 if notif_online and int(notif_online["ativa"] or 0) == 1 else 0)
    )


@app.route("/configuracao/empresa", methods=["GET", "POST"])
@login_required
@permissao_pagina_required("config_empresa")
def config_empresa():
    permitido_ate = float(session.get("empresa_auth_until") or 0)
    if time.time() > permitido_ate:
        flash("Confirme seu login e senha para acessar Empresa.", "erro")
        return redirect(url_for("configuracao", modal="empresa"))

    empresa = session["empresa"]
    usuario_id = session["usuario_id"]

    with conectar() as conn:
        dados = conn.execute(
            "SELECT * FROM empresa_dados WHERE empresa = ?",
            (empresa,)
        ).fetchone()
        usuario = conn.execute(
            "SELECT foto FROM usuarios WHERE id = ?",
            (usuario_id,)
        ).fetchone()

    if request.method == "POST":
        razao_social = request.form["razao_social"]
        nome_fantasia = request.form["nome_fantasia"]
        cnpj_cpf = request.form.get("cnpj_cpf", "")
        telefone = request.form["telefone"]
        email = request.form["email"]
        endereco = request.form["endereco"]
        numero = request.form["numero"]
        bairro = request.form["bairro"]
        cidade = request.form["cidade"]
        estado = request.form["estado"]
        cep = request.form["cep"]

        logo_arquivo = request.files.get("logo")
        logo_nome = dados["logo"] if dados and dados["logo"] else None
        if logo_arquivo and logo_arquivo.filename:
            if not arquivo_imagem_valido(logo_arquivo):
                flash("Formato de logo invalido. Use PNG, JPG, JPEG, WEBP ou GIF.", "erro")
                return redirect(url_for("config_empresa"))
            ext = os.path.splitext(secure_filename(logo_arquivo.filename))[1].lower()
            logo_nome = f"{secure_filename(empresa)}_{int(time.time())}{ext}"
            caminho_logo = os.path.join(UPLOAD_FOLDER, logo_nome)
            logo_arquivo.save(caminho_logo)

        foto_usuario = request.files.get("foto_usuario")
        if foto_usuario and foto_usuario.filename:
            if not arquivo_imagem_valido(foto_usuario):
                flash("Formato de foto invalido. Use PNG, JPG, JPEG, WEBP ou GIF.", "erro")
                return redirect(url_for("config_empresa"))
            ext = os.path.splitext(secure_filename(foto_usuario.filename))[1].lower()
            nome_foto = f"usuario_{usuario_id}_{int(time.time())}{ext}"
            caminho_foto = os.path.join(USUARIOS_UPLOAD_FOLDER, nome_foto)
            foto_usuario.save(caminho_foto)

            with conectar() as conn:
                conn.execute(
                    "UPDATE usuarios SET foto = ? WHERE id = ?",
                    (nome_foto, usuario_id)
                )
                conn.commit()

        with conectar() as conn:
            conn.execute("""
                INSERT INTO empresa_dados (
                    empresa, razao_social, nome_fantasia, cnpj_cpf,
                    telefone, email, endereco, numero, bairro,
                    cidade, estado, cep, logo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(empresa) DO UPDATE SET
                    razao_social = excluded.razao_social,
                    nome_fantasia = excluded.nome_fantasia,
                    cnpj_cpf = excluded.cnpj_cpf,
                    telefone = excluded.telefone,
                    email = excluded.email,
                    endereco = excluded.endereco,
                    numero = excluded.numero,
                    bairro = excluded.bairro,
                    cidade = excluded.cidade,
                    estado = excluded.estado,
                    cep = excluded.cep,
                    logo = excluded.logo,
                    atualizado_em = datetime('now')
            """, (
                empresa,
                razao_social,
                nome_fantasia,
                cnpj_cpf,
                telefone,
                email,
                endereco,
                numero,
                bairro,
                cidade,
                estado,
                cep,
                logo_nome
            ))
            conn.commit()

        flash("Dados atualizados com sucesso!", "sucesso")
        return redirect(url_for("config_empresa"))

    return render_template("config_empresa.html", dados=dados, usuario=usuario)


@app.route("/configuracao/empresa/acesso", methods=["GET", "POST"])
@login_required
def config_empresa_acesso():
    if request.method == "GET":
        return redirect(url_for("configuracao", modal="empresa"))

    login = normalizar_email(request.form.get("login"))
    senha = normalizar_senha(request.form.get("senha"))
    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")

    if not login or not senha:
        flash("Informe login e senha.", "erro")
        return redirect(url_for("configuracao", modal="empresa"))

    with conectar() as conn:
        row = conn.execute("""
            SELECT email, senha
            FROM usuarios
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (usuario_id, empresa)).fetchone()

    if not row:
        flash("Usuario nao encontrado.", "erro")
        return redirect(url_for("logout"))

    email_usuario = normalizar_email(row["email"])
    if login != email_usuario or not check_password_hash(row["senha"], senha):
        flash("Login ou senha invalidos para este usuario.", "erro")
        return redirect(url_for("configuracao", modal="empresa"))

    session["empresa_auth_until"] = time.time() + (10 * 60)
    flash("Acesso liberado para Empresa.", "sucesso")
    return redirect(url_for("config_empresa"))


@app.route("/api/configuracao/empresa", methods=["PUT"])
@login_required
@permissao_pagina_required("config_empresa")
def api_config_empresa():
    empresa = session["empresa"]
    data = request.get_json() or {}

    campos = [
        "razao_social", "nome_fantasia", "cnpj_cpf", "telefone", "email",
        "endereco", "numero", "bairro", "cidade", "estado", "cep"
    ]

    payload = {c: (data.get(c) or "").strip() for c in campos}
    if not payload.get("razao_social") or not payload.get("nome_fantasia"):
        return {"erro": "Campos obrigatórios ausentes."}, 400

    with conectar() as conn:
        conn.execute("""
            INSERT INTO empresa_dados (
                empresa, razao_social, nome_fantasia, cnpj_cpf,
                telefone, email, endereco, numero, bairro,
                cidade, estado, cep, logo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            ON CONFLICT(empresa) DO UPDATE SET
                razao_social = excluded.razao_social,
                nome_fantasia = excluded.nome_fantasia,
                cnpj_cpf = excluded.cnpj_cpf,
                telefone = excluded.telefone,
                email = excluded.email,
                endereco = excluded.endereco,
                numero = excluded.numero,
                bairro = excluded.bairro,
                cidade = excluded.cidade,
                estado = excluded.estado,
                cep = excluded.cep,
                atualizado_em = datetime('now')
        """, (
            empresa,
            payload["razao_social"],
            payload["nome_fantasia"],
            payload["cnpj_cpf"],
            payload["telefone"],
            payload["email"],
            payload["endereco"],
            payload["numero"],
            payload["bairro"],
            payload["cidade"],
            payload["estado"],
            payload["cep"]
        ))
        conn.commit()

    return {"ok": True}


@app.route("/configuracao/usuarios")
@login_required
@permissao_pagina_required("admin")
@admin_required
def config_usuarios():
    empresa = session.get("empresa")
    usa_perfis_proprietario = usuario_sessao_eh_proprietario()
    return render_template(
        "config_usuarios.html",
        pode_ver_controle_admin=bool(obter_permissoes_usuario(session["usuario_id"]).get("controle")),
        bloqueia_adicionar_usuario_trial=empresa_em_trial_ativo(empresa),
        usa_perfis_proprietario=usa_perfis_proprietario,
        perfis_acesso_opcoes=PERFIS_ACESSO_OPCOES,
    )


@app.route("/configuracao/admin", methods=["GET", "POST"])
@login_required
@permissao_pagina_required("admin")
def admin_login():
    empresa = session["empresa"]
    permissoes_usuario = obter_permissoes_usuario(session["usuario_id"])

    if permissoes_usuario.get("admin"):
        return redirect(url_for("config_usuarios"))

    if usuario_sessao_eh_proprietario() and sessao_admin_ativa():
        return redirect(url_for("config_usuarios"))

    with conectar() as conn:
        admin_existe = conn.execute(
            "SELECT 1 FROM admins WHERE empresa = ?",
            (empresa,)
        ).fetchone() is not None

    if request.method == "POST":
        acao = request.form.get("acao", "login")
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "").strip()
        auth_chave = f"admin:{request.remote_addr}:{empresa}:{email}"

        if not email or not senha:
            flash("Informe email e senha do admin.", "erro")
            return render_template("admin_login.html", admin_existe=admin_existe)

        if acao == "criar":
            if auth_bloqueado(auth_chave):
                flash("Muitas tentativas. Aguarde alguns minutos.", "erro")
                return render_template("admin_login.html", admin_existe=admin_existe)
            if admin_existe:
                flash("Admin já cadastrado para esta empresa.", "erro")
                return render_template("admin_login.html", admin_existe=admin_existe)
            if not senha_forte(senha):
                registrar_falha_auth(auth_chave)
                flash("Senha do admin fraca. Use ao menos 8 caracteres, letras e numeros.", "erro")
                return render_template("admin_login.html", admin_existe=admin_existe)
            senha_hash = gerar_hash_senha(senha)
            with conectar() as conn:
                conn.execute("""
                    INSERT INTO admins (empresa, email, senha)
                    VALUES (?, ?, ?)
                """, (empresa, email, senha_hash))
                conn.commit()
                admin = conn.execute("""
                    SELECT id FROM admins
                    WHERE empresa = ? AND email = ?
                """, (empresa, email)).fetchone()
            session.pop("admin_id", None)
            session.pop("admin_empresa", None)
            session["admin_id"] = admin["id"]
            session["admin_empresa"] = empresa
            session.permanent = True
            limpar_falhas_auth(auth_chave)
            flash("Admin criado com sucesso.", "sucesso")
            return redirect(url_for("config_usuarios"))

        if auth_bloqueado(auth_chave):
            flash("Muitas tentativas. Aguarde alguns minutos.", "erro")
            return render_template("admin_login.html", admin_existe=admin_existe)

        with conectar() as conn:
            admin = conn.execute("""
                SELECT id, senha
                FROM admins
                WHERE empresa = ? AND email = ?
            """, (empresa, email)).fetchone()

        if not admin or not check_password_hash(admin["senha"], senha):
            registrar_falha_auth(auth_chave)
            flash("Email ou senha de admin incorretos.", "erro")
            return render_template("admin_login.html", admin_existe=admin_existe)

        limpar_falhas_auth(auth_chave)
        session.pop("admin_id", None)
        session.pop("admin_empresa", None)
        session["admin_id"] = admin["id"]
        session["admin_empresa"] = empresa
        session.permanent = True
        return redirect(url_for("config_usuarios"))

    if sessao_admin_ativa():
        return redirect(url_for("config_usuarios"))

    return render_template("admin_login.html", admin_existe=admin_existe)


@app.route("/configuracao/admin/logout", methods=["POST"])
@login_required
def admin_logout():
    session.pop("admin_id", None)
    session.pop("admin_empresa", None)
    return redirect(url_for("configuracao"))


def obter_email_admin():
    if not sessao_admin_ativa():
        return None
    admin_id = session.get("admin_id")
    empresa = session.get("admin_empresa")
    with conectar() as conn:
        row = conn.execute("""
            SELECT email
            FROM admins
            WHERE id = ? AND empresa = ?
        """, (admin_id, empresa)).fetchone()
    return row["email"] if row else None


def obter_admin_actor_id():
    try:
        return int(session.get("admin_id") or session.get("usuario_id") or 0)
    except Exception:
        return 0


def obter_email_empresa(empresa):
    if not empresa:
        return None
    with conectar() as conn:
        row = conn.execute("""
            SELECT email
            FROM empresa_dados
            WHERE empresa = ?
        """, (empresa,)).fetchone()
    return row["email"] if row else None


def admin_master_ok():
    if usuario_sessao_eh_proprietario():
        return True
    email_admin = obter_email_admin()
    empresa = session.get("empresa")
    if not email_admin or not empresa:
        return False
    if empresa != DEV_USER_EMPRESA:
        return False
    email_empresa = obter_email_empresa(empresa)
    email_permitido = (email_empresa or DEV_EMPRESA_EMAIL).strip().lower()
    return email_admin.strip().lower() == email_permitido


@app.route("/api/usuarios")
@admin_required
def api_usuarios():
    empresa = session["empresa"]
    with conectar() as conn:
        rows = conn.execute("""
            SELECT id, nome, email, numero, perfil_acesso,
                   pode_servicos, pode_profissionais, pode_comissoes, pode_faturamento, pode_configuracoes,
                   {colunas_paginas}
            FROM usuarios
            WHERE empresa = ?
            ORDER BY id DESC
        """.format(colunas_paginas=", ".join(PERMISSOES_PAGINA_COLUNAS)), (empresa,)).fetchall()

    usuarios = []
    for r in rows:
        permissoes = serializar_permissoes_usuario_row(r)
        perfil_acesso = inferir_perfil_acesso_usuario(row=r, permissoes=permissoes, email=r["email"])
        usuarios.append({
            "id": r["id"],
            "nome": r["nome"],
            "email": r["email"],
            "numero": r["numero"],
            "perfil_acesso": perfil_acesso,
            "perfil_label": rotulo_perfil_acesso_usuario(perfil_acesso, r["email"]),
            "is_proprietario": bool(eh_usuario_proprietario(r["email"])),
            "permissoes": permissoes,
        })

    return {"usuarios": usuarios}


@app.route("/api/usuarios", methods=["POST"])
@admin_required
def criar_usuario_admin():
    empresa = session["empresa"]
    data = request.get_json() or {}

    if empresa_em_trial_ativo(empresa):
        return {"erro": "No per�odo de teste gratuito de 7 dias, n�o � permitido adicionar novos usu�rios."}, 403

    plano_usuario = obter_plano_usuario(session.get("usuario_id"), empresa)
    plano_para_limite = "basico" if plano_usuario == "trial" else plano_usuario
    plano_cfg = obter_config_plano(plano_para_limite) or obter_config_plano("basico")
    max_logins = plano_cfg.get("max_logins")
    with conectar() as conn:
        total_usuarios = conn.execute("""
            SELECT COUNT(1)
            FROM usuarios
            WHERE empresa = ?
        """, (empresa,)).fetchone()[0]

    if isinstance(max_logins, int) and total_usuarios >= max_logins:
        nome_plano = plano_cfg.get("nome") or f"Plano {plano_para_limite.title()}"
        return {
            "erro": f"{nome_plano} permite at\u00e9 {max_logins} login(s). Para adicionar mais usu\u00e1rios, fa\u00e7a upgrade do plano."
        }, 403

    nome = (data.get("nome") or "").strip()
    email = (data.get("email") or "").strip().lower()
    numero = (data.get("numero") or "").strip()
    senha = (data.get("senha") or "").strip()

    if not nome or not email or not numero or not senha:
        return {"erro": "Nome, email, telefone e senha são obrigatórios."}, 400
    if not senha_forte(senha):
        return {"erro": "Senha fraca. Use ao menos 8 caracteres, letras e numeros."}, 400

    senha_hash = gerar_hash_senha(senha)
    perfil_owner_mode = usuario_sessao_eh_proprietario()
    perfil_acesso, permissoes, valores_permissoes, erro_perfil = preparar_acesso_usuario_por_payload(
        data,
        owner_mode=perfil_owner_mode,
    )
    if erro_perfil:
        return {"erro": erro_perfil}, 400

    try:
        with conectar() as conn:
            usuario_base = conn.execute("""
                SELECT plano, status_assinatura, pago_em, plan_type, trial_start_date, trial_end_date, subscription_status
                FROM usuarios
                WHERE id = ? AND empresa = ?
                LIMIT 1
            """, (session.get("usuario_id"), empresa)).fetchone()

            plano_novo = plano_para_limite
            status_assinatura_novo = "active"
            plan_type_novo = plano_para_limite
            trial_start_novo = None
            trial_end_novo = None
            subscription_status_novo = "active"
            pago_em_novo = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

            if usuario_base:
                plano_novo = (usuario_base["plano"] or plano_novo or "").strip().lower() or plano_para_limite
                status_assinatura_novo = (usuario_base["status_assinatura"] or status_assinatura_novo)
                plan_type_novo = (usuario_base["plan_type"] or plan_type_novo or "").strip().lower() or plano_para_limite
                trial_start_novo = usuario_base["trial_start_date"]
                trial_end_novo = usuario_base["trial_end_date"]
                subscription_status_novo = (usuario_base["subscription_status"] or subscription_status_novo)
                pago_em_novo = usuario_base["pago_em"] or pago_em_novo

            conn.execute("""
                INSERT INTO usuarios
                (
                    nome, numero, email, empresa, senha,
                    pode_servicos, pode_profissionais, pode_comissoes, pode_faturamento, pode_configuracoes,
                    {colunas_paginas},
                    perfil_acesso,
                    plano, status_assinatura, pago_em, plan_type,
                    trial_start_date, trial_end_date, subscription_status, is_blocked
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, {placeholders_paginas}, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """.format(
                colunas_paginas=", ".join(PERMISSOES_PAGINA_COLUNAS),
                placeholders_paginas=", ".join("?" for _ in PERMISSOES_PAGINA_COLUNAS),
            ), (
                nome,
                numero,
                email,
                empresa,
                senha_hash,
                valores_permissoes["pode_servicos"],
                valores_permissoes["pode_profissionais"],
                valores_permissoes["pode_comissoes"],
                valores_permissoes["pode_faturamento"],
                valores_permissoes["pode_configuracoes"],
                *[valores_permissoes[coluna] for coluna in PERMISSOES_PAGINA_COLUNAS],
                perfil_acesso or None,
                plano_novo,
                status_assinatura_novo,
                pago_em_novo,
                plan_type_novo,
                trial_start_novo,
                trial_end_novo,
                subscription_status_novo
            ))
            conn.execute("""
                INSERT INTO admin_auditoria
                (admin_id, empresa, acao, alvo_tipo, alvo_id, detalhes)
                VALUES (?, ?, 'CRIAR_USUARIO', 'usuario', last_insert_rowid(), ?)
            """, (
                obter_admin_actor_id(),
                empresa,
                f"email={email}; perfil={perfil_acesso or 'personalizado'}; permissoes={permissoes}"
            ))
            conn.commit()
    except sqlite3.IntegrityError:
        return {"erro": "Email já cadastrado."}, 400

    return {"ok": True}


@app.route("/api/usuarios/<int:id>", methods=["PUT"])
@admin_required
def atualizar_usuario_admin(id):
    empresa = session["empresa"]
    data = request.get_json() or {}

    nome = (data.get("nome") or "").strip()
    email = (data.get("email") or "").strip().lower()
    numero = (data.get("numero") or "").strip()
    senha = (data.get("senha") or "").strip()
    perfil_owner_mode = usuario_sessao_eh_proprietario()
    perfil_acesso, permissoes, valores_permissoes, erro_perfil = preparar_acesso_usuario_por_payload(
        data,
        owner_mode=perfil_owner_mode,
    )

    if not nome or not email or not numero:
        return {"erro": "Nome, email e telefone são obrigatórios."}, 400

    if erro_perfil:
        return {"erro": erro_perfil}, 400

    try:
        with conectar() as conn:
            atual = conn.execute("""
                SELECT email FROM usuarios WHERE id = ? AND empresa = ?
            """, (id, empresa)).fetchone()
            if not atual:
                return {"erro": "Usuário não encontrado."}, 404
            if eh_usuario_proprietario(atual["email"]):
                return {"erro": "O usuario proprietario e protegido e nao pode ser editado por aqui."}, 400
            if eh_usuario_dev(atual["email"]):
                if email != DEV_USER_EMAIL:
                    return {"erro": "Este usuário é protegido e não pode ter o email alterado."}, 400
                if senha:
                    return {"erro": "Este usuário é protegido e não pode ter a senha alterada."}, 400

            conn.execute("""
                UPDATE usuarios
                SET nome = ?, email = ?, numero = ?,
                    pode_servicos = ?, pode_profissionais = ?,
                    pode_comissoes = ?, pode_faturamento = ?,
                    pode_configuracoes = ?,
                    perfil_acesso = ?,
                    {sets_paginas}
                WHERE id = ? AND empresa = ?
            """.format(
                sets_paginas=", ".join(f"{coluna} = ?" for coluna in PERMISSOES_PAGINA_COLUNAS)
            ), (
                nome,
                email,
                numero,
                valores_permissoes["pode_servicos"],
                valores_permissoes["pode_profissionais"],
                valores_permissoes["pode_comissoes"],
                valores_permissoes["pode_faturamento"],
                valores_permissoes["pode_configuracoes"],
                perfil_acesso or None,
                *[valores_permissoes[coluna] for coluna in PERMISSOES_PAGINA_COLUNAS],
                id,
                empresa
            ))

            if senha:
                if not senha_forte(senha):
                    return {"erro": "Senha fraca. Use ao menos 8 caracteres, letras e numeros."}, 400
                senha_hash = gerar_hash_senha(senha)
                definir_senha_usuario(conn, id, senha_hash, temporaria=False)

            conn.execute("""
                INSERT INTO admin_auditoria
                (admin_id, empresa, acao, alvo_tipo, alvo_id, detalhes)
                VALUES (?, ?, 'ATUALIZAR_USUARIO', 'usuario', ?, ?)
            """, (
                obter_admin_actor_id(),
                empresa,
                id,
                f"email={email}; perfil={perfil_acesso or 'personalizado'}; permissoes={permissoes}; senha_alterada={'sim' if senha else 'nao'}"
            ))

            conn.commit()
    except sqlite3.IntegrityError:
        return {"erro": "Email já cadastrado."}, 400

    return {"ok": True}


@app.route("/api/usuarios/<int:id>", methods=["DELETE"])
@admin_required
def excluir_usuario_admin(id):
    empresa = session["empresa"]
    with conectar() as conn:
        atual = conn.execute("""
            SELECT email FROM usuarios WHERE id = ? AND empresa = ?
        """, (id, empresa)).fetchone()
        if not atual:
            return {"erro": "Usuário não encontrado."}, 404
        if eh_usuario_proprietario(atual["email"]):
            return {"erro": "O usuario proprietario e protegido e nao pode ser excluido."}, 400
        if atual["email"] == DEV_USER_EMAIL:
            return {"erro": "Este usuário é protegido e não pode ser excluído."}, 400
        conn.execute("""
            DELETE FROM usuarios WHERE id = ? AND empresa = ?
        """, (id, empresa))
        conn.execute("""
            INSERT INTO admin_auditoria
            (admin_id, empresa, acao, alvo_tipo, alvo_id, detalhes)
            VALUES (?, ?, 'EXCLUIR_USUARIO', 'usuario', ?, '')
        """, (obter_admin_actor_id(), empresa, id))
        conn.commit()

    return {"ok": True}


@app.route("/api/admin/auditoria")
@admin_required
def api_admin_auditoria():
    empresa = session["empresa"]
    with conectar() as conn:
        rows = conn.execute("""
            SELECT id, acao, alvo_tipo, alvo_id, detalhes, criado_em
            FROM admin_auditoria
            WHERE empresa = ?
            ORDER BY id DESC
            LIMIT 200
        """, (empresa,)).fetchall()

    return {"logs": [dict(r) for r in rows]}


def _carregar_pacotes_modulo_vendas(conn, empresa):
    tabela = conn.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table' AND name = 'pacotes'
        LIMIT 1
    """).fetchone()
    if not tabela:
        return []

    cols = conn.execute("PRAGMA table_info(pacotes)").fetchall()
    col_names = {c["name"] for c in cols}
    nome_col = None
    for candidato in ("nome", "titulo", "nome_pacote", "pacote"):
        if candidato in col_names:
            nome_col = candidato
            break
    if not nome_col:
        return []

    filtros = []
    params = []
    if "empresa" in col_names:
        filtros.append("empresa = ?")
        params.append(empresa)
    if "ativo" in col_names:
        filtros.append("COALESCE(ativo, 1) = 1")

    where_sql = f" WHERE {' AND '.join(filtros)}" if filtros else ""
    query = f"""
        SELECT {nome_col} AS nome
        FROM pacotes
        {where_sql}
        ORDER BY {nome_col} COLLATE NOCASE ASC
        LIMIT 300
    """
    try:
        rows = conn.execute(query, params).fetchall()
    except Exception:
        return []
    return [((row["nome"] or "").strip()) for row in rows if (row["nome"] or "").strip()]


def _carregar_planos_modulo_vendas():
    planos_cfg = []
    try:
        planos_cfg = listar_planos_assinatura() or []
    except Exception:
        planos_cfg = []

    ordem = ("basico", "medio", "premium")
    nomes = []
    por_id = {str(p.get("id") or "").strip().lower(): p for p in planos_cfg if p}
    for plano_id in ordem:
        cfg = por_id.get(plano_id)
        nome = (cfg.get("nome") or "").strip() if cfg else ""
        if nome:
            nomes.append(nome)
    return nomes


def obter_contexto_modulo_vendas(empresa):
    garantir_tabela_vendas_pipeline()
    with conectar() as conn:
        vendedores_rows = conn.execute("""
            SELECT id, nome, email
            FROM usuarios
            WHERE empresa = ?
            ORDER BY nome COLLATE NOCASE ASC
        """, (empresa,)).fetchall()
        clientes_rows = conn.execute("""
            SELECT nome
            FROM clientes
            WHERE empresa = ?
              AND COALESCE(ativo, 1) = 1
            ORDER BY nome COLLATE NOCASE ASC
            LIMIT 500
        """, (empresa,)).fetchall()
        servicos_rows = conn.execute("""
            SELECT nome
            FROM servicos
            WHERE empresa = ?
            ORDER BY nome COLLATE NOCASE ASC
            LIMIT 300
        """, (empresa,)).fetchall()
        pacotes = _carregar_pacotes_modulo_vendas(conn, empresa)
        planos = _carregar_planos_modulo_vendas()

    vendedores = [
        {
            "id": int(row["id"]),
            "nome": (row["nome"] or "").strip(),
            "email": (row["email"] or "").strip(),
        }
        for row in vendedores_rows
        if (row["nome"] or "").strip()
    ]
    clientes = [((row["nome"] or "").strip()) for row in clientes_rows if (row["nome"] or "").strip()]
    servicos = [((row["nome"] or "").strip()) for row in servicos_rows if (row["nome"] or "").strip()]
    servicos_e_pacotes = []
    vistos = set()
    for nome in (servicos + pacotes + planos):
        chave = nome.strip().lower()
        if not chave or chave in vistos:
            continue
        vistos.add(chave)
        servicos_e_pacotes.append(nome)
    return vendedores, clientes, servicos_e_pacotes


def carregar_dados_modulo_vendas(empresa, vendedor_id=None, status="", periodo="30d"):
    garantir_tabela_vendas_pipeline()

    filtros = ["empresa = ?"]
    params = [empresa]

    vendedor_id = int(vendedor_id or 0)
    if vendedor_id > 0:
        filtros.append("vendedor_id = ?")
        params.append(vendedor_id)

    status_norm = ""
    if status and str(status).strip().lower() not in {"", "todos"}:
        status_norm = normalizar_venda_status(status)
        filtros.append("status = ?")
        params.append(status_norm)

    data_inicio, data_fim = periodo_intervalo_vendas(periodo)
    if data_inicio:
        filtros.append("data_venda >= ?")
        params.append(data_inicio)
    if data_fim:
        filtros.append("data_venda <= ?")
        params.append(data_fim)

    where_sql = " AND ".join(filtros)
    with conectar() as conn:
        rows = conn.execute(f"""
            SELECT
                id,
                cliente_nome,
                servico_nome,
                valor,
                vendedor_id,
                vendedor_nome,
                etapa,
                status,
                origem,
                observacoes,
                data_venda,
                criado_em,
                atualizado_em
            FROM vendas_pipeline
            WHERE {where_sql}
            ORDER BY data_venda DESC, atualizado_em DESC, id DESC
        """, params).fetchall()

    vendas = [serializar_venda_operacional(row) for row in rows]

    funil = []
    abertas = [v for v in vendas if v["status"] not in {"fechado", "perdido"}]
    fechadas = [v for v in vendas if v["status"] == "fechado"]
    mes_atual = date.today().replace(day=1).strftime("%Y-%m-%d")
    fechadas_mes = [v for v in vendas if v["status"] == "fechado" and (v["data_venda"] or "") >= mes_atual]
    valor_pipeline = sum(v["valor"] for v in abertas)
    ticket_medio = (sum(v["valor"] for v in fechadas) / len(fechadas)) if fechadas else 0.0

    for item in SALES_STAGE_OPTIONS:
        cards = [v for v in vendas if v["etapa"] == item["key"]]
        funil.append({
            "key": item["key"],
            "label": item["label"],
            "count": len(cards),
            "total_value": sum(v["valor"] for v in cards),
            "total_value_fmt": f"R$ {formatar_brl(sum(v['valor'] for v in cards))}",
            "sales": cards,
        })

    ranking_bruto = {}
    for venda in vendas:
        vendedor_nome = venda["vendedor_nome"]
        if vendedor_nome not in ranking_bruto:
            ranking_bruto[vendedor_nome] = {
                "vendedor_nome": vendedor_nome,
                "total": 0,
                "fechadas": 0,
                "valor_total": 0.0,
            }
        ranking_bruto[vendedor_nome]["total"] += 1
        ranking_bruto[vendedor_nome]["valor_total"] += venda["valor"]
        if venda["status"] == "fechado":
            ranking_bruto[vendedor_nome]["fechadas"] += 1

    ranking = []
    for payload in ranking_bruto.values():
        total = payload["total"]
        fechadas_count = payload["fechadas"]
        conversao = (fechadas_count / total * 100) if total else 0.0
        ranking.append({
            **payload,
            "valor_total_fmt": f"R$ {formatar_brl(payload['valor_total'])}",
            "conversao_pct": round(conversao, 1),
        })
    ranking.sort(key=lambda item: (-item["fechadas"], -item["valor_total"], item["vendedor_nome"].lower()))

    return {
        "summary": {
            "total_pipeline": len(abertas),
            "total_pipeline_label": "Negociacoes em aberto",
            "valor_pipeline": valor_pipeline,
            "valor_pipeline_fmt": f"R$ {formatar_brl(valor_pipeline)}",
            "valor_pipeline_label": "Valor em aberto",
            "fechadas_mes": len(fechadas_mes),
            "fechadas_mes_label": "Fechadas no mes",
            "ticket_medio": ticket_medio,
            "ticket_medio_fmt": f"R$ {formatar_brl(ticket_medio)}",
            "ticket_medio_label": "Ticket medio fechado",
        },
        "pipeline": funil,
        "sales": vendas,
        "leaderboard": ranking[:6],
    }


def validar_payload_venda(data, empresa):
    vendedores, _clientes, _servicos = obter_contexto_modulo_vendas(empresa)
    vendedores_por_id = {int(v["id"]): v for v in vendedores}

    cliente_nome = (data.get("cliente_nome") or "").strip()
    servico_nome = (data.get("servico_nome") or "").strip()
    vendedor_id = int(data.get("vendedor_id") or 0)
    valor = parse_valor_monetario_input(data.get("valor"))
    status = normalizar_venda_status(data.get("status"))
    etapa = normalizar_venda_etapa(data.get("etapa") or etapa_padrao_por_status_venda(status))
    origem = normalizar_venda_origem(data.get("origem"))
    observacoes = (data.get("observacoes") or "").strip()
    data_venda = (data.get("data_venda") or date.today().strftime("%Y-%m-%d")).strip()

    if not cliente_nome:
        return None, "Informe o cliente da venda."
    if not servico_nome:
        return None, "Informe o serviço ou pacote."
    if valor <= 0:
        return None, "Informe um valor válido para a venda."
    vendedor = vendedores_por_id.get(vendedor_id)
    if not vendedor:
        return None, "Selecione o vendedor responsável."
    try:
        datetime.strptime(data_venda[:10], "%Y-%m-%d")
    except Exception:
        return None, "Informe uma data válida no formato YYYY-MM-DD."

    return {
        "cliente_nome": cliente_nome[:160],
        "servico_nome": servico_nome[:160],
        "valor": valor,
        "vendedor_id": vendedor_id,
        "vendedor_nome": (vendedor["nome"] or "").strip()[:120],
        "etapa": etapa,
        "status": status,
        "origem": origem,
        "observacoes": observacoes[:1500],
        "data_venda": data_venda[:10],
    }, ""


def obter_contexto_modulo_desenvolvimento(empresa):
    garantir_tabelas_desenvolvimento()
    with conectar() as conn:
        responsaveis_rows = conn.execute("""
            SELECT id, nome, email
            FROM usuarios
            WHERE empresa = ?
            ORDER BY nome COLLATE NOCASE ASC
        """, (empresa,)).fetchall()

    responsaveis = [
        {
            "id": int(row["id"]),
            "nome": (row["nome"] or "").strip(),
            "email": (row["email"] or "").strip(),
        }
        for row in responsaveis_rows
        if (row["nome"] or "").strip()
    ]
    return responsaveis


def obter_autor_item_tecnico(empresa):
    usuario_id = int(session.get("usuario_id") or 0)
    if usuario_id <= 0:
        return 0, "Sistema"
    with conectar() as conn:
        row = conn.execute("""
            SELECT nome
            FROM usuarios
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (usuario_id, empresa)).fetchone()
    nome = (row["nome"] or "").strip() if row else ""
    return usuario_id, (nome or "Sistema")


def registrar_log_item_tecnico(conn, item_id, empresa, acao, descricao, autor_id=None, autor_nome=""):
    conn.execute("""
        INSERT INTO desenvolvimento_logs (
            item_id, empresa, acao, descricao, autor_id, autor_nome
        ) VALUES (?, ?, ?, ?, ?, ?)
    """, (
        item_id,
        empresa,
        (acao or "ATUALIZAR").strip().upper()[:40],
        (descricao or "").strip()[:600],
        autor_id,
        (autor_nome or "Sistema").strip()[:120],
    ))


def carregar_dados_modulo_desenvolvimento(empresa, busca="", responsavel_id=None, prioridade="", tipo="", status=""):
    garantir_tabelas_desenvolvimento()

    filtros = ["empresa = ?"]
    params = [empresa]

    busca_txt = (busca or "").strip().lower()
    if busca_txt:
        filtros.append("""
            (
                lower(titulo) LIKE ?
                OR lower(descricao) LIKE ?
                OR lower(COALESCE(tags, '')) LIKE ?
                OR lower(COALESCE(responsavel_nome, '')) LIKE ?
                OR lower(COALESCE(pagina_afetada, '')) LIKE ?
            )
        """)
        busca_param = f"%{busca_txt}%"
        params.extend([busca_param, busca_param, busca_param, busca_param, busca_param])

    responsavel_id = int(responsavel_id or 0)
    if responsavel_id > 0:
        filtros.append("responsavel_id = ?")
        params.append(responsavel_id)

    prioridade_norm = ""
    if prioridade and str(prioridade).strip().lower() not in {"", "todos"}:
        prioridade_norm = normalizar_item_tecnico_prioridade(prioridade)
        filtros.append("prioridade = ?")
        params.append(prioridade_norm)

    tipo_norm = ""
    if tipo and str(tipo).strip().lower() not in {"", "todos"}:
        tipo_norm = normalizar_item_tecnico_tipo(tipo)
        filtros.append("tipo = ?")
        params.append(tipo_norm)

    status_norm = ""
    if status and str(status).strip().lower() not in {"", "todos"}:
        status_norm = normalizar_item_tecnico_status(status)
        filtros.append("status = ?")
        params.append(status_norm)

    where_sql = " AND ".join(filtros)

    with conectar() as conn:
        rows = conn.execute(f"""
            SELECT
                id,
                titulo,
                descricao,
                tipo,
                status,
                prioridade,
                responsavel_id,
                responsavel_nome,
                pagina_afetada,
                origem,
                tags,
                prazo,
                criado_por_usuario_id,
                criado_por_nome,
                atualizado_por_usuario_id,
                atualizado_por_nome,
                concluido_em,
                criado_em,
                atualizado_em
            FROM desenvolvimento_itens
            WHERE {where_sql}
            ORDER BY
                CASE status
                    WHEN 'backlog' THEN 1
                    WHEN 'em_analise' THEN 2
                    WHEN 'em_desenvolvimento' THEN 3
                    WHEN 'em_validacao' THEN 4
                    WHEN 'concluido' THEN 5
                    ELSE 99
                END,
                CASE prioridade
                    WHEN 'critica' THEN 1
                    WHEN 'alta' THEN 2
                    WHEN 'media' THEN 3
                    WHEN 'baixa' THEN 4
                    ELSE 99
                END,
                atualizado_em DESC,
                id DESC
        """, params).fetchall()

        logs_rows = conn.execute("""
            SELECT
                l.id,
                l.item_id,
                l.acao,
                l.descricao,
                l.autor_id,
                l.autor_nome,
                l.criado_em,
                i.titulo AS item_titulo
            FROM desenvolvimento_logs l
            JOIN desenvolvimento_itens i
              ON i.id = l.item_id
             AND i.empresa = l.empresa
            WHERE l.empresa = ?
            ORDER BY l.id DESC
            LIMIT 24
        """, (empresa,)).fetchall()

    itens = [serializar_item_tecnico(row) for row in rows]
    abertas = [item for item in itens if item["status"] != "concluido"]
    backlog = [item for item in itens if item["status"] == "backlog"]
    em_desenvolvimento = [item for item in itens if item["status"] == "em_desenvolvimento"]
    concluidos = [item for item in itens if item["status"] == "concluido"]
    criticos = [item for item in abertas if item["prioridade"] == "critica"]

    kanban = []
    for status_item in DEV_ITEM_STATUS_OPTIONS:
        cards = [item for item in itens if item["status"] == status_item["key"]]
        kanban.append({
            "key": status_item["key"],
            "label": status_item["label"],
            "count": len(cards),
            "items": cards,
        })

    logs = []
    for row in logs_rows:
        logs.append({
            "id": int(row["id"]),
            "item_id": int(row["item_id"]),
            "item_titulo": (row["item_titulo"] or "").strip() or "Item tecnico",
            "acao": (row["acao"] or "").strip(),
            "descricao": (row["descricao"] or "").strip(),
            "autor_id": int(row["autor_id"] or 0),
            "autor_nome": (row["autor_nome"] or "").strip() or "Sistema",
            "criado_em": (row["criado_em"] or "").strip(),
            "criado_em_fmt": formatar_data_hora_br(row["criado_em"]),
        })

    return {
        "summary": {
            "backlog": len(backlog),
            "criticos": len(criticos),
            "em_desenvolvimento": len(em_desenvolvimento),
            "concluidos": len(concluidos),
        },
        "kanban": kanban,
        "items": itens,
        "logs": logs,
    }


def validar_payload_item_tecnico(data, empresa):
    responsaveis = obter_contexto_modulo_desenvolvimento(empresa)
    responsaveis_por_id = {int(item["id"]): item for item in responsaveis}

    titulo = (data.get("titulo") or "").strip()
    descricao = (data.get("descricao") or "").strip()
    tipo = normalizar_item_tecnico_tipo(data.get("tipo"))
    status = normalizar_item_tecnico_status(data.get("status"))
    prioridade = normalizar_item_tecnico_prioridade(data.get("prioridade"))
    responsavel_id = int(data.get("responsavel_id") or 0)
    pagina_afetada = normalizar_item_tecnico_pagina(data.get("pagina_afetada"))
    origem = normalizar_item_tecnico_origem(data.get("origem"))
    tags = limpar_tags_item_tecnico(data.get("tags"))
    prazo = (data.get("prazo") or "").strip()

    if not titulo:
        return None, "Informe o titulo do item."
    if not descricao:
        return None, "Descreva o contexto tecnico do item."
    if prazo:
        try:
            datetime.strptime(prazo[:10], "%Y-%m-%d")
        except Exception:
            return None, "Informe um prazo valido no formato YYYY-MM-DD."

    responsavel = responsaveis_por_id.get(responsavel_id) if responsavel_id > 0 else None
    if responsavel_id > 0 and not responsavel:
        return None, "Selecione um responsavel valido."
    if status in {"em_desenvolvimento", "em_validacao", "concluido"} and not responsavel:
        return None, "Defina um responsavel antes de avancar este item."

    return {
        "titulo": titulo[:180],
        "descricao": descricao[:4000],
        "tipo": tipo,
        "status": status,
        "prioridade": prioridade,
        "responsavel_id": int(responsavel["id"]) if responsavel else None,
        "responsavel_nome": (responsavel["nome"] or "").strip()[:120] if responsavel else "",
        "pagina_afetada": pagina_afetada,
        "origem": origem,
        "tags": serializar_tags_item_tecnico(tags),
        "prazo": prazo[:10] if prazo else "",
    }, ""


@app.route("/admin/controle")
@login_required
@permissao_pagina_required("controle")
def admin_controle():
    return render_template("admin_control_hub.html")


@app.route("/admin/controle/dashboard")
@login_required
@permissao_pagina_required("modulo_dashboard_executivo")
def admin_controle_dashboard():
    empresa = session.get("empresa")
    garantir_tabela_vendas_pipeline()
    garantir_tabelas_marketing()
    garantir_tabelas_support_center()
    garantir_tabelas_desenvolvimento()

    with conectar() as conn:
        mes_atual = date.today().replace(day=1).strftime("%Y-%m-%d")
        vendas_abertas = conn.execute("""
            SELECT COUNT(*) AS total
            FROM vendas_pipeline
            WHERE empresa = ?
              AND status NOT IN ('fechado', 'perdido')
        """, (empresa,)).fetchone()
        vendas_fechadas = conn.execute("""
            SELECT COUNT(*) AS total
            FROM vendas_pipeline
            WHERE empresa = ?
              AND status = 'fechado'
        """, (empresa,)).fetchone()
        vendas_fechadas_mes = conn.execute("""
            SELECT COUNT(*) AS total
            FROM vendas_pipeline
            WHERE empresa = ?
              AND status = 'fechado'
              AND data_venda >= ?
        """, (empresa, mes_atual)).fetchone()
        vendas_valor_aberto = conn.execute("""
            SELECT COALESCE(SUM(valor), 0) AS total
            FROM vendas_pipeline
            WHERE empresa = ?
              AND status NOT IN ('fechado', 'perdido')
        """, (empresa,)).fetchone()
        vendas_ticket_medio = conn.execute("""
            SELECT COALESCE(AVG(valor), 0) AS total
            FROM vendas_pipeline
            WHERE empresa = ? AND status = 'fechado'
        """, (empresa,)).fetchone()

        leads_total = conn.execute("""
            SELECT COUNT(*) AS total
            FROM marketing_leads
            WHERE empresa = ?
        """, (empresa,)).fetchone()
        leads_convertidos = conn.execute("""
            SELECT COUNT(*) AS total
            FROM marketing_leads
            WHERE empresa = ? AND status = 'Convertido'
        """, (empresa,)).fetchone()
        campanhas_ativas = conn.execute("""
            SELECT COUNT(*) AS total
            FROM marketing_campanhas
            WHERE empresa = ? AND status = 'Ativa'
        """, (empresa,)).fetchone()
        campanhas_total = conn.execute("""
            SELECT COUNT(*) AS total
            FROM marketing_campanhas
            WHERE empresa = ?
        """, (empresa,)).fetchone()
        marketing_investimento_total = conn.execute("""
            SELECT COALESCE(SUM(investimento), 0) AS total
            FROM marketing_campanhas
            WHERE empresa = ?
        """, (empresa,)).fetchone()
        melhor_canal = conn.execute("""
            SELECT campanha_nome, COUNT(*) AS total
            FROM marketing_leads
            WHERE empresa = ? AND campanha_nome IS NOT NULL AND campanha_nome != ''
            GROUP BY campanha_nome
            ORDER BY total DESC
            LIMIT 1
        """, (empresa,)).fetchone()

        suporte_abertas = conn.execute("""
            SELECT COUNT(*) AS total
            FROM support_conversations
            WHERE empresa = ?
              AND status IN ('aberto', 'pendente', 'aguardando_cliente')
        """, (empresa,)).fetchone()
        suporte_abertas_hoje = conn.execute("""
            SELECT COUNT(*) AS total
            FROM support_conversations
            WHERE empresa = ?
              AND status IN ('aberto', 'pendente', 'aguardando_cliente')
              AND date(created_at) = date('now')
        """, (empresa,)).fetchone()
        suporte_resolvidas = conn.execute("""
            SELECT COUNT(*) AS total
            FROM support_conversations
            WHERE empresa = ?
              AND status = 'resolvido'
        """, (empresa,)).fetchone()
        suporte_tempo_resposta = conn.execute("""
            SELECT COALESCE(AVG((first_response_ts - created_ts) / 60.0), 0) AS total
            FROM support_conversations
            WHERE empresa = ? AND first_response_ts > 0 AND created_ts > 0
        """, (empresa,)).fetchone()

        dev_abertas = conn.execute("""
            SELECT COUNT(*) AS total
            FROM desenvolvimento_itens
            WHERE empresa = ? AND status != 'concluido'
        """, (empresa,)).fetchone()
        dev_backlog = conn.execute("""
            SELECT COUNT(*) AS total
            FROM desenvolvimento_itens
            WHERE empresa = ? AND status = 'backlog'
        """, (empresa,)).fetchone()
        dev_andamento = conn.execute("""
            SELECT COUNT(*) AS total
            FROM desenvolvimento_itens
            WHERE empresa = ? AND status IN ('em_analise', 'em_desenvolvimento', 'em_validacao')
        """, (empresa,)).fetchone()
        dev_concluidos_mes = conn.execute("""
            SELECT COUNT(*) AS total
            FROM desenvolvimento_itens
            WHERE empresa = ? AND status = 'concluido'
              AND COALESCE(concluido_em, '') >= ?
        """, (empresa, mes_atual)).fetchone()

    total_leads = int(leads_total["total"] or 0) if leads_total else 0
    convertidos = int(leads_convertidos["total"] or 0) if leads_convertidos else 0
    conversao_pct = round((convertidos / total_leads * 100), 1) if total_leads else 0
    campanhas_total_num = int(campanhas_total["total"] or 0) if campanhas_total else 0
    leads_por_campanha = round((total_leads / campanhas_total_num), 1) if campanhas_total_num else 0
    investimento_total = float(marketing_investimento_total["total"] or 0) if marketing_investimento_total else 0
    custo_por_lead = (investimento_total / total_leads) if total_leads else 0

    exec_summary = {
        "vendas_abertas": int(vendas_abertas["total"] or 0) if vendas_abertas else 0,
        "vendas_fechadas": int(vendas_fechadas["total"] or 0) if vendas_fechadas else 0,
        "vendas_fechadas_mes": int(vendas_fechadas_mes["total"] or 0) if vendas_fechadas_mes else 0,
        "vendas_valor_aberto": float(vendas_valor_aberto["total"] or 0) if vendas_valor_aberto else 0,
        "vendas_valor_aberto_fmt": f"R$ {formatar_brl(float(vendas_valor_aberto['total'] or 0))}" if vendas_valor_aberto else "R$ 0,00",
        "vendas_ticket_medio": float(vendas_ticket_medio["total"] or 0) if vendas_ticket_medio else 0,
        "vendas_ticket_medio_fmt": f"R$ {formatar_brl(float(vendas_ticket_medio['total'] or 0))}" if vendas_ticket_medio else "R$ 0,00",
        "leads_total": total_leads,
        "campanhas_ativas": int(campanhas_ativas["total"] or 0) if campanhas_ativas else 0,
        "conversao_pct": conversao_pct,
        "melhor_canal": (melhor_canal["campanha_nome"] if melhor_canal else "--") or "--",
        "custo_por_lead": custo_por_lead,
        "custo_por_lead_fmt": f"R$ {formatar_brl(custo_por_lead)}",
        "leads_por_campanha": leads_por_campanha,
        "suporte_abertas": int(suporte_abertas["total"] or 0) if suporte_abertas else 0,
        "suporte_abertas_hoje": int(suporte_abertas_hoje["total"] or 0) if suporte_abertas_hoje else 0,
        "suporte_resolvidas": int(suporte_resolvidas["total"] or 0) if suporte_resolvidas else 0,
        "suporte_tempo_resposta_min": int(round(float(suporte_tempo_resposta["total"] or 0))) if suporte_tempo_resposta else 0,
        "dev_abertas": int(dev_abertas["total"] or 0) if dev_abertas else 0,
        "dev_backlog": int(dev_backlog["total"] or 0) if dev_backlog else 0,
        "dev_andamento": int(dev_andamento["total"] or 0) if dev_andamento else 0,
        "dev_concluidos_mes": int(dev_concluidos_mes["total"] or 0) if dev_concluidos_mes else 0,
    }

    return render_template("admin_analytics.html", exec_summary=exec_summary)


@app.route("/admin/controle/vendas")
@login_required
@permissao_pagina_required("modulo_vendas")
def admin_controle_vendas():
    empresa = session.get("empresa")
    vendedores, clientes, servicos = obter_contexto_modulo_vendas(empresa)
    planos_cfg = [p for p in listar_planos_assinatura() if p]
    planos_permitidos = {"basico", "medio", "premium"}
    sales_plan_prices = [
        {
            "id": plano["id"],
            "nome": plano.get("nome") or f"Plano {plano['id']}",
            "preco": float(plano.get("preco") or 0),
        }
        for plano in planos_cfg
        if (plano.get("id") or "").strip().lower() in planos_permitidos
    ]
    return render_template(
        "admin_sales_hub.html",
        sales_sellers=vendedores,
        sales_client_names=clientes,
        sales_service_names=servicos,
        sales_plan_prices=sales_plan_prices,
        sales_stage_options=SALES_STAGE_OPTIONS,
        sales_status_options=SALES_STATUS_OPTIONS,
        sales_origin_options=SALES_ORIGIN_OPTIONS,
        sales_today=date.today().strftime("%Y-%m-%d"),
        sales_default_seller_id=int(session.get("usuario_id") or 0),
    )


@app.route("/admin/controle/suporte")
@login_required
@permissao_pagina_required("modulo_suporte")
def admin_controle_suporte():
    return render_template(
        "admin_support_center.html",
        support_operator=_obter_operador_suporte_atual(),
    )


@app.route("/admin/controle/marketing")
@login_required
@permissao_pagina_required("modulo_marketing")
def admin_controle_marketing():
    marketing_summary = [
        {
            "key": "campanhas_ativas",
            "label": "Campanhas ativas",
            "value": "0",
            "helper": "Espaço pronto para concentrar as campanhas em andamento.",
        },
        {
            "key": "leads",
            "label": "Leads do período",
            "value": "0",
            "helper": "Aquisição de novos interessados ainda sem fonte conectada.",
        },
        {
            "key": "conversao",
            "label": "Conversão marketing -> vendas",
            "value": "0%",
            "helper": "Da geração do lead até a passagem para o comercial.",
        },
        {
            "key": "melhor_canal",
            "label": "Canal com melhor resposta",
            "value": "--",
            "helper": "Será preenchido quando os canais estiverem integrados.",
        },
    ]

    acquisition_channels = [
        {
            "title": "Campanhas",
            "description": "Central para consolidar as frentes que estão trazendo atenção, clique e demanda para a Goagendy.",
            "tag": "Planejamento",
        },
        {
            "title": "Leads",
            "description": "Visão única das entradas, qualidade dos contatos e velocidade de repasse para o comercial.",
            "tag": "Captação",
        },
        {
            "title": "Estratégias",
            "description": "Leitura dos movimentos que mais geram resposta, recorrência e tração de novos clientes.",
            "tag": "Otimização",
        },
    ]

    marketing_journey = [
        {
            "stage": "Atração",
            "headline": "Como estamos chamando a atenção do mercado",
            "text": "Mapeie campanhas, canais e mensagens que colocam a marca na frente dos clientes certos.",
        },
        {
            "stage": "Captura",
            "headline": "Como o interesse vira lead",
            "text": "Entenda qual fonte gera mais entradas, com melhor custo e mais potencial de conversão.",
        },
        {
            "stage": "Escala",
            "headline": "Como a estratégia cresce sem perder eficiência",
            "text": "Compare o que está trazendo volume contra o que está trazendo clientes com maior aderência.",
        },
    ]

    return render_template(
        "admin_marketing_hub.html",
        marketing_summary=marketing_summary,
        acquisition_channels=acquisition_channels,
        marketing_journey=marketing_journey,
    )


@app.route("/api/admin/marketing/overview")
@login_required
@permissao_pagina_required("modulo_marketing")
def api_marketing_overview():
    empresa = session.get("empresa")
    garantir_tabelas_marketing()
    with conectar() as conn:
        campanhas = conn.execute("""
            SELECT id, nome, canal, investimento, status
            FROM marketing_campanhas
            WHERE empresa = ?
            ORDER BY id DESC
        """, (empresa,)).fetchall()
        leads = conn.execute("""
            SELECT id, nome, telefone, campanha_id, campanha_nome, status, responsavel
            FROM marketing_leads
            WHERE empresa = ?
            ORDER BY id DESC
        """, (empresa,)).fetchall()
        estrategias = conn.execute("""
            SELECT id, nome, canal, objetivo, status, responsavel
            FROM marketing_estrategias
            WHERE empresa = ?
            ORDER BY id DESC
        """, (empresa,)).fetchall()

    campanhas_list = [dict(r) for r in campanhas]
    leads_list = [dict(r) for r in leads]
    estrategias_list = [dict(r) for r in estrategias]

    total_leads = len(leads_list)
    convertidos = len([l for l in leads_list if (l.get("status") or "").lower() == "convertido"])
    conversao = (convertidos / total_leads * 100) if total_leads else 0
    campanhas_ativas = len([c for c in campanhas_list if (c.get("status") or "").lower() == "ativa"])
    investimento_total = sum(float(c.get("investimento") or 0) for c in campanhas_list)
    custo_por_lead = (investimento_total / total_leads) if total_leads else 0

    canal_counts = {}
    for lead in leads_list:
        canal = (lead.get("campanha_nome") or "").strip()
        if not canal:
            continue
        canal_counts[canal] = canal_counts.get(canal, 0) + 1
    melhor_canal = max(canal_counts.items(), key=lambda x: x[1])[0] if canal_counts else "--"

    return {
        "campanhas": campanhas_list,
        "leads": leads_list,
        "estrategias": estrategias_list,
        "kpis": {
            "leads": total_leads,
            "conversao": round(conversao, 1),
            "campanhas_ativas": campanhas_ativas,
            "custo_por_lead": custo_por_lead,
            "melhor_canal": melhor_canal,
        }
    }


@app.route("/api/admin/marketing/campanhas", methods=["POST"])
@login_required
@permissao_pagina_required("modulo_marketing")
def api_marketing_campanha_criar():
    empresa = session.get("empresa")
    garantir_tabelas_marketing()
    data = request.get_json(silent=True) or {}
    nome = (data.get("nome") or "").strip()
    canal = (data.get("canal") or "").strip()
    investimento = float(data.get("investimento") or 0)
    status = (data.get("status") or "Ativa").strip()
    if not nome or not canal:
        return {"erro": "Informe nome e canal."}, 400
    with conectar() as conn:
        conn.execute("""
            INSERT INTO marketing_campanhas (nome, canal, investimento, status, empresa)
            VALUES (?, ?, ?, ?, ?)
        """, (nome, canal, investimento, status, empresa))
        conn.commit()
    return {"ok": True}


@app.route("/api/admin/marketing/leads", methods=["POST"])
@login_required
@permissao_pagina_required("modulo_marketing")
def api_marketing_lead_criar():
    empresa = session.get("empresa")
    garantir_tabelas_marketing()
    data = request.get_json(silent=True) or {}
    nome = (data.get("nome") or "").strip()
    telefone = (data.get("telefone") or "").strip()
    campanha_id = int(data.get("campanha_id") or 0)
    status = (data.get("status") or "Novo").strip()
    responsavel = (data.get("responsavel") or "").strip()
    if not nome or campanha_id <= 0:
        return {"erro": "Informe o nome do lead e a campanha."}, 400
    with conectar() as conn:
        campanha = conn.execute("""
            SELECT nome
            FROM marketing_campanhas
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (campanha_id, empresa)).fetchone()
        if not campanha:
            return {"erro": "Campanha invalida."}, 400
        campanha_nome = (campanha["nome"] or "").strip()
        conn.execute("""
            INSERT INTO marketing_leads (nome, telefone, campanha_id, campanha_nome, status, responsavel, empresa)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (nome, telefone, campanha_id, campanha_nome, status, responsavel, empresa))
        conn.commit()
    return {"ok": True}


@app.route("/api/admin/marketing/estrategias", methods=["POST"])
@login_required
@permissao_pagina_required("modulo_marketing")
def api_marketing_estrategia_criar():
    empresa = session.get("empresa")
    garantir_tabelas_marketing()
    data = request.get_json(silent=True) or {}
    nome = (data.get("nome") or "").strip()
    canal = (data.get("canal") or "").strip()
    objetivo = (data.get("objetivo") or "").strip()
    status = (data.get("status") or "Ativa").strip()
    responsavel = (data.get("responsavel") or "").strip()
    if not nome or not canal:
        return {"erro": "Informe nome e canal."}, 400
    with conectar() as conn:
        conn.execute("""
            INSERT INTO marketing_estrategias (nome, canal, objetivo, status, responsavel, empresa)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (nome, canal, objetivo, status, responsavel, empresa))
        conn.commit()
    return {"ok": True}


@app.route("/api/admin/marketing/leads/<int:lead_id>/status", methods=["POST"])
@login_required
@permissao_pagina_required("modulo_marketing")
def api_marketing_lead_status(lead_id):
    empresa = session.get("empresa")
    garantir_tabelas_marketing()
    data = request.get_json(silent=True) or {}
    status = (data.get("status") or "").strip()
    if not status:
        return {"erro": "Informe o status."}, 400
    with conectar() as conn:
        conn.execute("""
            UPDATE marketing_leads
            SET status = ?, atualizado_em = datetime('now')
            WHERE id = ? AND empresa = ?
        """, (status, lead_id, empresa))
        conn.commit()
    return {"ok": True}


@app.route("/admin/controle/desenvolvedor")
@login_required
@permissao_pagina_required("modulo_desenvolvedor")
def admin_controle_desenvolvedor():
    empresa = session.get("empresa")
    responsaveis = obter_contexto_modulo_desenvolvimento(empresa)
    return render_template(
        "admin_development_hub.html",
        dev_item_type_options=DEV_ITEM_TYPE_OPTIONS,
        dev_item_status_options=DEV_ITEM_STATUS_OPTIONS,
        dev_item_priority_options=DEV_ITEM_PRIORITY_OPTIONS,
        dev_item_origin_options=DEV_ITEM_ORIGIN_OPTIONS,
        dev_item_page_options=DEV_ITEM_PAGE_OPTIONS,
        dev_item_tag_suggestions=DEV_ITEM_TAG_SUGGESTIONS,
        dev_responsaveis=responsaveis,
        dev_default_responsavel_id=int(session.get("usuario_id") or 0),
    )


@app.route("/api/admin/desenvolvimento")
@login_required
@permissao_pagina_required("modulo_desenvolvedor")
def api_admin_desenvolvimento():
    empresa = session.get("empresa")
    busca = (request.args.get("busca") or "").strip()
    responsavel_id = request.args.get("responsavel_id")
    prioridade = (request.args.get("prioridade") or "").strip()
    tipo = (request.args.get("tipo") or "").strip()
    status = (request.args.get("status") or "").strip()
    return carregar_dados_modulo_desenvolvimento(
        empresa,
        busca=busca,
        responsavel_id=responsavel_id,
        prioridade=prioridade,
        tipo=tipo,
        status=status,
    )


@app.route("/api/admin/desenvolvimento", methods=["POST"])
@login_required
@permissao_pagina_required("modulo_desenvolvedor")
def api_admin_desenvolvimento_criar():
    empresa = session.get("empresa")
    data = request.get_json(silent=True) or {}
    payload, erro = validar_payload_item_tecnico(data, empresa)
    if erro:
        return {"erro": erro}, 400

    autor_id, autor_nome = obter_autor_item_tecnico(empresa)
    concluido_em = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S") if payload["status"] == "concluido" else None

    with conectar() as conn:
        conn.execute("""
            INSERT INTO desenvolvimento_itens (
                empresa, titulo, descricao, tipo, status, prioridade,
                responsavel_id, responsavel_nome, pagina_afetada, origem,
                tags, prazo, criado_por_usuario_id, criado_por_nome,
                atualizado_por_usuario_id, atualizado_por_nome, concluido_em
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            empresa,
            payload["titulo"],
            payload["descricao"],
            payload["tipo"],
            payload["status"],
            payload["prioridade"],
            payload["responsavel_id"],
            payload["responsavel_nome"],
            payload["pagina_afetada"],
            payload["origem"],
            payload["tags"],
            payload["prazo"],
            autor_id,
            autor_nome,
            autor_id,
            autor_nome,
            concluido_em,
        ))
        item_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        registrar_log_item_tecnico(
            conn,
            item_id,
            empresa,
            "CRIADO",
            f"{autor_nome} criou o item em {DEV_ITEM_STATUS_LABELS.get(payload['status'], 'Backlog')}.",
            autor_id=autor_id,
            autor_nome=autor_nome,
        )
        conn.commit()

    return {"ok": True, "id": int(item_id)}


@app.route("/api/admin/desenvolvimento/<int:item_id>", methods=["PUT"])
@login_required
@permissao_pagina_required("modulo_desenvolvedor")
def api_admin_desenvolvimento_atualizar(item_id):
    empresa = session.get("empresa")
    data = request.get_json(silent=True) or {}
    payload, erro = validar_payload_item_tecnico(data, empresa)
    if erro:
        return {"erro": erro}, 400

    autor_id, autor_nome = obter_autor_item_tecnico(empresa)

    with conectar() as conn:
        atual = conn.execute("""
            SELECT
                id, titulo, descricao, tipo, status, prioridade,
                responsavel_id, responsavel_nome, pagina_afetada, origem,
                tags, prazo, concluido_em
            FROM desenvolvimento_itens
            WHERE id = ? AND empresa = ?
        """, (item_id, empresa)).fetchone()
        if not atual:
            return {"erro": "Item tecnico nao encontrado."}, 404

        status_anterior = normalizar_item_tecnico_status(atual["status"])
        responsavel_anterior_nome = (atual["responsavel_nome"] or "").strip() or "Sem responsavel"
        concluido_em = atual["concluido_em"]
        if payload["status"] == "concluido" and status_anterior != "concluido":
            concluido_em = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        elif payload["status"] != "concluido":
            concluido_em = None

        conn.execute("""
            UPDATE desenvolvimento_itens
            SET titulo = ?,
                descricao = ?,
                tipo = ?,
                status = ?,
                prioridade = ?,
                responsavel_id = ?,
                responsavel_nome = ?,
                pagina_afetada = ?,
                origem = ?,
                tags = ?,
                prazo = ?,
                atualizado_por_usuario_id = ?,
                atualizado_por_nome = ?,
                concluido_em = ?,
                atualizado_em = datetime('now')
            WHERE id = ? AND empresa = ?
        """, (
            payload["titulo"],
            payload["descricao"],
            payload["tipo"],
            payload["status"],
            payload["prioridade"],
            payload["responsavel_id"],
            payload["responsavel_nome"],
            payload["pagina_afetada"],
            payload["origem"],
            payload["tags"],
            payload["prazo"],
            autor_id,
            autor_nome,
            concluido_em,
            item_id,
            empresa,
        ))

        if status_anterior != payload["status"]:
            registrar_log_item_tecnico(
                conn,
                item_id,
                empresa,
                "STATUS",
                f"{autor_nome} moveu de {DEV_ITEM_STATUS_LABELS.get(status_anterior, 'Backlog')} para {DEV_ITEM_STATUS_LABELS.get(payload['status'], 'Backlog')}.",
                autor_id=autor_id,
                autor_nome=autor_nome,
            )

        responsavel_novo_nome = payload["responsavel_nome"] or "Sem responsavel"
        if responsavel_anterior_nome != responsavel_novo_nome:
            registrar_log_item_tecnico(
                conn,
                item_id,
                empresa,
                "RESPONSAVEL",
                f"{autor_nome} alterou o responsavel de {responsavel_anterior_nome} para {responsavel_novo_nome}.",
                autor_id=autor_id,
                autor_nome=autor_nome,
            )

        detalhes = []
        if (atual["tipo"] or "") != payload["tipo"]:
            detalhes.append(f"tipo para {DEV_ITEM_TYPE_LABELS.get(payload['tipo'], 'Tarefa')}")
        if (atual["prioridade"] or "") != payload["prioridade"]:
            detalhes.append(f"prioridade para {DEV_ITEM_PRIORITY_LABELS.get(payload['prioridade'], 'Media')}")
        if normalizar_item_tecnico_pagina(atual["pagina_afetada"]) != payload["pagina_afetada"]:
            detalhes.append(f"pagina afetada para {DEV_ITEM_PAGE_LABELS.get(payload['pagina_afetada'], 'Outra') if payload['pagina_afetada'] else 'Nao definida'}")
        if normalizar_item_tecnico_origem(atual["origem"]) != payload["origem"]:
            detalhes.append(f"origem para {DEV_ITEM_ORIGIN_LABELS.get(payload['origem'], 'Interno')}")
        if serializar_tags_item_tecnico(atual["tags"]) != payload["tags"]:
            detalhes.append("tags")
        if ((atual["prazo"] or "").strip() != payload["prazo"]):
            detalhes.append("prazo")
        if ((atual["titulo"] or "").strip() != payload["titulo"]):
            detalhes.append("titulo")
        if ((atual["descricao"] or "").strip() != payload["descricao"]):
            detalhes.append("descricao")
        if detalhes:
            registrar_log_item_tecnico(
                conn,
                item_id,
                empresa,
                "ATUALIZADO",
                f"{autor_nome} atualizou: {', '.join(detalhes)}.",
                autor_id=autor_id,
                autor_nome=autor_nome,
            )

        conn.commit()

    return {"ok": True}


@app.route("/api/admin/desenvolvimento/<int:item_id>/status", methods=["POST"])
@login_required
@permissao_pagina_required("modulo_desenvolvedor")
def api_admin_desenvolvimento_mover_status(item_id):
    empresa = session.get("empresa")
    data = request.get_json(silent=True) or {}
    status = normalizar_item_tecnico_status(data.get("status"))
    autor_id, autor_nome = obter_autor_item_tecnico(empresa)

    with conectar() as conn:
        atual = conn.execute("""
            SELECT id, status, responsavel_id, responsavel_nome
            FROM desenvolvimento_itens
            WHERE id = ? AND empresa = ?
        """, (item_id, empresa)).fetchone()
        if not atual:
            return {"erro": "Item tecnico nao encontrado."}, 404
        if status in {"em_desenvolvimento", "em_validacao", "concluido"} and not int(atual["responsavel_id"] or 0):
            return {"erro": "Defina um responsavel antes de avancar este item."}, 400

        status_anterior = normalizar_item_tecnico_status(atual["status"])
        concluido_em = None
        if status == "concluido":
            concluido_em = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        conn.execute("""
            UPDATE desenvolvimento_itens
            SET status = ?,
                atualizado_por_usuario_id = ?,
                atualizado_por_nome = ?,
                concluido_em = ?,
                atualizado_em = datetime('now')
            WHERE id = ? AND empresa = ?
        """, (
            status,
            autor_id,
            autor_nome,
            concluido_em,
            item_id,
            empresa,
        ))
        registrar_log_item_tecnico(
            conn,
            item_id,
            empresa,
            "STATUS",
            f"{autor_nome} moveu de {DEV_ITEM_STATUS_LABELS.get(status_anterior, 'Backlog')} para {DEV_ITEM_STATUS_LABELS.get(status, 'Backlog')}.",
            autor_id=autor_id,
            autor_nome=autor_nome,
        )
        conn.commit()

    return {"ok": True, "status": status}


@app.route("/api/admin/vendas")
@login_required
@permissao_pagina_required("modulo_vendas")
def api_admin_vendas():
    empresa = session.get("empresa")
    vendedor_id = request.args.get("vendedor_id")
    status = (request.args.get("status") or "").strip()
    periodo = (request.args.get("periodo") or "30d").strip().lower()
    return carregar_dados_modulo_vendas(empresa, vendedor_id=vendedor_id, status=status, periodo=periodo)


@app.route("/api/admin/vendas", methods=["POST"])
@login_required
@permissao_pagina_required("modulo_vendas")
def api_admin_vendas_criar():
    empresa = session.get("empresa")
    data = request.get_json(silent=True) or {}
    payload, erro = validar_payload_venda(data, empresa)
    if erro:
        return {"erro": erro}, 400

    with conectar() as conn:
        conn.execute("""
            INSERT INTO vendas_pipeline (
                empresa, cliente_nome, servico_nome, valor,
                vendedor_id, vendedor_nome, etapa, status,
                origem, observacoes, data_venda,
                criado_por_usuario_id, atualizado_por_usuario_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            empresa,
            payload["cliente_nome"],
            payload["servico_nome"],
            payload["valor"],
            payload["vendedor_id"],
            payload["vendedor_nome"],
            payload["etapa"],
            payload["status"],
            payload["origem"],
            payload["observacoes"],
            payload["data_venda"],
            session.get("usuario_id"),
            session.get("usuario_id"),
        ))
        venda_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.commit()

    return {"ok": True, "id": int(venda_id)}


@app.route("/api/admin/vendas/<int:venda_id>", methods=["PUT"])
@login_required
@permissao_pagina_required("modulo_vendas")
def api_admin_vendas_atualizar(venda_id):
    empresa = session.get("empresa")
    data = request.get_json(silent=True) or {}
    payload, erro = validar_payload_venda(data, empresa)
    if erro:
        return {"erro": erro}, 400

    with conectar() as conn:
        atual = conn.execute("""
            SELECT id
            FROM vendas_pipeline
            WHERE id = ? AND empresa = ?
        """, (venda_id, empresa)).fetchone()
        if not atual:
            return {"erro": "Venda nao encontrada."}, 404

        conn.execute("""
            UPDATE vendas_pipeline
            SET cliente_nome = ?,
                servico_nome = ?,
                valor = ?,
                vendedor_id = ?,
                vendedor_nome = ?,
                etapa = ?,
                status = ?,
                origem = ?,
                observacoes = ?,
                data_venda = ?,
                atualizado_por_usuario_id = ?,
                atualizado_em = datetime('now')
            WHERE id = ? AND empresa = ?
        """, (
            payload["cliente_nome"],
            payload["servico_nome"],
            payload["valor"],
            payload["vendedor_id"],
            payload["vendedor_nome"],
            payload["etapa"],
            payload["status"],
            payload["origem"],
            payload["observacoes"],
            payload["data_venda"],
            session.get("usuario_id"),
            venda_id,
            empresa,
        ))
        conn.commit()

    return {"ok": True}


@app.route("/api/admin/vendas/<int:venda_id>/etapa", methods=["POST"])
@login_required
@permissao_pagina_required("modulo_vendas")
def api_admin_vendas_mover_etapa(venda_id):
    empresa = session.get("empresa")
    data = request.get_json(silent=True) or {}
    etapa = normalizar_venda_etapa(data.get("etapa"))

    with conectar() as conn:
        atual = conn.execute("""
            SELECT id
            FROM vendas_pipeline
            WHERE id = ? AND empresa = ?
        """, (venda_id, empresa)).fetchone()
        if not atual:
            return {"erro": "Venda nao encontrada."}, 404

        conn.execute("""
            UPDATE vendas_pipeline
            SET etapa = ?,
                atualizado_por_usuario_id = ?,
                atualizado_em = datetime('now')
            WHERE id = ? AND empresa = ?
        """, (
            etapa,
            session.get("usuario_id"),
            venda_id,
            empresa,
        ))
        conn.commit()

    return {"ok": True, "etapa": etapa}


@app.route("/api/admin/analytics")
@login_required
@permissao_pagina_required("modulo_dashboard_executivo")
def api_admin_analytics():
    empresa = session["empresa"]
    periodo = (request.args.get("periodo") or "dia").lower()
    realtime = (request.args.get("realtime") or "0") == "1"
    inicio_param = (request.args.get("inicio") or "").strip()
    fim_param = (request.args.get("fim") or "").strip()
    garantir_tabela_login_events()
    garantir_tabela_error_events()

    agora_ts = int(time.time())
    fim_ts = agora_ts
    if (inicio_param and not fim_param) or (fim_param and not inicio_param):
        return {"erro": "Informe data inicial e final para usar filtro por intervalo."}, 400
    if inicio_param and fim_param:
        try:
            inicio_dt = datetime.strptime(inicio_param, "%Y-%m-%d")
            fim_dt = datetime.strptime(fim_param, "%Y-%m-%d")
        except ValueError:
            return {"erro": "Periodo invalido. Use datas no formato YYYY-MM-DD."}, 400
        if fim_dt < inicio_dt:
            return {"erro": "Data final nao pode ser menor que a data inicial."}, 400
        inicio_ts = int(inicio_dt.timestamp())
        fim_ts = int((fim_dt + timedelta(days=1)).timestamp()) - 1
        periodo_segundos = max(1, (fim_ts - inicio_ts) + 1)
        realtime = False
        periodo = "personalizado"
    elif realtime:
        inicio_ts = agora_ts - 300  # 5 minutos
        fim_ts = agora_ts
        periodo_segundos = 300
    else:
        if periodo == "mes":
            inicio_ts = agora_ts - (30 * 24 * 3600)
            periodo_segundos = 30 * 24 * 3600
        elif periodo == "semana":
            inicio_ts = agora_ts - (7 * 24 * 3600)
            periodo_segundos = 7 * 24 * 3600
        else:
            inicio_ts = agora_ts - (24 * 3600)
            periodo_segundos = 24 * 3600

    with conectar() as conn:
        total_views = conn.execute("""
            SELECT COUNT(*) AS total
            FROM login_events
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
        """, (empresa, inicio_ts, fim_ts)).fetchone()["total"]

        dau = conn.execute("""
            SELECT COUNT(DISTINCT user_id) AS total
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
        """, (empresa, agora_ts - (24 * 3600), fim_ts)).fetchone()["total"]

        mau = conn.execute("""
            SELECT COUNT(DISTINCT user_id) AS total
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
        """, (empresa, agora_ts - (30 * 24 * 3600), fim_ts)).fetchone()["total"]

        paginas = conn.execute("""
            SELECT path, COUNT(*) AS total
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
              AND path NOT IN ('/__dev_reload_marker', '__dev_reload_marker')
              AND path NOT LIKE '/__dev_reload_marker/%'
            GROUP BY path
            ORDER BY total DESC
            LIMIT 10
        """, (empresa, inicio_ts, fim_ts)).fetchall()

        usuarios_freq = conn.execute("""
            SELECT user_id, user_nome, user_email, COUNT(*) AS total, MAX(created_ts) AS ultimo_ts
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
            GROUP BY user_id, user_nome, user_email
            ORDER BY total DESC
            LIMIT 50
        """, (empresa, inicio_ts, fim_ts)).fetchall()

        sessoes = conn.execute("""
            SELECT sess_id, user_id, MIN(created_ts) AS inicio_ts, MAX(created_ts) AS fim_ts
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
            GROUP BY sess_id, user_id
        """, (empresa, inicio_ts, fim_ts)).fetchall()

        sessoes_ativas = conn.execute("""
            SELECT COUNT(DISTINCT sess_id) AS total
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
        """, (empresa, agora_ts - 300, fim_ts)).fetchone()["total"]

        total_page_views = conn.execute("""
            SELECT COUNT(*) AS total
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
        """, (empresa, inicio_ts, fim_ts)).fetchone()["total"]

        usuarios_ativos = conn.execute("""
            SELECT u.id, u.nome, u.email, u.status_assinatura,
                   (SELECT MAX(created_ts) FROM page_views pv
                    WHERE pv.user_id = u.id AND pv.empresa = ?) AS ultimo_ts
            FROM usuarios u
            WHERE u.empresa = ?
              AND COALESCE(u.is_blocked, 0) = 0
              AND lower(COALESCE(u.status_assinatura, '')) IN ('ativo', 'active')
              AND lower(COALESCE(u.plan_type, u.plano, '')) NOT IN ('trial', 'teste')
              AND u.id = (
                    SELECT MIN(u2.id)
                    FROM usuarios u2
                    WHERE u2.empresa = u.empresa
              )
            ORDER BY u.nome
        """, (empresa, empresa)).fetchall()

        usuarios_trial_gratis = conn.execute("""
            SELECT COUNT(DISTINCT pv.user_id) AS total
            FROM page_views pv
            JOIN usuarios u
              ON u.id = pv.user_id
             AND u.empresa = pv.empresa
            WHERE pv.empresa = ?
              AND pv.created_ts >= ? AND pv.created_ts <= ?
              AND lower(COALESCE(u.plan_type, u.plano, '')) IN ('trial', 'teste')
              AND COALESCE(u.is_blocked, 0) = 0
              AND lower(COALESCE(u.subscription_status, u.status_assinatura, 'trial')) IN ('trial', 'teste')
              AND (
                    u.trial_end_date IS NULL
                    OR datetime(u.trial_end_date) > datetime('now')
                  )
        """, (empresa, inicio_ts, fim_ts)).fetchone()["total"]

        usuarios_assinatura_ativa = conn.execute("""
            SELECT COUNT(DISTINCT pv.user_id) AS total
            FROM page_views pv
            JOIN usuarios u
              ON u.id = pv.user_id
             AND u.empresa = pv.empresa
            WHERE pv.empresa = ?
              AND pv.created_ts >= ? AND pv.created_ts <= ?
              AND COALESCE(u.is_blocked, 0) = 0
              AND lower(COALESCE(u.status_assinatura, '')) IN ('ativo', 'active')
              AND lower(COALESCE(u.plan_type, u.plano, '')) NOT IN ('trial', 'teste')
              AND u.id = (
                    SELECT MIN(u2.id)
                    FROM usuarios u2
                    WHERE u2.empresa = u.empresa
              )
        """, (empresa, inicio_ts, fim_ts)).fetchone()["total"]

        serie = conn.execute("""
            SELECT date(datetime(created_ts, 'unixepoch')) AS dia, COUNT(*) AS total
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
            GROUP BY date(datetime(created_ts, 'unixepoch'))
            ORDER BY dia
        """, (empresa, inicio_ts, fim_ts)).fetchall()

        erros_paginas = conn.execute("""
            SELECT path, COUNT(*) AS total, MAX(created_ts) AS ultimo_ts
            FROM error_events
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
            GROUP BY path
            ORDER BY total DESC
            LIMIT 10
        """, (empresa, inicio_ts, fim_ts)).fetchall()

        recorrentes = conn.execute("""
            SELECT COUNT(DISTINCT user_id) AS total
            FROM page_views
            WHERE empresa = ?
              AND created_ts >= ?
              AND created_ts <= ?
              AND user_id IN (
                  SELECT DISTINCT user_id
                  FROM page_views
                  WHERE empresa = ?
                    AND created_ts >= ?
                    AND created_ts < ?
              )
        """, (empresa, inicio_ts, fim_ts, empresa, inicio_ts - periodo_segundos, inicio_ts)).fetchone()["total"]

        base_7d = conn.execute("""
            SELECT COUNT(DISTINCT user_id) AS total
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
        """, (empresa, fim_ts - (7 * 24 * 3600), fim_ts)).fetchone()["total"]

        recorrentes_7d = conn.execute("""
            SELECT COUNT(DISTINCT user_id) AS total
            FROM page_views
            WHERE empresa = ?
              AND created_ts >= ?
              AND created_ts <= ?
              AND user_id IN (
                  SELECT DISTINCT user_id
                  FROM page_views
                  WHERE empresa = ?
                    AND created_ts >= ?
                    AND created_ts < ?
              )
        """, (
            empresa,
            fim_ts - (7 * 24 * 3600),
            fim_ts,
            empresa,
            fim_ts - (14 * 24 * 3600),
            fim_ts - (7 * 24 * 3600),
        )).fetchone()["total"]

        base_30d = conn.execute("""
            SELECT COUNT(DISTINCT user_id) AS total
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
        """, (empresa, fim_ts - (30 * 24 * 3600), fim_ts)).fetchone()["total"]

        recorrentes_30d = conn.execute("""
            SELECT COUNT(DISTINCT user_id) AS total
            FROM page_views
            WHERE empresa = ?
              AND created_ts >= ?
              AND created_ts <= ?
              AND user_id IN (
                  SELECT DISTINCT user_id
                  FROM page_views
                  WHERE empresa = ?
                    AND created_ts >= ?
                    AND created_ts < ?
              )
        """, (
            empresa,
            fim_ts - (30 * 24 * 3600),
            fim_ts,
            empresa,
            fim_ts - (60 * 24 * 3600),
            fim_ts - (30 * 24 * 3600),
        )).fetchone()["total"]

        detalhes_total_acessos = conn.execute("""
            SELECT
                user_id,
                MAX(user_nome) AS nome,
                MAX(user_email) AS email,
                COUNT(*) AS total,
                MAX(created_ts) AS ultimo_ts
            FROM login_events
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
            GROUP BY user_id
            ORDER BY total DESC, ultimo_ts DESC
            LIMIT 100
        """, (empresa, inicio_ts, fim_ts)).fetchall()

        detalhes_sessoes_ativas = conn.execute("""
            SELECT
                user_id,
                MAX(user_nome) AS nome,
                MAX(user_email) AS email,
                COUNT(DISTINCT sess_id) AS sessoes_ativas,
                MAX(created_ts) AS ultimo_ts
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
            GROUP BY user_id
            ORDER BY sessoes_ativas DESC, ultimo_ts DESC
            LIMIT 100
        """, (empresa, agora_ts - 300, fim_ts)).fetchall()

        detalhes_dau = conn.execute("""
            SELECT
                user_id,
                MAX(user_nome) AS nome,
                MAX(user_email) AS email,
                COUNT(*) AS pageviews_24h,
                MAX(created_ts) AS ultimo_ts
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
            GROUP BY user_id
            ORDER BY pageviews_24h DESC, ultimo_ts DESC
            LIMIT 100
        """, (empresa, agora_ts - (24 * 3600), fim_ts)).fetchall()

        detalhes_mau = conn.execute("""
            SELECT
                user_id,
                MAX(user_nome) AS nome,
                MAX(user_email) AS email,
                COUNT(*) AS pageviews_30d,
                MAX(created_ts) AS ultimo_ts
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
            GROUP BY user_id
            ORDER BY pageviews_30d DESC, ultimo_ts DESC
            LIMIT 100
        """, (empresa, agora_ts - (30 * 24 * 3600), fim_ts)).fetchall()

        detalhes_retorno = conn.execute("""
            SELECT
                pv.user_id,
                MAX(pv.user_nome) AS nome,
                MAX(pv.user_email) AS email,
                COUNT(*) AS eventos_periodo,
                MAX(pv.created_ts) AS ultimo_ts
            FROM page_views pv
            WHERE pv.empresa = ?
              AND pv.created_ts >= ?
              AND pv.created_ts <= ?
              AND pv.user_id IN (
                  SELECT DISTINCT user_id
                  FROM page_views
                  WHERE empresa = ?
                    AND created_ts >= ?
                    AND created_ts < ?
              )
            GROUP BY pv.user_id
            ORDER BY eventos_periodo DESC, ultimo_ts DESC
            LIMIT 100
        """, (empresa, inicio_ts, fim_ts, empresa, inicio_ts - periodo_segundos, inicio_ts)).fetchall()

        detalhes_retorno_7d = conn.execute("""
            SELECT
                pv.user_id,
                MAX(pv.user_nome) AS nome,
                MAX(pv.user_email) AS email,
                COUNT(*) AS eventos_7d,
                MAX(pv.created_ts) AS ultimo_ts
            FROM page_views pv
            WHERE pv.empresa = ?
              AND pv.created_ts >= ?
              AND pv.created_ts <= ?
              AND pv.user_id IN (
                  SELECT DISTINCT user_id
                  FROM page_views
                  WHERE empresa = ?
                    AND created_ts >= ?
                    AND created_ts < ?
              )
            GROUP BY pv.user_id
            ORDER BY eventos_7d DESC, ultimo_ts DESC
            LIMIT 100
        """, (
            empresa,
            fim_ts - (7 * 24 * 3600),
            fim_ts,
            empresa,
            fim_ts - (14 * 24 * 3600),
            fim_ts - (7 * 24 * 3600),
        )).fetchall()

        detalhes_retorno_30d = conn.execute("""
            SELECT
                pv.user_id,
                MAX(pv.user_nome) AS nome,
                MAX(pv.user_email) AS email,
                COUNT(*) AS eventos_30d,
                MAX(pv.created_ts) AS ultimo_ts
            FROM page_views pv
            WHERE pv.empresa = ?
              AND pv.created_ts >= ?
              AND pv.created_ts <= ?
              AND pv.user_id IN (
                  SELECT DISTINCT user_id
                  FROM page_views
                  WHERE empresa = ?
                    AND created_ts >= ?
                    AND created_ts < ?
              )
            GROUP BY pv.user_id
            ORDER BY eventos_30d DESC, ultimo_ts DESC
            LIMIT 100
        """, (
            empresa,
            fim_ts - (30 * 24 * 3600),
            fim_ts,
            empresa,
            fim_ts - (60 * 24 * 3600),
            fim_ts - (30 * 24 * 3600),
        )).fetchall()

        detalhes_trial_ativo = conn.execute("""
            SELECT
                id,
                nome,
                email,
                empresa,
                trial_end_date,
                subscription_status,
                status_assinatura,
                is_blocked
            FROM usuarios
            WHERE empresa = ?
              AND lower(COALESCE(plan_type, plano, '')) IN ('trial', 'teste')
              AND COALESCE(is_blocked, 0) = 0
              AND lower(COALESCE(subscription_status, status_assinatura, 'trial')) IN ('trial', 'teste')
              AND (
                    trial_end_date IS NULL
                    OR datetime(trial_end_date) > datetime('now')
              )
            ORDER BY trial_end_date ASC, nome ASC
            LIMIT 100
        """, (empresa,)).fetchall()

        detalhes_assinatura_ativa = conn.execute("""
            SELECT
                u.id,
                u.nome,
                u.email,
                u.empresa,
                u.status_assinatura,
                u.plan_type,
                u.pago_em
            FROM usuarios u
            WHERE u.empresa = ?
              AND COALESCE(u.is_blocked, 0) = 0
              AND lower(COALESCE(u.status_assinatura, '')) IN ('ativo', 'active')
              AND lower(COALESCE(u.plan_type, u.plano, '')) NOT IN ('trial', 'teste')
              AND u.id = (
                    SELECT MIN(u2.id)
                    FROM usuarios u2
                    WHERE u2.empresa = u.empresa
              )
            ORDER BY u.nome ASC
            LIMIT 100
        """, (empresa,)).fetchall()

        detalhes_paginas_sessao = conn.execute("""
            SELECT
                user_id,
                MAX(user_nome) AS nome,
                MAX(user_email) AS email,
                COUNT(DISTINCT sess_id) AS sessoes,
                COUNT(*) AS total_paginas
            FROM page_views
            WHERE empresa = ? AND created_ts >= ? AND created_ts <= ?
            GROUP BY user_id
            ORDER BY total_paginas DESC
            LIMIT 100
        """, (empresa, inicio_ts, fim_ts)).fetchall()

    duracoes = {}
    duracao_total = 0
    qtd_sessoes = 0
    for s in sessoes:
        inicio = s["inicio_ts"] or 0
        fim = s["fim_ts"] or 0
        if fim < inicio:
            continue
        dur = fim - inicio
        duracao_total += dur
        qtd_sessoes += 1
        duracoes.setdefault(s["user_id"], []).append(dur)

    media_geral = int(duracao_total / qtd_sessoes) if qtd_sessoes else 0
    paginas_por_sessao = round((total_page_views / qtd_sessoes), 2) if qtd_sessoes else 0
    taxa_retorno = round((recorrentes / max(1, dau)) * 100, 2) if dau else 0
    taxa_retorno_7d = round((recorrentes_7d / max(1, base_7d)) * 100, 2) if base_7d else 0
    taxa_retorno_30d = round((recorrentes_30d / max(1, base_30d)) * 100, 2) if base_30d else 0

    usuarios_freq_out = []
    for r in usuarios_freq:
        medias = duracoes.get(r["user_id"], [])
        media_user = int(sum(medias) / len(medias)) if medias else 0
        usuarios_freq_out.append({
            "user_id": r["user_id"],
            "nome": r["user_nome"],
            "email": r["user_email"],
            "total": r["total"],
            "ultimo_ts": r["ultimo_ts"],
            "tempo_medio": media_user
        })

    detalhes_paginas_sessao_out = []
    for r in detalhes_paginas_sessao:
        sessoes_user = int(r["sessoes"] or 0)
        total_paginas_user = int(r["total_paginas"] or 0)
        media_paginas = round((total_paginas_user / sessoes_user), 2) if sessoes_user else 0
        detalhes_paginas_sessao_out.append({
            "user_id": r["user_id"],
            "nome": r["nome"],
            "email": r["email"],
            "sessoes": sessoes_user,
            "total_paginas": total_paginas_user,
            "paginas_por_sessao": media_paginas,
        })

    return {
        "realtime": realtime,
        "periodo": periodo,
        "total_views": total_views,
        "media_sessao": media_geral,
        "paginas_por_sessao": paginas_por_sessao,
        "sessoes_ativas": sessoes_ativas,
        "dau": dau,
        "mau": mau,
        "retorno_usuarios": recorrentes,
        "taxa_retorno": taxa_retorno,
        "retencao_7d": {
            "recorrentes": recorrentes_7d,
            "total": base_7d,
            "taxa": taxa_retorno_7d,
        },
        "retencao_30d": {
            "recorrentes": recorrentes_30d,
            "total": base_30d,
            "taxa": taxa_retorno_30d,
        },
        "usuarios_trial_gratis": usuarios_trial_gratis,
        "usuarios_assinatura_ativa": usuarios_assinatura_ativa,
        "paginas": [dict(p) for p in paginas],
        "usuarios_freq": usuarios_freq_out,
        "usuarios_ativos": [dict(u) for u in usuarios_ativos],
        "serie": [dict(s) for s in serie],
        "erros_paginas": [dict(e) for e in erros_paginas],
        "detalhes_cards": {
            "total_acessos": [dict(x) for x in detalhes_total_acessos],
            "tempo_medio_navegacao": usuarios_freq_out,
            "sessoes_ativas": [dict(x) for x in detalhes_sessoes_ativas],
            "dau": [dict(x) for x in detalhes_dau],
            "mau": [dict(x) for x in detalhes_mau],
            "retencao": [dict(x) for x in detalhes_retorno],
            "retencao_7d": [dict(x) for x in detalhes_retorno_7d],
            "retencao_30d": [dict(x) for x in detalhes_retorno_30d],
            "paginas_por_sessao": detalhes_paginas_sessao_out,
            "usuarios_trial_gratis": [dict(x) for x in detalhes_trial_ativo],
            "usuarios_assinatura_ativa": [dict(x) for x in detalhes_assinatura_ativa],
        }
    }


@app.route("/api/admin/usuarios-trial/export")
@login_required
@permissao_pagina_required("modulo_dashboard_executivo")
def api_admin_exportar_usuarios_trial():
    tipo = (request.args.get("tipo") or "ativo").strip().lower()
    campos = (request.args.get("campos") or "").strip().lower()
    if tipo not in ("ativo", "encerrado"):
        return {"erro": "Tipo invalido. Use 'ativo' ou 'encerrado'."}, 400

    agora = datetime.utcnow()
    usuarios_csv = []

    with conectar() as conn:
        rows = conn.execute("""
            SELECT
                id,
                nome,
                email,
                numero,
                empresa,
                trial_start_date,
                trial_end_date,
                subscription_status,
                status_assinatura,
                is_blocked
            FROM usuarios
            WHERE lower(COALESCE(plan_type, plano, '')) IN ('trial', 'teste')
            ORDER BY empresa ASC, nome ASC, id ASC
        """).fetchall()

    for r in rows:
        trial_end_dt = _parse_sqlite_dt(r["trial_end_date"])
        dias_restantes = None
        if trial_end_dt:
            dias_restantes = int((trial_end_dt - agora).total_seconds() // 86400)

        status_sub = (r["subscription_status"] or "").strip().lower()
        status_ass = (r["status_assinatura"] or "").strip().lower() if "status_assinatura" in r.keys() else ""
        bloqueado = bool(r["is_blocked"])
        expirado_por_data = bool(trial_end_dt and trial_end_dt <= agora)

        status_trial = status_sub in ("trial", "teste") or status_ass in ("trial", "teste")
        ativo = (not bloqueado) and status_trial and (not expirado_por_data)
        encerrado = bloqueado or (status_sub == "expired") or expirado_por_data or (not status_trial)

        if tipo == "ativo" and not ativo:
            continue
        if tipo == "encerrado" and not encerrado:
            continue

        if campos == "basico":
            usuarios_csv.append({
                "nome": r["nome"] or "",
                "email": r["email"] or "",
                "telefone": r["numero"] or "",
                "empresa": r["empresa"] or "",
            })
        else:
            usuarios_csv.append({
                "id": r["id"],
                "nome": r["nome"] or "",
                "email": r["email"] or "",
                "telefone": r["numero"] or "",
                "empresa": r["empresa"] or "",
                "periodo_trial": "Ativo (7 dias gratis)" if ativo else "Encerrado",
                "trial_inicio": r["trial_start_date"] or "",
                "trial_fim": r["trial_end_date"] or "",
                "dias_restantes": max(0, dias_restantes) if dias_restantes is not None else "",
                "status_sistema": status_sub or "",
                "bloqueado": "Sim" if bloqueado else "Nao",
            })

    if campos == "basico" and Workbook is not None:
        wb = Workbook()
        ws = wb.active
        ws.title = "Usuarios em teste gratis"
        ws.append(["Nome", "E-mail", "Telefone", "Empresa"])
        for u in usuarios_csv:
            ws.append([
                u.get("nome", ""),
                u.get("email", ""),
                u.get("telefone", ""),
                u.get("empresa", ""),
            ])
        ws.column_dimensions["A"].width = 34
        ws.column_dimensions["B"].width = 36
        ws.column_dimensions["C"].width = 18
        ws.column_dimensions["D"].width = 24

        xlsx_io = BytesIO()
        wb.save(xlsx_io)
        xlsx_io.seek(0)
        filename = f"usuarios_teste_gratis_{date.today().strftime('%Y%m%d')}.xlsx"
        return send_file(
            xlsx_io,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=filename,
        )

    output = StringIO()
    if campos == "basico":
        fieldnames = ["nome", "email", "telefone", "empresa"]
    else:
        fieldnames = [
            "id",
            "nome",
            "email",
            "telefone",
            "empresa",
            "periodo_trial",
            "trial_inicio",
            "trial_fim",
            "dias_restantes",
            "status_sistema",
            "bloqueado",
        ]
    writer = csv.DictWriter(output, fieldnames=fieldnames, delimiter=";", lineterminator="\n")
    writer.writeheader()
    writer.writerows(usuarios_csv)

    if campos == "basico":
        filename = f"usuarios_teste_gratis_{date.today().strftime('%Y%m%d')}.csv"
    else:
        sufixo = "trial_ativo_7_dias" if tipo == "ativo" else "trial_encerrado"
        filename = f"usuarios_{sufixo}_{date.today().strftime('%Y%m%d')}.csv"

    resp = make_response("\ufeff" + output.getvalue())
    resp.headers["Content-Type"] = "text/csv; charset=utf-8"
    resp.headers["Content-Disposition"] = f"attachment; filename={filename}"
    return resp


@app.route("/api/admin/support-analytics")
@login_required
@qualquer_permissao_required("modulo_suporte", "modulo_dashboard_executivo")
def api_admin_support_analytics():
    empresa = session["empresa"]
    periodo = (request.args.get("periodo") or "dia").lower()
    realtime = (request.args.get("realtime") or "0") == "1"
    garantir_tabela_support_chat_events()

    agora_ts = int(time.time())
    if realtime:
        inicio_ts = agora_ts - 300
    else:
        if periodo == "mes":
            inicio_ts = agora_ts - (30 * 24 * 3600)
        elif periodo == "semana":
            inicio_ts = agora_ts - (7 * 24 * 3600)
        else:
            inicio_ts = agora_ts - (24 * 3600)

    with conectar() as conn:
        total_turns = conn.execute("""
            SELECT COUNT(*) AS total
            FROM support_chat_events
            WHERE empresa = ?
              AND created_ts >= ?
              AND event_type = 'chat_turn'
              AND status = 'ok'
        """, (empresa, inicio_ts)).fetchone()["total"]

        total_erros = conn.execute("""
            SELECT COUNT(*) AS total
            FROM support_chat_events
            WHERE empresa = ?
              AND created_ts >= ?
              AND event_type = 'chat_turn'
              AND status = 'erro'
        """, (empresa, inicio_ts)).fetchone()["total"]

        fallback_cliente = conn.execute("""
            SELECT COUNT(*) AS total
            FROM support_chat_events
            WHERE empresa = ?
              AND created_ts >= ?
              AND event_type = 'client_fallback'
        """, (empresa, inicio_ts)).fetchone()["total"]

        avg_conf = conn.execute("""
            SELECT AVG(confidence) AS media
            FROM support_chat_events
            WHERE empresa = ?
              AND created_ts >= ?
              AND event_type = 'chat_turn'
              AND status = 'ok'
        """, (empresa, inicio_ts)).fetchone()["media"]

        intents = conn.execute("""
            SELECT COALESCE(NULLIF(resolved_intent, ''), NULLIF(detected_intent, ''), 'desconhecido') AS intent,
                   COUNT(*) AS total
            FROM support_chat_events
            WHERE empresa = ?
              AND created_ts >= ?
              AND event_type = 'chat_turn'
              AND status = 'ok'
            GROUP BY intent
            ORDER BY total DESC
            LIMIT 12
        """, (empresa, inicio_ts)).fetchall()

        response_types = conn.execute("""
            SELECT COALESCE(NULLIF(response_type, ''), 'general') AS response_type,
                   COUNT(*) AS total
            FROM support_chat_events
            WHERE empresa = ?
              AND created_ts >= ?
              AND event_type = 'chat_turn'
              AND status = 'ok'
            GROUP BY response_type
            ORDER BY total DESC
            LIMIT 12
        """, (empresa, inicio_ts)).fetchall()

        erros = conn.execute("""
            SELECT COALESCE(NULLIF(error_code, ''), 'erro_desconhecido') AS error_code,
                   COUNT(*) AS total
            FROM support_chat_events
            WHERE empresa = ?
              AND created_ts >= ?
              AND status = 'erro'
            GROUP BY error_code
            ORDER BY total DESC
            LIMIT 10
        """, (empresa, inicio_ts)).fetchall()

        serie = conn.execute("""
            SELECT date(datetime(created_ts, 'unixepoch')) AS dia,
                   SUM(CASE WHEN event_type='chat_turn' AND status='ok' THEN 1 ELSE 0 END) AS turns_ok,
                   SUM(CASE WHEN event_type='chat_turn' AND status='erro' THEN 1 ELSE 0 END) AS turns_erro,
                   SUM(CASE WHEN event_type='client_fallback' THEN 1 ELSE 0 END) AS fallbacks
            FROM support_chat_events
            WHERE empresa = ?
              AND created_ts >= ?
            GROUP BY date(datetime(created_ts, 'unixepoch'))
            ORDER BY dia
        """, (empresa, inicio_ts)).fetchall()

    base_fallback = total_turns + fallback_cliente
    taxa_fallback = round((fallback_cliente / base_fallback) * 100, 2) if base_fallback else 0.0
    taxa_erro = round((total_erros / max(1, total_turns + total_erros)) * 100, 2) if (total_turns + total_erros) else 0.0

    return {
        "realtime": realtime,
        "periodo": periodo,
        "total_turns": total_turns,
        "total_erros": total_erros,
        "fallback_cliente": fallback_cliente,
        "taxa_fallback": taxa_fallback,
        "taxa_erro": taxa_erro,
        "confidence_media": round(float(avg_conf or 0.0), 4),
        "intents": [dict(r) for r in intents],
        "response_types": [dict(r) for r in response_types],
        "erros": [dict(r) for r in erros],
        "serie": [dict(r) for r in serie],
    }


SUPORTE_STATUS_VALIDOS = ("aberto", "pendente", "aguardando_cliente", "resolvido")
SUPORTE_PRIORIDADES_VALIDAS = ("baixa", "normal", "alta", "critica")
SUPORTE_PLANOS_MANUAIS = ("basico", "medio", "premium")


def _status_suporte_normalizado(status):
    valor = (status or "aberto").strip().lower()
    return valor if valor in SUPORTE_STATUS_VALIDOS else "aberto"


def _prioridade_suporte_normalizada(prioridade):
    valor = (prioridade or "normal").strip().lower()
    return valor if valor in SUPORTE_PRIORIDADES_VALIDAS else "normal"


def _status_suporte_label(status):
    return {
        "aberto": "Aberto",
        "pendente": "Pendente",
        "aguardando_cliente": "Aguardando cliente",
        "resolvido": "Resolvido",
    }.get(_status_suporte_normalizado(status), "Aberto")


def _prioridade_suporte_label(prioridade):
    return {
        "baixa": "Baixa",
        "normal": "Normal",
        "alta": "Alta",
        "critica": "Crítica",
    }.get(_prioridade_suporte_normalizada(prioridade), "Normal")


def _plano_suporte_label(plano):
    valor = (plano or "").strip().lower()
    return {
        "basico": "Básico",
        "medio": "Padrão",
        "premium": "Premium",
        "trial": "Trial",
    }.get(valor, valor.title() if valor else "Sem plano")


def _titulo_contexto_suporte(path):
    caminho = (path or "").strip().lower()
    exatos = {
        "/agenda": "Agenda",
        "/clientes": "Clientes",
        "/crm": "CRM",
        "/checkout": "Check-out",
        "/servicos": "Serviços",
        "/relatorios": "Relatórios",
        "/dashboard": "Dashboard",
        "/despesas": "Despesas",
        "/configuracao": "Configurações",
        "/tutorial": "Tutorial",
        "/faq": "FAQ",
        "/init": "Início",
    }
    if caminho in exatos:
        return exatos[caminho]
    if caminho.startswith("/configuracao/"):
        return "Configurações"
    if caminho.startswith("/clientes"):
        return "Clientes"
    if caminho.startswith("/servicos"):
        return "Serviços"
    if caminho.startswith("/agenda"):
        return "Agenda"
    if caminho.startswith("/crm"):
        return "CRM"
    return "Atendimento no sistema"


def _preview_mensagem_suporte(texto="", attachment_name=""):
    base = str(texto or "").strip()
    if not base and attachment_name:
        base = f"Arquivo enviado: {attachment_name}"
    base = re.sub(r"\s+", " ", base)
    if len(base) > 140:
        base = base[:137].rstrip() + "..."
    return base or "Nova interação de suporte"


def garantir_tabelas_support_center():
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS support_conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                empresa TEXT NOT NULL,
                user_id INTEGER,
                cliente_nome TEXT,
                cliente_email TEXT,
                cliente_numero TEXT,
                assunto TEXT,
                source_path TEXT,
                status TEXT NOT NULL DEFAULT 'aberto',
                prioridade TEXT NOT NULL DEFAULT 'normal',
                origem TEXT NOT NULL DEFAULT 'chat_widget',
                automacao_ativa INTEGER NOT NULL DEFAULT 1,
                iniciado_por_automacao INTEGER NOT NULL DEFAULT 0,
                atendimento_assumido_por TEXT,
                admin_responsavel TEXT,
                unread_admin_count INTEGER NOT NULL DEFAULT 0,
                unread_client_count INTEGER NOT NULL DEFAULT 0,
                last_message_preview TEXT,
                last_message_at TEXT,
                last_message_ts INTEGER NOT NULL DEFAULT 0,
                first_response_ts INTEGER,
                resolved_at TEXT,
                resolved_ts INTEGER,
                resolved_by_name TEXT,
                resolved_by_email TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                created_ts INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT DEFAULT (datetime('now')),
                updated_ts INTEGER NOT NULL DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS support_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                empresa TEXT NOT NULL,
                user_id INTEGER,
                sender_type TEXT NOT NULL,
                sender_name TEXT,
                sender_email TEXT,
                body TEXT,
                attachment_name TEXT,
                attachment_path TEXT,
                attachment_mime TEXT,
                attachment_size INTEGER NOT NULL DEFAULT 0,
                is_automation INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now')),
                created_ts INTEGER NOT NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_support_conversations_empresa_last_ts ON support_conversations (empresa, last_message_ts)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_support_conversations_status ON support_conversations (status, prioridade, last_message_ts)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_support_messages_conversation_ts ON support_messages (conversation_id, created_ts)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_support_messages_empresa_ts ON support_messages (empresa, created_ts)")

        cols_conv = {c[1] for c in conn.execute("PRAGMA table_info(support_conversations)").fetchall()}
        conv_defaults = {
            "cliente_nome": "TEXT",
            "cliente_email": "TEXT",
            "cliente_numero": "TEXT",
            "assunto": "TEXT",
            "source_path": "TEXT",
            "status": "TEXT NOT NULL DEFAULT 'aberto'",
            "prioridade": "TEXT NOT NULL DEFAULT 'normal'",
            "origem": "TEXT NOT NULL DEFAULT 'chat_widget'",
            "automacao_ativa": "INTEGER NOT NULL DEFAULT 1",
            "iniciado_por_automacao": "INTEGER NOT NULL DEFAULT 0",
            "atendimento_assumido_por": "TEXT",
            "admin_responsavel": "TEXT",
            "unread_admin_count": "INTEGER NOT NULL DEFAULT 0",
            "unread_client_count": "INTEGER NOT NULL DEFAULT 0",
            "last_message_preview": "TEXT",
            "last_message_at": "TEXT",
            "last_message_ts": "INTEGER NOT NULL DEFAULT 0",
            "first_response_ts": "INTEGER",
            "resolved_at": "TEXT",
            "resolved_ts": "INTEGER",
            "resolved_by_name": "TEXT",
            "resolved_by_email": "TEXT",
            "created_ts": "INTEGER NOT NULL DEFAULT 0",
            "updated_ts": "INTEGER NOT NULL DEFAULT 0",
        }
        for coluna, definicao in conv_defaults.items():
            if coluna not in cols_conv:
                conn.execute(f"ALTER TABLE support_conversations ADD COLUMN {coluna} {definicao}")

        cols_msg = {c[1] for c in conn.execute("PRAGMA table_info(support_messages)").fetchall()}
        msg_defaults = {
            "sender_name": "TEXT",
            "sender_email": "TEXT",
            "body": "TEXT",
            "attachment_name": "TEXT",
            "attachment_path": "TEXT",
            "attachment_mime": "TEXT",
            "attachment_size": "INTEGER NOT NULL DEFAULT 0",
            "is_automation": "INTEGER NOT NULL DEFAULT 0",
        }
        for coluna, definicao in msg_defaults.items():
            if coluna not in cols_msg:
                conn.execute(f"ALTER TABLE support_messages ADD COLUMN {coluna} {definicao}")

        conn.commit()


def _snapshot_cliente_suporte(conn, empresa, user_id=None):
    row = None
    if user_id:
        row = conn.execute("""
            SELECT id, nome, email, numero, plano, plan_type, status_assinatura, subscription_status, pago_em, is_blocked,
                   COALESCE(senha_temporaria_ativa, 0) AS senha_temporaria_ativa,
                   senha_temporaria_gerada_em
            FROM usuarios
            WHERE empresa = ? AND id = ?
            LIMIT 1
        """, (empresa, user_id)).fetchone()
    if not row:
        row = conn.execute("""
            SELECT id, nome, email, numero, plano, plan_type, status_assinatura, subscription_status, pago_em, is_blocked,
                   COALESCE(senha_temporaria_ativa, 0) AS senha_temporaria_ativa,
                   senha_temporaria_gerada_em
            FROM usuarios
            WHERE empresa = ?
            ORDER BY id ASC
            LIMIT 1
        """, (empresa,)).fetchone()
    return row


def _buscar_usuario_empresa(conn, empresa, user_id=None, email=""):
    empresa_txt = (empresa or "").strip()
    email_norm = normalizar_email(email)
    row = None
    if conn is None or not empresa_txt:
        return None
    if user_id:
        try:
            row = conn.execute("""
                SELECT id, nome, email, empresa
                FROM usuarios
                WHERE id = ? AND empresa = ?
                LIMIT 1
            """, (int(user_id), empresa_txt)).fetchone()
        except Exception:
            row = None
    if not row and email_norm:
        row = conn.execute("""
            SELECT id, nome, email, empresa
            FROM usuarios
            WHERE empresa = ?
              AND lower(email) = ?
            LIMIT 1
        """, (empresa_txt, email_norm)).fetchone()
    return row


def _serializar_identidade_suporte(nome="", email="", empresa="", user_id=None, role_key="operator", default_name="Operador"):
    email_norm = normalizar_email(email)
    nome_txt = str(nome or "").strip()
    role_final = (role_key or "operator").strip().lower()

    if not nome_txt and email_norm:
        nome_txt = email_norm
    if not nome_txt:
        nome_txt = default_name

    if role_final in {"operator", "owner"} and email_norm and eh_usuario_proprietario(email_norm):
        role_final = "owner"

    role_label = {
        "queue": "Fila geral",
        "owner": "Suporte",
        "operator": "Suporte",
        "client": "Cliente",
        "bot": "Automação",
        "system": "Sistema",
    }.get(role_final, "Suporte")

    return {
        "user_id": int(user_id) if user_id else None,
        "display_name": nome_txt,
        "email": email_norm,
        "role_key": role_final,
        "role_label": role_label,
        "is_owner": role_final == "owner",
        "empresa": (empresa or "").strip(),
    }


def _resolver_operador_suporte(conn, empresa, nome_bruto="", email_bruto=""):
    nome_txt = str(nome_bruto or "").strip()
    email_txt = str(email_bruto or "").strip()
    if not email_txt and "@" in nome_txt:
        email_txt = nome_txt
        nome_txt = ""

    row = _buscar_usuario_empresa(conn, empresa, email=email_txt)
    nome_final = nome_txt or ((row["nome"] if row else "") or "")
    email_final = (row["email"] if row else "") or email_txt

    if not nome_final and not email_final:
        return _serializar_identidade_suporte(
            nome="Fila geral",
            email="",
            empresa=empresa,
            role_key="queue",
            default_name="Fila geral",
        )

    return _serializar_identidade_suporte(
        nome=nome_final,
        email=email_final,
        empresa=empresa,
        user_id=(row["id"] if row else None),
        role_key="operator",
        default_name="Operador",
    )


def _resolver_cliente_suporte(conn, empresa, user_id=None, nome_bruto="", email_bruto=""):
    nome_txt = str(nome_bruto or "").strip()
    email_txt = str(email_bruto or "").strip()
    row = _buscar_usuario_empresa(conn, empresa, user_id=user_id, email=email_txt)
    nome_final = (row["nome"] if row else "") or nome_txt
    email_final = (row["email"] if row else "") or email_txt
    return _serializar_identidade_suporte(
        nome=nome_final,
        email=email_final,
        empresa=empresa,
        user_id=(row["id"] if row else user_id),
        role_key="client",
        default_name="Cliente",
    )


def _obter_operador_suporte_atual(conn=None):
    empresa = session.get("empresa") or ""
    usuario_id = session.get("usuario_id")
    admin_email = obter_email_admin() or ""
    close_conn = False
    if conn is None:
        conn = conectar()
        close_conn = True
    try:
        row = _buscar_usuario_empresa(conn, empresa, user_id=usuario_id, email=admin_email)
        nome_final = (row["nome"] if row else "") or "Operador"
        email_final = (row["email"] if row else "") or admin_email
        return _serializar_identidade_suporte(
            nome=nome_final,
            email=email_final,
            empresa=empresa,
            user_id=(row["id"] if row else usuario_id),
            role_key="operator",
            default_name="Operador",
        )
    finally:
        if close_conn and conn is not None:
            conn.close()


def _obter_ou_criar_conversa_suporte(conn, empresa, user_id=None, path="", assunto="", origem="chat_widget"):
    garantir_tabelas_support_center()
    user_lookup = int(user_id or 0)
    existente = conn.execute("""
        SELECT *
        FROM support_conversations
        WHERE empresa = ?
          AND COALESCE(user_id, 0) = ?
          AND status IN ('aberto', 'pendente', 'aguardando_cliente')
        ORDER BY last_message_ts DESC, id DESC
        LIMIT 1
    """, (empresa, user_lookup)).fetchone()
    if existente:
        snapshot = _snapshot_cliente_suporte(conn, empresa, existente["user_id"] or user_id)
        conn.execute("""
            UPDATE support_conversations
            SET cliente_nome = COALESCE(?, cliente_nome),
                cliente_email = COALESCE(?, cliente_email),
                cliente_numero = COALESCE(?, cliente_numero),
                source_path = COALESCE(NULLIF(?, ''), source_path),
                updated_at = datetime('now')
            WHERE id = ?
        """, (
            snapshot["nome"] if snapshot else None,
            snapshot["email"] if snapshot else None,
            snapshot["numero"] if snapshot else None,
            path,
            existente["id"],
        ))
        return int(existente["id"])

    snapshot = _snapshot_cliente_suporte(conn, empresa, user_id)
    agora_ts = int(time.time())
    assunto_final = (assunto or "").strip() or f"Suporte em {_titulo_contexto_suporte(path)}"
    conn.execute("""
        INSERT INTO support_conversations
        (
            empresa, user_id, cliente_nome, cliente_email, cliente_numero, assunto,
            source_path, status, prioridade, origem, automacao_ativa, iniciado_por_automacao,
            unread_admin_count, unread_client_count, created_ts, updated_ts
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, 'aberto', 'normal', ?, ?, ?, 0, 0, ?, ?)
    """, (
        empresa,
        int(snapshot["id"]) if snapshot else (int(user_id) if user_id else None),
        snapshot["nome"] if snapshot else "",
        snapshot["email"] if snapshot else "",
        snapshot["numero"] if snapshot else "",
        assunto_final[:180],
        (path or "")[:240],
        (origem or "chat_widget")[:40],
        1 if origem == "chat_widget" else 0,
        1 if origem == "chat_widget" else 0,
        agora_ts,
        agora_ts,
    ))
    return int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])


def _registrar_mensagem_suporte(
    conn,
    empresa,
    user_id=None,
    conversation_id=None,
    sender_type="client",
    sender_name="",
    sender_email="",
    body="",
    path="",
    attachment=None,
    is_automation=False,
    assunto="",
):
    garantir_tabelas_support_center()
    texto = str(body or "").strip()
    attachment = attachment or {}
    attachment_name = str(attachment.get("name") or "").strip()
    if not texto and not attachment_name:
        return int(conversation_id or 0)

    if not conversation_id:
        conversation_id = _obter_ou_criar_conversa_suporte(
            conn,
            empresa=empresa,
            user_id=user_id,
            path=path,
            assunto=assunto or _preview_mensagem_suporte(texto, attachment_name),
            origem="chat_widget" if sender_type in {"client", "bot"} else "admin_console",
        )

    conversa = conn.execute("""
        SELECT *
        FROM support_conversations
        WHERE id = ?
        LIMIT 1
    """, (conversation_id,)).fetchone()
    if not conversa:
        return 0

    agora_ts = int(time.time())
    sender_type = (sender_type or "client").strip().lower()
    preview = _preview_mensagem_suporte(texto, attachment_name)
    unread_admin = int(conversa["unread_admin_count"] or 0)
    unread_client = int(conversa["unread_client_count"] or 0)
    status = _status_suporte_normalizado(conversa["status"])
    prioridade = _prioridade_suporte_normalizada(conversa["prioridade"])
    first_response_ts = conversa["first_response_ts"]
    resolved_at = conversa["resolved_at"]
    resolved_ts = conversa["resolved_ts"]
    resolved_by_name = conversa["resolved_by_name"] or ""
    resolved_by_email = conversa["resolved_by_email"] or ""
    automacao_ativa = int(conversa["automacao_ativa"] or 0)
    atendimento_assumido_por = conversa["atendimento_assumido_por"] or ""
    admin_responsavel = conversa["admin_responsavel"] or ""

    if sender_type == "client":
        unread_admin += 1
        unread_client = 0
        status = "aberto"
        resolved_at = None
        resolved_ts = None
        resolved_by_name = ""
        resolved_by_email = ""
    elif sender_type == "admin":
        unread_admin = 0
        unread_client += 1
        if status != "resolvido":
            status = "aguardando_cliente"
        automacao_ativa = 0
        atendimento_assumido_por = atendimento_assumido_por or (sender_name or sender_email or "")
        admin_responsavel = admin_responsavel or (sender_email or "")
        if not first_response_ts:
            first_response_ts = agora_ts
    elif sender_type == "bot":
        if not first_response_ts:
            first_response_ts = agora_ts
    elif sender_type == "system":
        unread_admin = 0

    conn.execute("""
        INSERT INTO support_messages
        (
            conversation_id, empresa, user_id, sender_type, sender_name, sender_email,
            body, attachment_name, attachment_path, attachment_mime, attachment_size,
            is_automation, created_ts
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        conversation_id,
        empresa,
        int(user_id) if user_id else None,
        sender_type[:20],
        (sender_name or "")[:120],
        (sender_email or "")[:180],
        texto,
        attachment_name[:180],
        str(attachment.get("path") or "")[:255],
        str(attachment.get("mime") or "")[:120],
        int(attachment.get("size") or 0),
        1 if is_automation else 0,
        agora_ts,
    ))

    conn.execute("""
        UPDATE support_conversations
        SET last_message_preview = ?,
            last_message_at = datetime('now'),
            last_message_ts = ?,
            updated_at = datetime('now'),
            updated_ts = ?,
            status = ?,
            prioridade = ?,
            unread_admin_count = ?,
            unread_client_count = ?,
            first_response_ts = ?,
            resolved_at = ?,
            resolved_ts = ?,
            resolved_by_name = NULLIF(?, ''),
            resolved_by_email = NULLIF(?, ''),
            automacao_ativa = ?,
            atendimento_assumido_por = NULLIF(?, ''),
            admin_responsavel = NULLIF(?, ''),
            source_path = COALESCE(NULLIF(?, ''), source_path)
        WHERE id = ?
    """, (
        preview,
        agora_ts,
        agora_ts,
        status,
        prioridade,
        unread_admin,
        unread_client,
        first_response_ts,
        resolved_at,
        resolved_ts,
        resolved_by_name,
        resolved_by_email,
        automacao_ativa,
        atendimento_assumido_por,
        admin_responsavel,
        path,
        conversation_id,
    ))
    return int(conversation_id)


def _contar_tickets_atendidos_operador(conn, empresa, nome_bruto="", email_bruto=""):
    nome_norm = str(nome_bruto or "").strip().lower()
    email_norm = normalizar_email(email_bruto)

    if nome_norm in {"fila geral", "queue"}:
        return 0

    if nome_norm:
        row = conn.execute("""
            SELECT COUNT(*) AS total
            FROM support_conversations
            WHERE empresa = ?
              AND (
                    lower(COALESCE(atendimento_assumido_por, '')) = ?
                 OR lower(COALESCE(resolved_by_name, '')) = ?
              )
        """, (empresa, nome_norm, nome_norm)).fetchone()
        return int((row["total"] if row else 0) or 0)

    if email_norm:
        row = conn.execute("""
            SELECT COUNT(*) AS total
            FROM support_conversations
            WHERE empresa = ?
              AND (
                    lower(COALESCE(admin_responsavel, '')) = ?
                 OR lower(COALESCE(resolved_by_email, '')) = ?
              )
        """, (empresa, email_norm, email_norm)).fetchone()
        return int((row["total"] if row else 0) or 0)

    return 0


def _serializar_conversa_suporte(row, conn=None):
    prioridade = _prioridade_suporte_normalizada(row["prioridade"])
    status = _status_suporte_normalizado(row["status"])
    close_conn = False
    if conn is None:
        conn = conectar()
        close_conn = True
    try:
        owner = _resolver_operador_suporte(
            conn,
            row["empresa"],
            row["atendimento_assumido_por"],
            row["admin_responsavel"],
        )
        finalizer = _resolver_operador_suporte(
            conn,
            row["empresa"],
            row["resolved_by_name"] or row["atendimento_assumido_por"],
            row["resolved_by_email"] or row["admin_responsavel"],
        ) if (row["resolved_at"] or row["resolved_by_name"] or row["resolved_by_email"]) else _serializar_identidade_suporte(
            nome="",
            email="",
            empresa=row["empresa"],
            role_key="system",
            default_name="Não finalizado",
        )
        attended_count = _contar_tickets_atendidos_operador(
            conn,
            row["empresa"],
            owner["display_name"],
            owner["email"],
        )
    finally:
        if close_conn and conn is not None:
            conn.close()
    return {
        "id": int(row["id"]),
        "empresa": row["empresa"] or "",
        "user_id": row["user_id"],
        "cliente_nome": row["cliente_nome"] or (row["empresa"] or "Conta sem nome"),
        "cliente_email": row["cliente_email"] or "",
        "cliente_numero": row["cliente_numero"] or "",
        "assunto": row["assunto"] or "Atendimento de suporte",
        "source_path": row["source_path"] or "",
        "status": status,
        "status_label": _status_suporte_label(status),
        "prioridade": prioridade,
        "prioridade_label": _prioridade_suporte_label(prioridade),
        "origem": row["origem"] or "chat_widget",
        "automacao_ativa": bool(row["automacao_ativa"]),
        "iniciado_por_automacao": bool(row["iniciado_por_automacao"]),
        "atendimento_assumido_por": owner["display_name"],
        "admin_responsavel": owner["email"],
        "owner_name": owner["display_name"],
        "owner_email": owner["email"],
        "owner_role_key": owner["role_key"],
        "owner_role_label": owner["role_label"],
        "owner_is_owner": bool(owner["is_owner"]),
        "handler_name": owner["display_name"],
        "handler_email": owner["email"],
        "finalizer_name": finalizer["display_name"],
        "finalizer_email": finalizer["email"],
        "tickets_attended_count": int(attended_count or 0),
        "unread_admin_count": int(row["unread_admin_count"] or 0),
        "unread_client_count": int(row["unread_client_count"] or 0),
        "last_message_preview": row["last_message_preview"] or "",
        "last_message_at": row["last_message_at"] or "",
        "last_message_ts": int(row["last_message_ts"] or 0),
        "created_at": row["created_at"] or "",
        "created_ts": int(row["created_ts"] or 0),
        "resolved_at": row["resolved_at"] or "",
        "resolved_ts": int(row["resolved_ts"] or 0),
        "resolved_by_name": row["resolved_by_name"] or "",
        "resolved_by_email": row["resolved_by_email"] or "",
    }


def _serializar_mensagem_suporte(row, conn=None):
    sender_type = (row["sender_type"] or "system").strip().lower()
    arquivo = row["attachment_path"] or ""
    attachment_url = ""
    if arquivo:
        attachment_url = url_for("static", filename=f"uploads/support/{arquivo}")
    close_conn = False
    if conn is None:
        conn = conectar()
        close_conn = True
    try:
        if sender_type == "admin":
            sender = _resolver_operador_suporte(
                conn,
                row["empresa"],
                row["sender_name"],
                row["sender_email"],
            )
        elif sender_type == "client":
            sender = _resolver_cliente_suporte(
                conn,
                row["empresa"],
                user_id=row["user_id"],
                nome_bruto=row["sender_name"],
                email_bruto=row["sender_email"],
            )
        elif sender_type == "bot":
            sender = _serializar_identidade_suporte(
                nome=row["sender_name"] or "Goagendy AI",
                email="",
                empresa=row["empresa"],
                role_key="bot",
                default_name="Goagendy AI",
            )
        else:
            sender = _serializar_identidade_suporte(
                nome=row["sender_name"] or "Sistema",
                email=row["sender_email"] or "",
                empresa=row["empresa"],
                role_key="system",
                default_name="Sistema",
            )
    finally:
        if close_conn and conn is not None:
            conn.close()
    return {
        "id": int(row["id"]),
        "conversation_id": int(row["conversation_id"]),
        "sender_type": sender_type,
        "sender_name": sender["display_name"],
        "sender_display_name": sender["display_name"],
        "sender_email": sender["email"],
        "sender_role_key": sender["role_key"],
        "sender_role_label": sender["role_label"],
        "sender_is_owner": bool(sender["is_owner"]),
        "body": row["body"] or "",
        "attachment_name": row["attachment_name"] or "",
        "attachment_url": attachment_url,
        "attachment_mime": row["attachment_mime"] or "",
        "attachment_size": int(row["attachment_size"] or 0),
        "is_automation": bool(row["is_automation"]),
        "created_at": row["created_at"] or "",
        "created_ts": int(row["created_ts"] or 0),
    }


def _detalhes_cliente_suporte(conn, conversa):
    empresa = conversa["empresa"]
    conta = None
    try:
        contas = listar_contas_suporte_admin(empresa_exata=empresa, limit=1)
        conta = contas[0] if contas else None
    except Exception:
        conta = None

    snapshot = _snapshot_cliente_suporte(conn, empresa, conversa["user_id"])
    ultimo_login = conn.execute("""
        SELECT MAX(created_at) AS ultimo_login
        FROM login_events
        WHERE empresa = ?
    """, (empresa,)).fetchone()["ultimo_login"]
    historico = conn.execute("""
        SELECT
            COUNT(*) AS total_tickets,
            SUM(CASE WHEN status = 'resolvido' THEN 1 ELSE 0 END) AS resolvidos,
            SUM(CASE WHEN status IN ('aberto', 'pendente', 'aguardando_cliente') THEN 1 ELSE 0 END) AS ativos
        FROM support_conversations
        WHERE empresa = ?
    """, (empresa,)).fetchone()
    erros_7d = conn.execute("""
        SELECT COUNT(*) AS total
        FROM error_events
        WHERE empresa = ?
          AND created_ts >= ?
    """, (empresa, int(time.time()) - (7 * 24 * 3600))).fetchone()["total"]

    plano = normalizar_plano_assinatura((snapshot["plan_type"] if snapshot else "") or (snapshot["plano"] if snapshot else ""))
    status_assinatura = normalizar_status_assinatura((snapshot["subscription_status"] if snapshot else "") or (snapshot["status_assinatura"] if snapshot else ""))

    return {
        "empresa": empresa,
        "usuario_id": (snapshot["id"] if snapshot else conversa["user_id"]) or None,
        "nome": (snapshot["nome"] if snapshot else conversa["cliente_nome"]) or empresa,
        "email": (snapshot["email"] if snapshot else conversa["cliente_email"]) or "",
        "numero": (snapshot["numero"] if snapshot else conversa["cliente_numero"]) or "",
        "plano": conta["plano"] if conta else plano,
        "plano_label": _plano_suporte_label(conta["plano"] if conta else plano),
        "status_assinatura": conta["status_assinatura"] if conta else status_assinatura,
        "status_assinatura_label": conta["status_assinatura_label"] if conta else (
            status_assinatura.title() if status_assinatura else "Pendente"
        ),
        "ultimo_login": ultimo_login or "",
        "historico_total": int(historico["total_tickets"] or 0),
        "historico_resolvidos": int(historico["resolvidos"] or 0),
        "historico_ativos": int(historico["ativos"] or 0),
        "problemas_7d": int(erros_7d or 0),
        "total_usuarios": int((conta or {}).get("total_usuarios") or 0),
        "bloqueios_auth": int((conta or {}).get("bloqueios_auth") or 0),
        "pago_em": (conta or {}).get("pago_em") or ((snapshot["pago_em"] if snapshot else "") or ""),
        "bloqueado": bool((conta or {}).get("bloqueado") or ((snapshot["is_blocked"] if snapshot else 0) == 1)),
        "senha_temporaria_ativa": bool((snapshot["senha_temporaria_ativa"] if snapshot else 0) == 1),
        "senha_temporaria_gerada_em": (snapshot["senha_temporaria_gerada_em"] if snapshot else "") or "",
    }


def listar_conversas_suporte_admin(busca="", status="todos", prioridade="todas", limit=80):
    garantir_tabelas_support_center()
    busca = (busca or "").strip().lower()
    status = (status or "todos").strip().lower()
    prioridade = (prioridade or "todas").strip().lower()
    limit = max(1, min(int(limit or 80), 200))

    filtros = []
    params = []
    if busca:
        termo = f"%{busca}%"
        filtros.append("""
            (
                lower(COALESCE(empresa, '')) LIKE ?
                OR lower(COALESCE(cliente_nome, '')) LIKE ?
                OR lower(COALESCE(cliente_email, '')) LIKE ?
                OR lower(COALESCE(assunto, '')) LIKE ?
                OR lower(COALESCE(last_message_preview, '')) LIKE ?
            )
        """)
        params.extend([termo, termo, termo, termo, termo])
    if status in SUPORTE_STATUS_VALIDOS:
        filtros.append("status = ?")
        params.append(status)
    if prioridade in SUPORTE_PRIORIDADES_VALIDAS:
        filtros.append("prioridade = ?")
        params.append(prioridade)

    where_sql = ""
    if filtros:
        where_sql = "WHERE " + " AND ".join(filtros)

    with conectar() as conn:
        rows = conn.execute(f"""
            SELECT *
            FROM support_conversations
            {where_sql}
            ORDER BY
                CASE prioridade
                    WHEN 'critica' THEN 0
                    WHEN 'alta' THEN 1
                    WHEN 'normal' THEN 2
                    ELSE 3
                END,
                CASE
                    WHEN COALESCE(unread_admin_count, 0) > 0 THEN 0
                    ELSE 1
                END,
                last_message_ts DESC,
                id DESC
            LIMIT ?
        """, (*params, limit)).fetchall()

        agora_ts = int(time.time())
        inicio_dia = int(datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        responded = conn.execute("""
            SELECT AVG(first_response_ts - created_ts) AS media,
                   SUM(CASE WHEN first_response_ts IS NOT NULL AND (first_response_ts - created_ts) <= 900 THEN 1 ELSE 0 END) AS dentro_sla,
                   COUNT(CASE WHEN first_response_ts IS NOT NULL THEN 1 END) AS total_respondidas
            FROM support_conversations
            WHERE created_ts >= ?
        """, (agora_ts - (30 * 24 * 3600),)).fetchone()
        kpis = conn.execute("""
            SELECT
                SUM(CASE WHEN status = 'aberto' THEN 1 ELSE 0 END) AS abertas,
                SUM(CASE WHEN status = 'pendente' THEN 1 ELSE 0 END) AS pendentes,
                SUM(CASE WHEN status = 'aguardando_cliente' THEN 1 ELSE 0 END) AS aguardando_cliente,
                SUM(CASE WHEN status = 'resolvido' AND COALESCE(resolved_ts, updated_ts, 0) >= ? THEN 1 ELSE 0 END) AS resolvidas_hoje
            FROM support_conversations
        """, (inicio_dia,)).fetchone()

    total_respondidas = int((responded["total_respondidas"] or 0) if responded else 0)
    dentro_sla = int((responded["dentro_sla"] or 0) if responded else 0)
    sla = round((dentro_sla / total_respondidas) * 100, 1) if total_respondidas else 0.0

    return {
        "kpis": {
            "abertas": int(kpis["abertas"] or 0) if kpis else 0,
            "pendentes": int(kpis["pendentes"] or 0) if kpis else 0,
            "aguardando_cliente": int(kpis["aguardando_cliente"] or 0) if kpis else 0,
            "resolvidas_hoje": int(kpis["resolvidas_hoje"] or 0) if kpis else 0,
            "tempo_medio_resposta_seg": int(float(responded["media"] or 0)) if responded and responded["media"] else 0,
            "sla_percentual": sla,
        },
        "conversations": [_serializar_conversa_suporte(r, conn=conn) for r in rows],
        "current_operator": _obter_operador_suporte_atual(conn=conn),
    }


def obter_conversa_suporte_admin(conversation_id, marcar_lido=True):
    garantir_tabelas_support_center()
    with conectar() as conn:
        conversa = conn.execute("""
            SELECT *
            FROM support_conversations
            WHERE id = ?
            LIMIT 1
        """, (conversation_id,)).fetchone()
        if not conversa:
            return None

        if marcar_lido and int(conversa["unread_admin_count"] or 0) > 0:
            conn.execute("""
                UPDATE support_conversations
                SET unread_admin_count = 0,
                    updated_at = datetime('now')
                WHERE id = ?
            """, (conversation_id,))
            conn.commit()
            conversa = conn.execute("""
                SELECT *
                FROM support_conversations
                WHERE id = ?
                LIMIT 1
            """, (conversation_id,)).fetchone()

        mensagens = conn.execute("""
            SELECT *
            FROM support_messages
            WHERE conversation_id = ?
            ORDER BY created_ts ASC, id ASC
        """, (conversation_id,)).fetchall()

        cliente = _detalhes_cliente_suporte(conn, conversa)

    return {
        "conversation": _serializar_conversa_suporte(conversa, conn=conn),
        "messages": [_serializar_mensagem_suporte(r, conn=conn) for r in mensagens],
        "client": cliente,
        "plans": list(SUPORTE_PLANOS_MANUAIS),
        "current_operator": _obter_operador_suporte_atual(conn=conn),
    }


def atualizar_meta_conversa_suporte(
    conversation_id,
    status=None,
    prioridade=None,
    automacao_ativa=None,
    assumir=False,
    admin_email="",
    admin_name="",
    operator_alias="",
):
    garantir_tabelas_support_center()
    with conectar() as conn:
        conversa = conn.execute("""
            SELECT *
            FROM support_conversations
            WHERE id = ?
            LIMIT 1
        """, (conversation_id,)).fetchone()
        if not conversa:
            return None

        novo_status = _status_suporte_normalizado(status or conversa["status"])
        nova_prioridade = _prioridade_suporte_normalizada(prioridade or conversa["prioridade"])
        nova_automacao = int(conversa["automacao_ativa"] or 0) if automacao_ativa is None else (1 if automacao_ativa else 0)
        atendimento_assumido_por = conversa["atendimento_assumido_por"] or ""
        admin_responsavel = conversa["admin_responsavel"] or ""
        nome_operador = str(operator_alias or admin_name or admin_email or "").strip()
        if assumir:
            nova_automacao = 0
            atendimento_assumido_por = nome_operador or atendimento_assumido_por
            admin_responsavel = admin_email or admin_responsavel

        agora_ts = int(time.time())
        resolved_at = conversa["resolved_at"]
        resolved_ts = conversa["resolved_ts"]
        resolved_by_name = conversa["resolved_by_name"] or ""
        resolved_by_email = conversa["resolved_by_email"] or ""
        if novo_status == "resolvido":
            resolved_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            resolved_ts = agora_ts
            atendimento_assumido_por = atendimento_assumido_por or nome_operador
            admin_responsavel = admin_responsavel or admin_email
            resolved_by_name = nome_operador or atendimento_assumido_por or resolved_by_name
            resolved_by_email = admin_email or resolved_by_email
        else:
            resolved_at = None
            resolved_ts = None
            resolved_by_name = ""
            resolved_by_email = ""

        conn.execute("""
            UPDATE support_conversations
            SET status = ?,
                prioridade = ?,
                automacao_ativa = ?,
                atendimento_assumido_por = NULLIF(?, ''),
                admin_responsavel = NULLIF(?, ''),
                resolved_at = ?,
                resolved_ts = ?,
                resolved_by_name = NULLIF(?, ''),
                resolved_by_email = NULLIF(?, ''),
                updated_at = datetime('now'),
                updated_ts = ?
            WHERE id = ?
        """, (
            novo_status,
            nova_prioridade,
            nova_automacao,
            atendimento_assumido_por,
            admin_responsavel,
            resolved_at,
            resolved_ts,
            resolved_by_name,
            resolved_by_email,
            agora_ts,
            conversation_id,
        ))
        conn.commit()

    return obter_conversa_suporte_admin(conversation_id, marcar_lido=False)


def _salvar_anexo_suporte(arquivo, empresa):
    if not arquivo or not arquivo.filename:
        return {}
    if not arquivo_suporte_valido(arquivo):
        raise ValueError(
            f"Arquivo invalido. Envie ate {SUPORTE_ANEXO_MAX_MB} MB em PNG, JPG, PDF, TXT, CSV, DOC, DOCX, XLS ou XLSX."
        )
    ext = os.path.splitext(secure_filename(arquivo.filename))[1].lower()
    nome_base = secure_filename(os.path.splitext(arquivo.filename)[0])[:60] or "anexo"
    nome_salvo = f"{secure_filename(empresa)}_{nome_base}_{int(time.time())}_{uuid.uuid4().hex[:8]}{ext}"
    caminho = os.path.join(SUPORTE_UPLOAD_FOLDER, nome_salvo)
    arquivo.save(caminho)
    return {
        "name": secure_filename(arquivo.filename)[:180],
        "path": nome_salvo,
        "mime": (arquivo.mimetype or "")[:120],
        "size": os.path.getsize(caminho) if os.path.exists(caminho) else 0,
    }


def obter_conversa_suporte_cliente(empresa, user_id):
    garantir_tabelas_support_center()
    with conectar() as conn:
        conversa = conn.execute("""
            SELECT *
            FROM support_conversations
            WHERE empresa = ?
              AND COALESCE(user_id, 0) = ?
            ORDER BY
                CASE WHEN status = 'resolvido' THEN 1 ELSE 0 END,
                last_message_ts DESC,
                id DESC
            LIMIT 1
        """, (empresa, int(user_id or 0))).fetchone()
        if not conversa:
            return {"conversation": None, "messages": []}

        if int(conversa["unread_client_count"] or 0) > 0:
            conn.execute("""
                UPDATE support_conversations
                SET unread_client_count = 0,
                    updated_at = datetime('now')
                WHERE id = ?
            """, (conversa["id"],))
            conn.commit()
            conversa = conn.execute("""
                SELECT *
                FROM support_conversations
                WHERE id = ?
                LIMIT 1
            """, (conversa["id"],)).fetchone()

        mensagens = conn.execute("""
            SELECT *
            FROM support_messages
            WHERE conversation_id = ?
            ORDER BY created_ts ASC, id ASC
        """, (conversa["id"],)).fetchall()
        return {
            "conversation": _serializar_conversa_suporte(conversa, conn=conn),
            "messages": [_serializar_mensagem_suporte(r, conn=conn) for r in mensagens],
        }


def _emails_suporte_empresa(conn, empresa):
    emails = {
        normalizar_email(r["email"])
        for r in conn.execute("""
            SELECT email
            FROM usuarios
            WHERE empresa = ?
        """, (empresa,)).fetchall()
        if normalizar_email(r["email"])
    }
    emails.update({
        normalizar_email(r["email"])
        for r in conn.execute("""
            SELECT email
            FROM admins
            WHERE empresa = ?
        """, (empresa,)).fetchall()
        if normalizar_email(r["email"])
    })
    return {email for email in emails if email}


def _contar_bloqueios_auth_empresas(conn, empresas):
    empresas = [empresa for empresa in empresas if empresa]
    if not empresas:
        return {}

    bloqueios = {empresa: 0 for empresa in empresas}
    tentativas_bloqueadas = conn.execute("""
        SELECT chave
        FROM auth_attempts
        WHERE bloqueado_ate IS NOT NULL
          AND bloqueado_ate > ?
    """, (int(time.time()),)).fetchall()

    emails_por_empresa = {
        empresa: _emails_suporte_empresa(conn, empresa)
        for empresa in empresas
    }

    for tentativa in tentativas_bloqueadas:
        chave = (tentativa["chave"] or "").strip().lower()
        for empresa, emails in emails_por_empresa.items():
            if emails and any(chave.endswith(f":{email}") for email in emails):
                bloqueios[empresa] += 1
                break

    return bloqueios


def _serializar_conta_suporte(row, bloqueios_auth=0):
    plano = normalizar_plano_assinatura(row["plan_type"] or row["plano"])
    status_assinatura = normalizar_status_assinatura(row["subscription_status"] or row["status_assinatura"])
    return {
        "empresa": row["empresa"] or "",
        "usuario_id": row["id"],
        "nome": row["nome"] or "",
        "email": row["email"] or "",
        "numero": row["numero"] or "",
        "plano": plano,
        "status_assinatura": status_assinatura,
        "status_assinatura_label": {
            "active": "Ativo",
            "trial": "Trial",
            "pending": "Pendente",
            "overdue": "Inadimplente",
            "canceled": "Cancelado",
            "expired": "Expirado",
        }.get(status_assinatura, status_assinatura.title() if status_assinatura else "Pendente"),
        "bloqueado": bool(row["is_blocked"]),
        "trial_end_date": row["trial_end_date"] or "",
        "pago_em": row["pago_em"] or "",
        "total_usuarios": int(row["total_usuarios"] or 0),
        "bloqueios_auth": int(bloqueios_auth or 0),
    }


def listar_contas_suporte_admin(busca="", filtro_status="todos", limit=30, empresa_exata=""):
    termo = f"%{(busca or '').strip().lower()}%"
    empresa_exata = (empresa_exata or "").strip()
    limit = max(1, min(int(limit or 30), 100))

    filtros = []
    params = []

    if empresa_exata:
        filtros.append("u.empresa = ?")
        params.append(empresa_exata)
    elif (busca or "").strip():
        filtros.append("""
            (
                lower(u.nome) LIKE ?
                OR lower(u.email) LIKE ?
                OR lower(u.empresa) LIKE ?
                OR EXISTS (
                    SELECT 1
                    FROM usuarios us
                    WHERE us.empresa = u.empresa
                      AND (
                          lower(us.nome) LIKE ?
                          OR lower(us.email) LIKE ?
                          OR lower(COALESCE(us.numero, '')) LIKE ?
                      )
                )
            )
        """)
        params.extend([termo, termo, termo, termo, termo, termo])

    filtro_status = (filtro_status or "todos").strip().lower()
    if filtro_status == "ativos":
        filtros.append("lower(COALESCE(u.subscription_status, u.status_assinatura, 'pending')) IN ('active', 'trial')")
        filtros.append("COALESCE(u.is_blocked, 0) = 0")
    elif filtro_status == "bloqueados":
        filtros.append("(COALESCE(u.is_blocked, 0) = 1)")
    elif filtro_status == "pendentes":
        filtros.append("(lower(COALESCE(u.subscription_status, u.status_assinatura, 'pending')) NOT IN ('active', 'trial') OR COALESCE(u.is_blocked, 0) = 1)")

    where_sql = ""
    if filtros:
        where_sql = " AND " + " AND ".join(filtros)

    with conectar() as conn:
        rows = conn.execute(f"""
            SELECT
                u.id,
                u.nome,
                u.email,
                u.numero,
                u.empresa,
                u.plano,
                u.plan_type,
                u.status_assinatura,
                u.subscription_status,
                u.is_blocked,
                u.trial_end_date,
                u.pago_em,
                (
                    SELECT COUNT(*)
                    FROM usuarios ux
                    WHERE ux.empresa = u.empresa
                ) AS total_usuarios
            FROM usuarios u
            WHERE u.id = (
                SELECT MIN(u2.id)
                FROM usuarios u2
                WHERE u2.empresa = u.empresa
            )
            {where_sql}
            ORDER BY u.id DESC
            LIMIT ?
        """, (*params, limit)).fetchall()

        bloqueios_auth = _contar_bloqueios_auth_empresas(conn, [row["empresa"] for row in rows])

    return [
        _serializar_conta_suporte(row, bloqueios_auth.get(row["empresa"], 0))
        for row in rows
    ]


@app.route("/api/admin/support/accounts")
@login_required
@qualquer_permissao_required("modulo_suporte", "modulo_dashboard_executivo")
def api_admin_support_accounts():
    busca = (request.args.get("q") or "").strip()
    filtro_status = (request.args.get("status") or "todos").strip().lower()
    contas = listar_contas_suporte_admin(busca=busca, filtro_status=filtro_status, limit=request.args.get("limit") or 30)
    return {
        "accounts": contas,
        "plans": list(SUPORTE_PLANOS_MANUAIS),
    }


@app.route("/api/admin/support/actions", methods=["POST"])
@login_required
@qualquer_permissao_required("modulo_suporte", "modulo_dashboard_executivo")
def api_admin_support_actions():
    data = request.get_json(silent=True) or {}
    empresa = (data.get("empresa") or "").strip()
    acao = (data.get("action") or "").strip().lower()
    operator_alias = (data.get("operator_alias") or "").strip()
    conversation_id = 0
    try:
        conversation_id = int(data.get("conversation_id") or 0)
    except Exception:
        conversation_id = 0

    send_in_chat_bruto = data.get("send_in_chat")
    if isinstance(send_in_chat_bruto, str):
        send_in_chat = send_in_chat_bruto.strip().lower() in {"1", "true", "t", "yes", "y", "on"}
    else:
        send_in_chat = bool(send_in_chat_bruto)

    if not empresa:
        return {"erro": "Informe a empresa da conta para prosseguir."}, 400
    if acao not in {"unlock_login", "activate_plan", "reset_password"}:
        return {"erro": "Acao de suporte invalida."}, 400

    mensagem_chat = ""
    senha_temporaria = ""
    sent_to_chat = False
    alvo_tipo = "empresa"
    bloqueios_limpos = 0
    alvo_id = None
    operador_reset = None
    usuario_alvo = None

    with conectar() as conn:
        conta = conn.execute("""
            SELECT id, nome, email, empresa
            FROM usuarios
            WHERE empresa = ?
            ORDER BY id ASC
            LIMIT 1
        """, (empresa,)).fetchone()
        if not conta:
            return {"erro": "Conta nao encontrada."}, 404
        emails_conta = _emails_suporte_empresa(conn, empresa)

        if acao == "activate_plan":
            plano = normalizar_plano_assinatura(data.get("plano"))
            if plano not in SUPORTE_PLANOS_MANUAIS:
                return {"erro": "Plano invalido para ativacao manual."}, 400
            plano_cfg = obter_config_plano(plano)
            if not plano_cfg:
                return {"erro": "Configuracao do plano nao encontrada."}, 404
            _perms_normalizadas, valores_permissoes = preparar_valores_permissoes_usuario(plano_cfg.get("permissoes") or {})
            conn.execute("""
                UPDATE usuarios
                SET plano = ?,
                    plan_type = ?,
                    pode_servicos = ?,
                    pode_profissionais = ?,
                    pode_comissoes = ?,
                    pode_faturamento = ?,
                    pode_configuracoes = ?,
                    {sets_paginas},
                    status_assinatura = 'active',
                    subscription_status = 'active',
                    is_blocked = 0,
                    trial_start_date = NULL,
                    trial_end_date = NULL,
                    pago_em = datetime('now')
                WHERE empresa = ?
            """.format(
                sets_paginas=", ".join(f"{coluna} = ?" for coluna in PERMISSOES_PAGINA_COLUNAS)
            ), (
                plano,
                plano,
                valores_permissoes["pode_servicos"],
                valores_permissoes["pode_profissionais"],
                valores_permissoes["pode_comissoes"],
                valores_permissoes["pode_faturamento"],
                valores_permissoes["pode_configuracoes"],
                *[valores_permissoes[coluna] for coluna in PERMISSOES_PAGINA_COLUNAS],
                empresa,
            ))
            acao_auditoria = f"SUPORTE_ATIVAR_{plano.upper()}"
            detalhes = f"empresa={empresa}; plano={plano}; email={conta['email']}"
            mensagem = f"Plano {_plano_suporte_label(plano)} ativado manualmente para {empresa}."
            alvo_id = conta["id"]
        elif acao == "unlock_login":
            conn.execute("""
                UPDATE usuarios
                SET is_blocked = 0
                WHERE empresa = ?
            """, (empresa,))
            acao_auditoria = "SUPORTE_DESBLOQUEAR_LOGIN"
            detalhes = f"empresa={empresa}; email={conta['email']}"
            mensagem = f"Bloqueios de login liberados para {empresa}."
            alvo_id = conta["id"]
        else:
            conversa = None
            if conversation_id:
                conversa = conn.execute("""
                    SELECT id, empresa, user_id, cliente_email, source_path
                    FROM support_conversations
                    WHERE id = ? AND empresa = ?
                    LIMIT 1
                """, (conversation_id, empresa)).fetchone()
                if not conversa:
                    return {"erro": "Ticket nao encontrado para esta conta."}, 404

            usuario_alvo = None
            if conversa and conversa["user_id"]:
                usuario_alvo = conn.execute("""
                    SELECT id, nome, email, empresa
                    FROM usuarios
                    WHERE id = ? AND empresa = ?
                    LIMIT 1
                """, (conversa["user_id"], empresa)).fetchone()
            if not usuario_alvo and conversa and normalizar_email(conversa["cliente_email"]):
                usuario_alvo = conn.execute("""
                    SELECT id, nome, email, empresa
                    FROM usuarios
                    WHERE empresa = ?
                      AND lower(email) = ?
                    LIMIT 1
                """, (empresa, normalizar_email(conversa["cliente_email"]))).fetchone()
            if not usuario_alvo:
                usuario_alvo = conn.execute("""
                    SELECT id, nome, email, empresa
                    FROM usuarios
                    WHERE empresa = ?
                    ORDER BY id ASC
                    LIMIT 1
                """, (empresa,)).fetchone()
            if not usuario_alvo:
                return {"erro": "Usuario da conta nao encontrado para redefinir a senha."}, 404
            if send_in_chat and not conversa:
                return {"erro": "Selecione um ticket ativo para enviar a senha automaticamente no chat."}, 400

            senha_temporaria = gerar_senha_temporaria_suporte()
            definir_senha_usuario(conn, usuario_alvo["id"], gerar_hash_senha(senha_temporaria), temporaria=True)
            conn.execute("""
                UPDATE password_reset_tokens
                SET usado_em = datetime('now')
                WHERE usuario_id = ? AND usado_em IS NULL
            """, (usuario_alvo["id"],))

            mensagem_chat = montar_mensagem_reset_senha_suporte(senha_temporaria)
            if send_in_chat and conversa:
                operador_reset = _obter_operador_suporte_atual(conn=conn)
                _registrar_mensagem_suporte(
                    conn,
                    empresa=empresa,
                    user_id=conversa["user_id"],
                    conversation_id=conversa["id"],
                    sender_type="admin",
                    sender_name=operator_alias or operador_reset["display_name"] or operador_reset["email"] or "Suporte Goagendy",
                    sender_email=operador_reset["email"] or "",
                    body=mensagem_chat,
                    path=conversa["source_path"] or "",
                    is_automation=False,
                )
                sent_to_chat = True

            acao_auditoria = "SUPORTE_REDEFINIR_SENHA"
            alvo_tipo = "usuario"
            alvo_id = usuario_alvo["id"]
            detalhes = (
                f"empresa={empresa}; usuario_id={usuario_alvo['id']}; email={usuario_alvo['email']}; "
                f"conversation_id={conversation_id or 0}; auto_chat={'sim' if sent_to_chat else 'nao'}"
            )
            mensagem = f"Senha temporaria gerada para {usuario_alvo['email']}."

        conn.execute("""
            INSERT INTO admin_auditoria
            (admin_id, empresa, acao, alvo_tipo, alvo_id, detalhes)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            obter_admin_actor_id(),
            empresa,
            acao_auditoria,
            alvo_tipo,
            alvo_id,
            detalhes,
        ))
        conn.commit()

    if acao == "reset_password":
        bloqueios_limpos = limpar_falhas_auth_emails([usuario_alvo["email"]] if usuario_alvo else [])
        if sent_to_chat and conversation_id and operador_reset:
            atualizar_meta_conversa_suporte(
                conversation_id,
                status="aguardando_cliente",
                assumir=True,
                admin_email=operador_reset["email"] or "",
                admin_name=operador_reset["display_name"] or "",
                operator_alias=operator_alias or operador_reset["display_name"] or "",
            )
    else:
        bloqueios_limpos = limpar_falhas_auth_emails(emails_conta)
    conta_atualizada = listar_contas_suporte_admin(empresa_exata=empresa, limit=1)

    resposta = {
        "ok": True,
        "message": mensagem,
        "cleared_auth_blocks": bloqueios_limpos,
        "account": conta_atualizada[0] if conta_atualizada else None,
    }
    if acao == "reset_password":
        resposta.update({
            "temporary_password": senha_temporaria,
            "chat_message": mensagem_chat,
            "sent_to_chat": sent_to_chat,
            "target_email": (usuario_alvo["email"] if usuario_alvo else "") or "",
            "target_name": (usuario_alvo["nome"] if usuario_alvo else "") or ((usuario_alvo["email"] if usuario_alvo else "") or empresa),
        })
    return resposta


@app.route("/api/admin/support/conversations")
@login_required
@permissao_pagina_required("modulo_suporte")
def api_admin_support_conversations():
    q = (request.args.get("q") or "").strip()
    status = (request.args.get("status") or "todos").strip().lower()
    prioridade = (request.args.get("priority") or "todas").strip().lower()
    payload = listar_conversas_suporte_admin(
        busca=q,
        status=status,
        prioridade=prioridade,
        limit=request.args.get("limit") or 80,
    )
    return payload


@app.route("/api/admin/support/conversations/<int:conversation_id>")
@login_required
@permissao_pagina_required("modulo_suporte")
def api_admin_support_conversation_detail(conversation_id):
    detalhe = obter_conversa_suporte_admin(conversation_id, marcar_lido=True)
    if not detalhe:
        return {"erro": "Conversa nao encontrada."}, 404
    return detalhe


@app.route("/api/admin/support/conversations/<int:conversation_id>/meta", methods=["POST"])
@login_required
@permissao_pagina_required("modulo_suporte")
def api_admin_support_conversation_meta(conversation_id):
    data = request.get_json(silent=True) or {}
    status = data.get("status")
    prioridade = data.get("priority")
    automacao_ativa = data.get("automation_active")
    if automacao_ativa in {"0", "1"}:
        automacao_ativa = automacao_ativa == "1"
    elif isinstance(automacao_ativa, (int, bool)):
        automacao_ativa = bool(automacao_ativa)
    else:
        automacao_ativa = None

    operador = _obter_operador_suporte_atual()

    detalhe = atualizar_meta_conversa_suporte(
        conversation_id,
        status=status,
        prioridade=prioridade,
        automacao_ativa=automacao_ativa,
        assumir=bool(data.get("take_over")),
        admin_email=operador["email"] or "",
        admin_name=operador["display_name"] or "",
        operator_alias=(data.get("operator_alias") or "").strip(),
    )
    if not detalhe:
        return {"erro": "Conversa nao encontrada."}, 404
    return detalhe


@app.route("/api/admin/support/conversations/<int:conversation_id>/reply", methods=["POST"])
@login_required
@permissao_pagina_required("modulo_suporte")
def api_admin_support_conversation_reply(conversation_id):
    mensagem = (request.form.get("message") or "").strip()
    prioridade = (request.form.get("priority") or "").strip().lower()
    status = (request.form.get("status") or "").strip().lower()
    take_over = (request.form.get("take_over") or "0") == "1"
    operator_alias = (request.form.get("operator_alias") or "").strip()
    automation_active = (request.form.get("automation_active") or "").strip()
    automation_value = None
    if automation_active in {"0", "1"}:
        automation_value = automation_active == "1"

    with conectar() as conn:
        conversa = conn.execute("""
            SELECT *
            FROM support_conversations
            WHERE id = ?
            LIMIT 1
        """, (conversation_id,)).fetchone()
        if not conversa:
            return {"erro": "Conversa nao encontrada."}, 404

        attachment_meta = {}
        arquivo = request.files.get("attachment")
        if arquivo and arquivo.filename:
            try:
                attachment_meta = _salvar_anexo_suporte(arquivo, conversa["empresa"])
            except ValueError as exc:
                return {"erro": str(exc)}, 400

        if not mensagem and not attachment_meta:
            return {"erro": "Digite uma resposta ou envie um arquivo."}, 400

        operador = _obter_operador_suporte_atual(conn=conn)
        admin_email = operador["email"] or ""
        _registrar_mensagem_suporte(
            conn,
            empresa=conversa["empresa"],
            user_id=conversa["user_id"],
            conversation_id=conversation_id,
            sender_type="admin",
            sender_name=operator_alias or operador["display_name"] or admin_email or "Suporte Goagendy",
            sender_email=admin_email,
            body=mensagem,
            path=conversa["source_path"] or "",
            attachment=attachment_meta,
            is_automation=False,
        )
        conn.commit()

    detalhe = atualizar_meta_conversa_suporte(
        conversation_id,
        status=status or "aguardando_cliente",
        prioridade=prioridade or None,
        automacao_ativa=automation_value,
        assumir=take_over,
        admin_email=operador["email"] or "",
        admin_name=operador["display_name"] or "",
        operator_alias=operator_alias,
    )
    if not detalhe:
        return {"erro": "Conversa nao encontrada."}, 404
    return detalhe


@app.route("/configuracao/comissoes")
@login_required
@permissao_pagina_required("config_comissoes")
@permissao_required("pode_comissoes")
def config_comissoes():
    permitido_ate = float(session.get("comissoes_auth_until") or 0)
    if time.time() > permitido_ate:
        flash("Confirme seu login e senha para acessar Comissoes.", "erro")
        return redirect(url_for("configuracao", modal="comissoes"))
    return render_template("config_comissoes.html")


@app.route("/configuracao/comissoes/acesso", methods=["GET", "POST"])
@login_required
@permissao_pagina_required("config_comissoes")
@permissao_required("pode_comissoes")
def config_comissoes_acesso():
    if request.method == "GET":
        return redirect(url_for("configuracao", modal="comissoes"))

    login = normalizar_email(request.form.get("login"))
    senha = normalizar_senha(request.form.get("senha"))
    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")

    if not login or not senha:
        flash("Informe login e senha.", "erro")
        return redirect(url_for("configuracao", modal="comissoes"))

    with conectar() as conn:
        row = conn.execute("""
            SELECT email, senha
            FROM usuarios
            WHERE id = ? AND empresa = ?
            LIMIT 1
        """, (usuario_id, empresa)).fetchone()

    if not row:
        flash("Usuario nao encontrado.", "erro")
        return redirect(url_for("logout"))

    email_usuario = normalizar_email(row["email"])
    if login != email_usuario or not check_password_hash(row["senha"], senha):
        flash("Login ou senha invalidos para este usuario.", "erro")
        return redirect(url_for("configuracao", modal="comissoes"))

    session["comissoes_auth_until"] = time.time() + (10 * 60)
    flash("Acesso liberado para Comissoes.", "sucesso")
    return redirect(url_for("config_comissoes"))




@app.route("/configuracao/profissionais", methods=["GET", "POST"])
@login_required
@permissao_pagina_required("config_profissionais")
@permissao_required("pode_profissionais")
def config_profissionais():
    empresa = session["empresa"]

    if request.method == "POST":
        nome = request.form["nome"]
        funcao = request.form["funcao"]
        foto = None

        arquivo = request.files.get("foto")
        if arquivo and arquivo.filename:
            if not arquivo_imagem_valido(arquivo):
                flash("Formato de foto invalido. Use PNG, JPG, JPEG, WEBP ou GIF.", "erro")
                return redirect(url_for("config_profissionais"))
            ext = os.path.splitext(secure_filename(arquivo.filename))[1].lower()
            nome_arquivo = f"{secure_filename(empresa)}_{secure_filename(nome)}_{int(time.time())}{ext}"
            caminho = os.path.join(PROFISSIONAIS_UPLOAD_FOLDER, nome_arquivo)
            arquivo.save(caminho)
            foto = nome_arquivo

        with conectar() as conn:
            conn.execute("""
                INSERT INTO profissionais (nome, funcao, foto, empresa)
                VALUES (?, ?, ?, ?)
            """, (nome, funcao, foto, empresa))
            conn.commit()

        flash("Profissional cadastrado com sucesso!", "sucesso")
        return redirect(url_for("config_profissionais"))

    with conectar() as conn:
        profissionais = conn.execute("""
            SELECT * FROM profissionais
            WHERE empresa = ?
        """, (empresa,)).fetchall()

    return render_template(
        "config_profissionais.html",
        profissionais=profissionais
    )


@app.route("/configuracao/profissionais/excluir/<int:id>", methods=["POST"])
@login_required
@permissao_pagina_required("config_profissionais")
@permissao_required("pode_profissionais")
def excluir_profissional(id):
    empresa = session["empresa"]

    with conectar() as conn:
        conn.execute("""
            DELETE FROM profissionais
            WHERE id = ? AND empresa = ?
        """, (id, empresa))
        conn.commit()

    flash("Profissional excluído com sucesso!", "sucesso")
    return redirect(url_for("config_profissionais"))
@app.route("/configuracao/profissionais/foto/<int:id>", methods=["POST"])
@login_required
@permissao_pagina_required("config_profissionais")
@permissao_required("pode_profissionais")
def atualizar_foto_profissional(id):
    empresa = session["empresa"]
    arquivo = request.files.get("foto")
    if not arquivo or not arquivo.filename:
        flash("Selecione uma foto válida", "erro")
        return redirect(url_for("config_profissionais"))
    if not arquivo_imagem_valido(arquivo):
        flash("Formato de foto invalido. Use PNG, JPG, JPEG, WEBP ou GIF.", "erro")
        return redirect(url_for("config_profissionais"))

    ext = os.path.splitext(secure_filename(arquivo.filename))[1].lower()
    nome_arquivo = f"{secure_filename(empresa)}_{id}_{int(time.time())}{ext}"
    caminho = os.path.join(PROFISSIONAIS_UPLOAD_FOLDER, nome_arquivo)
    arquivo.save(caminho)

    with conectar() as conn:
        conn.execute("""
            UPDATE profissionais
            SET foto = ?
            WHERE id = ? AND empresa = ?
        """, (nome_arquivo, id, empresa))
        conn.commit()

    flash("Foto atualizada com sucesso!", "sucesso")
    return redirect(url_for("config_profissionais"))






# =========================
# SERVIÇOS
# =========================
@app.route("/servicos")
@login_required
@permissao_required("pode_servicos")
def servicos():
    empresa = session["empresa"]
    garantir_tabela_servico_categorias()
    garantir_coluna_categoria_servico()

    with conectar() as conn:
        total_servicos = conn.execute("""
            SELECT COUNT(*)
            FROM servicos
            WHERE empresa = ?
        """, (empresa,)).fetchone()[0]

        total_categorias = conn.execute("""
            SELECT COUNT(*)
            FROM servico_categorias
            WHERE empresa = ?
        """, (empresa,)).fetchone()[0]

        ticket_medio = conn.execute("""
            SELECT AVG(valor)
            FROM servicos
            WHERE empresa = ?
        """, (empresa,)).fetchone()[0] or 0

        ultimo_servico = conn.execute("""
            SELECT nome
            FROM servicos
            WHERE empresa = ?
            ORDER BY id DESC
            LIMIT 1
        """, (empresa,)).fetchone()

        categoria_top = conn.execute("""
            SELECT c.nome, COUNT(s.id) AS total
            FROM servico_categorias c
            LEFT JOIN servicos s
              ON s.categoria_id = c.id AND s.empresa = c.empresa
            WHERE c.empresa = ?
            GROUP BY c.id
            ORDER BY total DESC, c.nome ASC
            LIMIT 1
        """, (empresa,)).fetchone()

        sem_categoria = conn.execute("""
            SELECT COUNT(*)
            FROM servicos
            WHERE empresa = ? AND (categoria_id IS NULL OR categoria_id = 0)
        """, (empresa,)).fetchone()[0]

    total_servicos_ativos = total_servicos
    ticket_medio_fmt = f"R$ {formatar_brl(ticket_medio)}"

    ultimo_servico_nome = ultimo_servico["nome"] if ultimo_servico else "Nao definido"
    if categoria_top and categoria_top["total"] > 0:
        categoria_top_nome = categoria_top["nome"]
    elif sem_categoria > 0:
        categoria_top_nome = "Sem categoria"
    else:
        categoria_top_nome = "Nao definido"

    if total_servicos > 0:
        status_geral = "Organizado"
        status_nota = "Atualize precos e categorias sempre que necessario."
    else:
        status_geral = "Comece agora"
        status_nota = "Cadastre o primeiro servico para liberar insights."

    dica_titulo = "Padronize titulos"
    dica_nota = "Facilita buscas, filtros e relatorios."

    return render_template(
        "servicos.html",
        total_servicos=total_servicos,
        total_servicos_ativos=total_servicos_ativos,
        total_categorias=total_categorias,
        ticket_medio_fmt=ticket_medio_fmt,
        ultimo_servico_nome=ultimo_servico_nome,
        categoria_top_nome=categoria_top_nome,
        status_geral=status_geral,
        status_nota=status_nota,
        dica_titulo=dica_titulo,
        dica_nota=dica_nota,
    )


@app.route("/servicos/categorias", methods=["GET", "POST"])
@login_required
@permissao_required("pode_servicos")
def servicos_categorias():
    empresa = session["empresa"]
    garantir_tabela_servico_categorias()
    garantir_coluna_categoria_servico()
    if request.method == "POST":
        nome = (request.form.get("nome") or "").strip()
        if not nome:
            flash("Informe o nome da categoria.", "erro")
            return redirect(url_for("servicos_categorias"))
        if len(nome) > 60:
            flash("Nome da categoria muito longo (maximo: 60 caracteres).", "erro")
            return redirect(url_for("servicos_categorias"))

        with conectar() as conn:
            existe = conn.execute("""
                SELECT 1
                FROM servico_categorias
                WHERE empresa = ? AND UPPER(nome) = UPPER(?)
                LIMIT 1
            """, (empresa, nome)).fetchone()
            if existe:
                flash("Essa categoria ja existe.", "erro")
                return redirect(url_for("servicos_categorias"))

            conn.execute("""
                INSERT INTO servico_categorias (nome, empresa)
                VALUES (?, ?)
            """, (nome, empresa))
            conn.commit()
        flash("Categoria cadastrada com sucesso.", "sucesso")
        return redirect(url_for("servicos_categorias"))

    with conectar() as conn:
        categorias = conn.execute("""
            SELECT
                c.id,
                c.nome,
                COUNT(s.id) AS total_servicos,
                COALESCE(GROUP_CONCAT(CAST(s.id AS TEXT) || '::' || s.nome, '||'), '') AS servicos_lista
            FROM servico_categorias c
            LEFT JOIN servicos s
              ON s.categoria_id = c.id AND s.empresa = c.empresa
            WHERE c.empresa = ?
            GROUP BY c.id, c.nome
            ORDER BY c.nome
        """, (empresa,)).fetchall()
    return render_template("servicos_categorias.html", categorias=categorias)


@app.route("/servicos/categorias/servico/<int:servico_id>", methods=["POST"])
@login_required
@permissao_required("pode_servicos")
def mover_servico_categoria(servico_id):
    empresa = session["empresa"]
    garantir_tabela_servico_categorias()
    garantir_coluna_categoria_servico()

    categoria_raw = (request.form.get("categoria_id") or "").strip()
    categoria_id = int(categoria_raw) if categoria_raw.isdigit() else None

    with conectar() as conn:
        if categoria_id is not None:
            categoria_ok = conn.execute("""
                SELECT id FROM servico_categorias
                WHERE id = ? AND empresa = ?
            """, (categoria_id, empresa)).fetchone()
            if not categoria_ok:
                categoria_id = None

        conn.execute("""
            UPDATE servicos
            SET categoria_id = ?
            WHERE id = ? AND empresa = ?
        """, (categoria_id, servico_id, empresa))
        conn.commit()

    flash("ServiÃ§o movido de categoria.", "sucesso")
    return redirect(url_for("servicos_categorias"))


@app.route("/servicos/categorias/excluir/<int:id>", methods=["POST"])
@login_required
@permissao_required("pode_servicos")
def excluir_servico_categoria(id):
    empresa = session["empresa"]
    garantir_tabela_servico_categorias()
    garantir_coluna_categoria_servico()
    with conectar() as conn:
        em_uso = conn.execute("""
            SELECT COUNT(1) AS total
            FROM servicos
            WHERE empresa = ? AND categoria_id = ?
        """, (empresa, id)).fetchone()

        conn.execute("""
            UPDATE servicos
            SET categoria_id = NULL
            WHERE empresa = ? AND categoria_id = ?
        """, (empresa, id))

        conn.execute("""
            DELETE FROM servico_categorias
            WHERE id = ? AND empresa = ?
        """, (id, empresa))
        conn.commit()
    if em_uso and int(em_uso["total"] or 0) > 0:
        flash("Categoria excluida. Os servicos vinculados ficaram sem categoria.", "sucesso")
    else:
        flash("Categoria excluida com sucesso.", "sucesso")
    return redirect(url_for("servicos_categorias"))


@app.route("/servicos/categorias/editar/<int:id>", methods=["POST"])
@login_required
@permissao_required("pode_servicos")
def editar_servico_categoria(id):
    empresa = session["empresa"]
    garantir_tabela_servico_categorias()
    garantir_coluna_categoria_servico()
    novo_nome = (request.form.get("nome") or "").strip()

    if not novo_nome:
        flash("Informe o nome da categoria.", "erro")
        return redirect(url_for("servicos_categorias"))
    if len(novo_nome) > 60:
        flash("Nome da categoria muito longo (maximo: 60 caracteres).", "erro")
        return redirect(url_for("servicos_categorias"))

    with conectar() as conn:
        categoria = conn.execute("""
            SELECT id
            FROM servico_categorias
            WHERE id = ? AND empresa = ?
        """, (id, empresa)).fetchone()
        if not categoria:
            flash("Categoria nao encontrada.", "erro")
            return redirect(url_for("servicos_categorias"))

        duplicada = conn.execute("""
            SELECT 1
            FROM servico_categorias
            WHERE empresa = ?
              AND UPPER(nome) = UPPER(?)
              AND id <> ?
            LIMIT 1
        """, (empresa, novo_nome, id)).fetchone()
        if duplicada:
            flash("Ja existe outra categoria com esse nome.", "erro")
            return redirect(url_for("servicos_categorias"))

        conn.execute("""
            UPDATE servico_categorias
            SET nome = ?
            WHERE id = ? AND empresa = ?
        """, (novo_nome, id, empresa))
        conn.commit()

    flash("Categoria atualizada com sucesso.", "sucesso")
    return redirect(url_for("servicos_categorias"))



@app.route("/faturamento")
@login_required
def faturamento():
    return redirect(url_for("init"))


@app.route("/servicos/novo", methods=["GET", "POST"])
@login_required
@permissao_required("pode_servicos")
def servicos_novo():
    empresa = session["empresa"]
    garantir_tabela_servico_categorias()
    garantir_coluna_categoria_servico()
    garantir_colunas_comissao_servico()
    if request.method == "POST":
        nome = request.form["nome"]
        valor_bruto = (request.form.get("valor") or "").strip()
        valor_limpo = re.sub(r"[^0-9,\.]", "", valor_bruto)
        if "," in valor_limpo:
            valor_limpo = valor_limpo.replace(".", "").replace(",", ".")
        try:
            valor = float(valor_limpo)
        except Exception:
            flash("Valor invalido. Use um formato como 49,90.", "erro")
            return redirect(url_for("servicos_novo"))
        duracao = request.form["duracao"]
        comissao_tipo = (request.form.get("comissao_tipo") or "").strip().upper()
        comissao_valor_bruto = (request.form.get("comissao_valor") or "").strip()
        comissao_valor = None
        if comissao_tipo or comissao_valor_bruto:
            if comissao_tipo not in ("PERCENTUAL", "VALOR"):
                flash("Tipo de comissÃ£o invÃ¡lido.", "erro")
                return redirect(url_for("servicos_novo"))
            valor_limpo = re.sub(r"[^0-9,\.]", "", comissao_valor_bruto)
            if "," in valor_limpo:
                valor_limpo = valor_limpo.replace(".", "").replace(",", ".")
            try:
                comissao_valor = float(valor_limpo)
            except Exception:
                flash("Valor de comissÃ£o invÃ¡lido.", "erro")
                return redirect(url_for("servicos_novo"))
            if comissao_valor < 0:
                flash("Valor de comissÃ£o invÃ¡lido.", "erro")
                return redirect(url_for("servicos_novo"))
            if comissao_tipo == "PERCENTUAL" and comissao_valor > 100:
                flash("ComissÃ£o percentual deve ser entre 0 e 100.", "erro")
                return redirect(url_for("servicos_novo"))
        categoria_raw = (request.form.get("categoria_id") or "").strip()
        categoria_id = int(categoria_raw) if categoria_raw.isdigit() else None

        with conectar() as conn:
            if categoria_id is not None:
                categoria_ok = conn.execute("""
                    SELECT 1
                    FROM servico_categorias
                    WHERE id = ? AND empresa = ?
                """, (categoria_id, empresa)).fetchone()
                if not categoria_ok:
                    categoria_id = None
            conn.execute("""
                INSERT INTO servicos (nome, valor, duracao, categoria_id, comissao_tipo, comissao_valor, empresa)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (nome, valor, duracao, categoria_id, comissao_tipo or None, comissao_valor, empresa))
            conn.commit()

        return redirect(url_for("servicos_meus"))

    with conectar() as conn:
        categorias = conn.execute("""
            SELECT id, nome
            FROM servico_categorias
            WHERE empresa = ?
            ORDER BY nome
        """, (empresa,)).fetchall()
    return render_template("addservicos.html", categorias=categorias)


@app.route("/servicos/meus")
@login_required
@permissao_required("pode_servicos")
def servicos_meus():
    empresa = session["empresa"]
    garantir_tabela_servico_categorias()
    garantir_coluna_categoria_servico()
    garantir_colunas_comissao_servico()

    with conectar() as conn:
        try:
            rows = conn.execute("""
                SELECT s.*, c.nome AS categoria_nome
                FROM servicos s
                LEFT JOIN servico_categorias c
                  ON c.id = s.categoria_id AND c.empresa = s.empresa
                WHERE s.empresa = ?
                ORDER BY s.id DESC
            """, (empresa,)).fetchall()
        except sqlite3.OperationalError:
            # Fallback para ambientes com schema antigo ainda sem categoria.
            rows = conn.execute("""
                SELECT *
                FROM servicos
                WHERE empresa = ?
                ORDER BY id DESC
            """, (empresa,)).fetchall()

    servicos = []
    for row in rows:
        item = dict(row)
        item.setdefault("categoria_nome", None)
        valor_raw = item.get("valor")
        try:
            valor_num = float(valor_raw)
        except Exception:
            try:
                txt = str(valor_raw or "").strip()
                if "," in txt:
                    txt = txt.replace(".", "").replace(",", ".")
                valor_num = float(txt) if txt else 0.0
            except Exception:
                valor_num = 0.0
        item["valor_num"] = valor_num
        com_tipo = (item.get("comissao_tipo") or "").upper()
        com_val = item.get("comissao_valor")
        comissao_txt = "-"
        if com_tipo and com_val is not None:
            try:
                com_val_num = float(com_val)
            except Exception:
                com_val_num = None
            if com_val_num is not None:
                if com_tipo == "PERCENTUAL":
                    comissao_txt = f"{com_val_num:.0f}%"
                elif com_tipo == "VALOR":
                    comissao_txt = f"R$ {com_val_num:.2f}"
        item["comissao_txt"] = comissao_txt
        servicos.append(item)

    return render_template("addmeusservicos.html", servicos=servicos)


@app.route("/servicos/importar", methods=["POST"])
@login_required
@permissao_required("pode_servicos")
def importar_servicos():
    aceita_json = "application/json" in (request.headers.get("Accept", "") or "").lower()

    def resposta_importacao(ok, status=200, erro=None, importados=0, com_erro=0, erros=None, total_linhas=0):
        payload = {
            "ok": bool(ok),
            "erro": erro,
            "importados": int(importados or 0),
            "com_erro": int(com_erro or 0),
            "erros": erros or [],
            "total_linhas": int(total_linhas or 0),
        }
        if aceita_json:
            return payload, status

        if ok:
            msg = f"{importados} serviço(s) importado(s) com sucesso."
            if com_erro:
                msg += f" {com_erro} linha(s) com erro."
            flash(msg, "sucesso")
            if erros:
                resumo = "; ".join([f"L{e.get('linha')}: {e.get('erro')}" for e in erros[:5]])
                flash(f"Erros na importação: {resumo}", "erro")
        else:
            flash(str(erro or "").strip() or "Não foi possível importar os serviços.", "erro")
        return redirect(url_for("servicos_meus"))

    empresa = session["empresa"]
    garantir_tabela_servico_categorias()
    garantir_coluna_categoria_servico()

    arquivo = request.files.get("arquivo_servicos")
    if not arquivo or not arquivo.filename:
        return resposta_importacao(False, status=400, erro="Selecione um arquivo para importar.")

    nome_seguro = secure_filename(arquivo.filename)
    ext = os.path.splitext(nome_seguro)[1].lower()
    if ext not in {".xlsx", ".csv"}:
        return resposta_importacao(False, status=400, erro="Formato inválido. Envie arquivo .xlsx ou .csv.")

    def encontrar_indice(cabecalho, aliases):
        for nome in aliases:
            if nome in cabecalho:
                return cabecalho.index(nome)
        return None

    def parse_valor_servico(valor):
        txt = _valor_texto_planilha(valor)
        if not txt:
            return None
        txt = re.sub(r"[^0-9,.\-]", "", txt)
        if "," in txt:
            txt = txt.replace(".", "").replace(",", ".")
        try:
            valor_num = float(txt)
        except Exception:
            return None
        if valor_num <= 0:
            return None
        return round(valor_num, 2)

    def parse_duracao_servico(valor):
        txt = _valor_texto_planilha(valor)
        if not txt:
            return None
        digitos = re.sub(r"\D+", "", txt)
        if not digitos:
            return None
        try:
            minutos = int(digitos)
        except Exception:
            return None
        if minutos <= 0:
            return None
        return str(minutos)

    linhas = []
    erro_estrutura = None

    if ext == ".xlsx":
        if load_workbook is None:
            return resposta_importacao(False, status=500, erro="Biblioteca openpyxl não instalada no servidor.")
        wb = None
        try:
            arquivo.stream.seek(0)
            wb = load_workbook(filename=arquivo.stream, data_only=True, read_only=True)
            ws = wb.active
            header = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
            if not header:
                erro_estrutura = "Planilha vazia."
            else:
                cabecalho = [normalizar_cabecalho_planilha(v) for v in header]
                idx_nome = encontrar_indice(cabecalho, ["NOME", "SERVICO", "SERVIÇO"])
                idx_valor = encontrar_indice(cabecalho, ["VALOR", "PRECO", "PREÇO"])
                idx_duracao = encontrar_indice(cabecalho, ["DURACAO", "DURAÇÃO", "TEMPO", "MINUTOS"])
                idx_categoria = encontrar_indice(cabecalho, ["CATEGORIA"])

                if idx_nome is None or idx_valor is None or idx_duracao is None:
                    erro_estrutura = "Modelo inválido. A primeira linha deve conter NOME, VALOR e DURACAO."
                else:
                    for row_number, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                        nome = _valor_texto_planilha(row[idx_nome]) if idx_nome < len(row) else ""
                        valor = _valor_texto_planilha(row[idx_valor]) if idx_valor < len(row) else ""
                        duracao = _valor_texto_planilha(row[idx_duracao]) if idx_duracao < len(row) else ""
                        categoria = _valor_texto_planilha(row[idx_categoria]) if idx_categoria is not None and idx_categoria < len(row) else ""
                        linhas.append({
                            "linha": row_number,
                            "nome": nome,
                            "valor": valor,
                            "duracao": duracao,
                            "categoria": categoria,
                        })
        except Exception:
            return resposta_importacao(False, status=400, erro="Não foi possível ler a planilha. Verifique se o arquivo está válido.")
        finally:
            try:
                if wb is not None:
                    wb.close()
            except Exception:
                pass
    else:
        try:
            arquivo.stream.seek(0)
            bruto = arquivo.stream.read()
            try:
                texto = bruto.decode("utf-8-sig")
            except UnicodeDecodeError:
                texto = bruto.decode("latin-1")

            linhas_csv = [l for l in texto.splitlines() if l.strip()]
            if not linhas_csv:
                erro_estrutura = "Arquivo CSV vazio."
            else:
                primeira = linhas_csv[0]
                delimitador = ";" if primeira.count(";") > primeira.count(",") else ","
                reader = csv.reader(linhas_csv, delimiter=delimitador)
                dados = list(reader)
                if not dados:
                    erro_estrutura = "Arquivo CSV vazio."
                else:
                    cabecalho = [normalizar_cabecalho_planilha(v) for v in dados[0]]
                    idx_nome = encontrar_indice(cabecalho, ["NOME", "SERVICO", "SERVIÇO"])
                    idx_valor = encontrar_indice(cabecalho, ["VALOR", "PRECO", "PREÇO"])
                    idx_duracao = encontrar_indice(cabecalho, ["DURACAO", "DURAÇÃO", "TEMPO", "MINUTOS"])
                    idx_categoria = encontrar_indice(cabecalho, ["CATEGORIA"])

                    if idx_nome is None or idx_valor is None or idx_duracao is None:
                        erro_estrutura = "Modelo inválido. O cabeçalho deve conter NOME, VALOR e DURACAO."
                    else:
                        for row_number, row in enumerate(dados[1:], start=2):
                            nome = _valor_texto_planilha(row[idx_nome]) if idx_nome < len(row) else ""
                            valor = _valor_texto_planilha(row[idx_valor]) if idx_valor < len(row) else ""
                            duracao = _valor_texto_planilha(row[idx_duracao]) if idx_duracao < len(row) else ""
                            categoria = _valor_texto_planilha(row[idx_categoria]) if idx_categoria is not None and idx_categoria < len(row) else ""
                            linhas.append({
                                "linha": row_number,
                                "nome": nome,
                                "valor": valor,
                            "duracao": duracao,
                            "categoria": categoria,
                            })
        except Exception:
            return resposta_importacao(False, status=400, erro="Não foi possível ler o CSV. Verifique encoding e formato.")

    if erro_estrutura:
        return resposta_importacao(False, status=400, erro=erro_estrutura)
    if not linhas:
        return resposta_importacao(False, status=400, erro="Nenhuma linha encontrada para importar.")

    with conectar() as conn:
        categorias_db = conn.execute("""
            SELECT id, nome
            FROM servico_categorias
            WHERE empresa = ?
        """, (empresa,)).fetchall()
        categoria_por_nome = {}
        for cat in categorias_db:
            chave = normalizar_cabecalho_planilha(cat["nome"])
            if chave and chave not in categoria_por_nome:
                categoria_por_nome[chave] = cat["id"]

        erros = []
        registros = []
        nomes_lote = set()

        for item in linhas:
            linha = item["linha"]
            nome = remover_acentos((item.get("nome") or "").strip())
            valor = parse_valor_servico(item.get("valor"))
            duracao = parse_duracao_servico(item.get("duracao"))
            categoria_nome = (item.get("categoria") or "").strip()

            if not nome:
                erros.append({"linha": linha, "erro": "Nome obrigatório."})
                continue
            if valor is None:
                erros.append({"linha": linha, "erro": "Valor inválido."})
                continue
            if duracao is None:
                erros.append({"linha": linha, "erro": "Duração inválida."})
                continue

            chave_nome = normalizar_cabecalho_planilha(nome)
            if chave_nome in nomes_lote:
                erros.append({"linha": linha, "erro": "Serviço duplicado no arquivo."})
                continue

            categoria_id = None
            if categoria_nome:
                chave_categoria = normalizar_cabecalho_planilha(categoria_nome)
                if chave_categoria in categoria_por_nome:
                    categoria_id = categoria_por_nome[chave_categoria]
                else:
                    cursor_cat = conn.execute("""
                        INSERT INTO servico_categorias (nome, empresa)
                        VALUES (?, ?)
                    """, (remover_acentos(categoria_nome), empresa))
                    categoria_id = cursor_cat.lastrowid
                    categoria_por_nome[chave_categoria] = categoria_id

            nomes_lote.add(chave_nome)
            registros.append((nome, valor, duracao, categoria_id, empresa))

        if registros:
            conn.executemany("""
                INSERT INTO servicos (nome, valor, duracao, categoria_id, empresa)
                VALUES (?, ?, ?, ?, ?)
            """, registros)
            conn.commit()

    if not registros:
        return resposta_importacao(
            False,
            status=400,
            erro="Nenhum serviço foi importado.",
            importados=0,
            com_erro=len(erros),
            erros=erros[:100],
            total_linhas=len(linhas),
        )

    return resposta_importacao(
        True,
        status=200,
        importados=len(registros),
        com_erro=len(erros),
        erros=erros[:100],
        total_linhas=len(linhas),
    )


@app.route("/servicos/importar/modelo")
@login_required
@permissao_required("pode_servicos")
def baixar_modelo_importacao_servicos():
    if Workbook is None:
        flash("Biblioteca openpyxl não instalada no servidor.", "erro")
        return redirect(url_for("servicos_meus"))

    wb = Workbook()
    ws = wb.active
    ws.title = "Servicos"
    ws.append(["NOME", "VALOR", "DURACAO", "CATEGORIA"])
    ws.append(["CORTE MASCULINO", "45,00", "30", "CORTES"])

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    wb.close()

    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name="modelo_importacao_servicos.xlsx"
    )



@app.route("/dashboard")
@login_required
@permissao_pagina_required("dashboard")
@plano_minimo_required("medio")
def dashboard():
    return render_template("dashboard.html")


@app.route("/faq")
@login_required
def faq():
    return render_template("faq.html")


@app.route("/tutorial")
@login_required
@permissao_pagina_required("tutorial")
def tutorial():
    return render_template("tutorial.html")


@app.route("/configuracao")
@login_required
@permissao_required("pode_configuracoes")
def configuracao():
    empresa = session.get("empresa")
    empresa_id = None
    usuario_email = ""
    if empresa:
        with conectar() as conn:
            row = conn.execute("""
                SELECT id
                FROM empresa_dados
                WHERE empresa = ?
                LIMIT 1
            """, (empresa,)).fetchone()
            if row:
                empresa_id = row["id"]
            user_row = conn.execute("""
                SELECT email
                FROM usuarios
                WHERE id = ? AND empresa = ?
                LIMIT 1
            """, (session.get("usuario_id"), empresa)).fetchone()
            if user_row:
                usuario_email = user_row["email"] or ""
    modal_qs = (request.args.get("modal") or "").strip().lower()
    abrir_modal_comissoes = modal_qs == "comissoes"
    abrir_modal_empresa = modal_qs == "empresa"
    return render_template(
        "configuracao.html",
        empresa_id=empresa_id,
        abrir_modal_comissoes=abrir_modal_comissoes,
        abrir_modal_empresa=abrir_modal_empresa,
        usuario_email=usuario_email,
    )


@app.route("/configuracao/perfil")
@login_required
def perfil_usuario():
    usuario_id = session["usuario_id"]
    with conectar() as conn:
        usuario = conn.execute("""
            SELECT nome, email, numero, empresa, foto,
                   cpf, data_nascimento, endereco, numero_endereco,
                   bairro, cidade, estado, cep
            FROM usuarios
            WHERE id = ?
        """, (usuario_id,)).fetchone()

    return render_template("perfil_usuario.html", usuario=usuario)


@app.route("/configuracao/perfil/atualizar", methods=["POST"])
@login_required
def atualizar_perfil_usuario():
    usuario_id = session["usuario_id"]
    nome = request.form.get("nome", "").strip()
    email = request.form.get("email", "").strip().lower()
    numero = request.form.get("numero", "").strip()
    cpf = request.form.get("cpf", "").strip()
    data_nascimento = request.form.get("data_nascimento", "").strip()
    endereco = request.form.get("endereco", "").strip()
    numero_endereco = request.form.get("numero_endereco", "").strip()
    bairro = request.form.get("bairro", "").strip()
    cidade = request.form.get("cidade", "").strip()
    estado = request.form.get("estado", "").strip()
    cep = request.form.get("cep", "").strip()

    if not nome or not email or not numero:
        flash("Nome, email e telefone são obrigatórios.", "erro")
        return redirect(url_for("perfil_usuario"))

    numero_limpo = "".join(ch for ch in numero if ch.isdigit())
    if len(numero_limpo) < 10 or len(numero_limpo) > 11:
        flash("Telefone inválido.", "erro")
        return redirect(url_for("perfil_usuario"))

    cpf_limpo = "".join(ch for ch in cpf if ch.isdigit())
    if cpf_limpo and len(cpf_limpo) != 11:
        cpf_limpo = ""

    cep_limpo = "".join(ch for ch in cep if ch.isdigit())
    if cep_limpo and len(cep_limpo) != 8:
        flash("CEP inválido.", "erro")
        return redirect(url_for("perfil_usuario"))

    try:
        with conectar() as conn:
            atual = conn.execute("""
                SELECT email
                FROM usuarios
                WHERE id = ?
            """, (usuario_id,)).fetchone()
            if atual and eh_usuario_dev(atual["email"]) and email != DEV_USER_EMAIL:
                flash("Esta conta técnica é protegida e não permite alteração de email.", "erro")
                return redirect(url_for("perfil_usuario"))
            conn.execute("""
                UPDATE usuarios
                SET nome = ?, email = ?, numero = ?,
                    cpf = ?, data_nascimento = ?, endereco = ?,
                    numero_endereco = ?, bairro = ?, cidade = ?,
                    estado = ?, cep = ?
                WHERE id = ?
            """, (
                nome, email, numero_limpo,
                cpf_limpo, data_nascimento, endereco,
                numero_endereco, bairro, cidade,
                estado, cep_limpo,
                usuario_id
            ))
            conn.commit()
    except sqlite3.IntegrityError:
        flash("Email já cadastrado.", "erro")
        return redirect(url_for("perfil_usuario"))

    flash("Perfil atualizado com sucesso.", "sucesso")
    return redirect(url_for("perfil_usuario"))


@app.route("/configuracao/perfil/foto", methods=["POST"])
@login_required
def atualizar_foto_perfil():
    usuario_id = session["usuario_id"]
    foto_usuario = request.files.get("foto_usuario")
    if not foto_usuario or not foto_usuario.filename:
        flash("Selecione uma foto válida.", "erro")
        return redirect(url_for("perfil_usuario"))
    if not arquivo_imagem_valido(foto_usuario):
        flash("Formato de foto invalido. Use PNG, JPG, JPEG, WEBP ou GIF.", "erro")
        return redirect(url_for("perfil_usuario"))

    ext = os.path.splitext(secure_filename(foto_usuario.filename))[1].lower()
    nome_foto = f"usuario_{usuario_id}_{int(time.time())}{ext}"
    caminho_foto = os.path.join(USUARIOS_UPLOAD_FOLDER, nome_foto)
    foto_usuario.save(caminho_foto)

    with conectar() as conn:
        conn.execute(
            "UPDATE usuarios SET foto = ? WHERE id = ?",
            (nome_foto, usuario_id)
        )
        conn.commit()

    flash("Foto de perfil atualizada.", "sucesso")
    return redirect(url_for("perfil_usuario"))

@app.route("/despesas")
@login_required
@permissao_pagina_required("despesas")
def despesas():
    return render_template("despesas.html")

@app.route("/checkout")
@login_required
@permissao_pagina_required("checkout")
def checkout():
    return render_template("checkout.html")


@app.route("/checkout-plano")
def checkout_plano():
    plano_param_bruto = (request.args.get("plan") or "").strip()
    plano_param = normalizar_plano_assinatura(plano_param_bruto) if plano_param_bruto else ""
    nomes_publicos = {
        "basico": "Plano Básico",
        "medio": "Plano Padrão",
        "premium": "Plano Premium",
    }
    planos_cfg = [p for p in listar_planos_assinatura() if p]
    planos = {}
    for cfg in planos_cfg:
        planos[cfg["id"]] = {
            "id": cfg["id"],
            "nome": nomes_publicos.get(cfg["id"], cfg["nome"]),
            "preco": formatar_brl(cfg["preco"]),
            "descricao": cfg.get("descricao") or "",
            "features_publicas": list(cfg.get("features_publicas") or []),
        }

    plano_selecionado = planos.get(plano_param) or planos.get("medio") or planos.get("premium")
    cadastro_pendente = bool(session.get("cadastro_pendente_id"))
    return render_template(
        "checkout_plano.html",
        plano_selecionado=plano_selecionado,
        planos_assinatura=list(planos.values()),
        cadastro_pendente=cadastro_pendente,
        test_mode=checkout_test_mode_ativo(),
    )


@app.route("/trial-expirado")
@login_required
def trial_expirado():
    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")
    status_trial = obter_status_trial_usuario(usuario_id, empresa) if usuario_id and empresa else None

    if not status_trial or not status_trial.get("bloqueado"):
        return redirect(url_for("init"))

    return render_template(
        "trial_expirado.html",
        checkout_url=url_for("checkout_plano"),
    )


@app.route("/checkout/assinar", methods=["POST"])
def checkout_assinar():
    plano_id = (request.form.get("plano_assinatura") or "").strip().lower()
    plano_cfg = obter_config_plano(plano_id)
    if not plano_cfg:
        flash("Selecione um plano valido para continuar.", "erro")
        return redirect(url_for("checkout_plano", plan=plano_id))

    usuario_id = session.get("cadastro_pendente_id") or session.get("usuario_id")
    if usuario_id:
        with conectar() as conn:
            usuario = conn.execute(
                "SELECT id, nome, email FROM usuarios WHERE id = ?",
                (usuario_id,),
            ).fetchone()

            if usuario:
                _perms_normalizadas, valores_permissoes = preparar_valores_permissoes_usuario(plano_cfg["permissoes"])
                conn.execute("""
                    UPDATE usuarios
                    SET plano = ?,
                        plan_type = ?,
                        pode_servicos = ?,
                        pode_profissionais = ?,
                        pode_comissoes = ?,
                        pode_faturamento = ?,
                        pode_configuracoes = ?,
                        {sets_paginas},
                        status_assinatura = 'pending',
                        subscription_status = 'pending',
                        is_blocked = 0,
                        trial_start_date = NULL,
                        trial_end_date = NULL
                    WHERE id = ?
                """.format(
                    sets_paginas=", ".join(f"{coluna} = ?" for coluna in PERMISSOES_PAGINA_COLUNAS)
                ), (
                    plano_id,
                    plano_id,
                    valores_permissoes["pode_servicos"],
                    valores_permissoes["pode_profissionais"],
                    valores_permissoes["pode_comissoes"],
                    valores_permissoes["pode_faturamento"],
                    valores_permissoes["pode_configuracoes"],
                    *[valores_permissoes[coluna] for coluna in PERMISSOES_PAGINA_COLUNAS],
                    usuario_id,
                ))
                conn.commit()

        if not usuario:
            flash("Cadastro nao encontrado. Tente novamente.", "erro")
            return redirect(url_for("checkout_plano", plan=plano_id))

        session["cadastro_pendente_plano"] = plano_id
        external_reference = f"user_{usuario_id}_{uuid.uuid4().hex[:8]}"

        with conectar() as conn:
            conn.execute("""
                INSERT INTO pagamentos_assinatura (
                    usuario_id, plano, status, external_reference
                ) VALUES (?, ?, ?, ?)
            """, (
                usuario_id,
                plano_id,
                "PENDENTE",
                external_reference,
            ))
            conn.commit()

        try:
            stripe_session = _criar_checkout_stripe(external_reference, plano_cfg, usuario["nome"], usuario["email"])
        except Exception:
            logger_payments.exception("Falha ao criar sessao Stripe. external_reference=%s", external_reference)
            flash("Nao foi possivel iniciar o pagamento na Stripe. Verifique STRIPE_SECRET_KEY.", "erro")
            return redirect(url_for("checkout_plano", plan=plano_id))

        session_url = (stripe_session.get("url") or "").strip()
        if not session_url:
            flash("Stripe nao retornou URL de checkout.", "erro")
            return redirect(url_for("checkout_plano", plan=plano_id))
        if not _host_externo_permitido(session_url):
            flash("Destino de checkout Stripe invalido para redirecionamento.", "erro")
            return redirect(url_for("checkout_plano", plan=plano_id))

        with conectar() as conn:
            conn.execute("""
                UPDATE pagamentos_assinatura
                SET mp_preference_id = ?, atualizado_em = datetime('now')
                WHERE external_reference = ?
            """, (stripe_session.get("id") or "", external_reference))
            conn.commit()

        return redirect(session_url)

    nome = request.form.get("nome", "").strip()
    email = request.form.get("email", "").strip().lower()
    if not nome or not email:
        flash("Informe nome e email para continuar.", "erro")
        return redirect(url_for("checkout_plano", plan=plano_id))

    external_reference = f"checkout_{uuid.uuid4().hex[:10]}"

    with conectar() as conn:
        conn.execute("""
            INSERT INTO checkout_assinaturas (
                nome, email, plano, status, external_reference
            ) VALUES (?, ?, ?, 'PENDENTE', ?)
        """, (
            nome,
            email,
            plano_id,
            external_reference,
        ))
        conn.commit()

    try:
        stripe_session = _criar_checkout_stripe(external_reference, plano_cfg, nome, email)
    except Exception:
        logger_payments.exception("Falha ao criar sessao Stripe (checkout publico). external_reference=%s", external_reference)
        flash("Nao foi possivel iniciar o pagamento na Stripe. Verifique STRIPE_SECRET_KEY.", "erro")
        return redirect(url_for("checkout_plano", plan=plano_id))

    session_url = (stripe_session.get("url") or "").strip()
    if not session_url:
        flash("Stripe nao retornou URL de checkout.", "erro")
        return redirect(url_for("checkout_plano", plan=plano_id))
    if not _host_externo_permitido(session_url):
        flash("Destino de checkout Stripe invalido para redirecionamento.", "erro")
        return redirect(url_for("checkout_plano", plan=plano_id))

    with conectar() as conn:
        conn.execute("""
            UPDATE checkout_assinaturas
            SET mp_preference_id = ?, atualizado_em = datetime('now')
            WHERE external_reference = ?
        """, (stripe_session.get("id") or "", external_reference))
        conn.commit()

    return redirect(session_url)


@app.route("/checkout/redirecionar")
def checkout_redirecionar_externo():
    destino = session.pop("checkout_redirect_url", "")
    if not _host_externo_permitido(destino):
        flash("Destino de pagamento invalido.", "erro")
        return redirect(url_for("checkout_plano"))
    return render_template("checkout_redirect.html", destino=destino)


def _mapear_status_pagamento(status_pagamento):
    s = (status_pagamento or "").strip().lower()
    if s in {"approved", "aprovado", "paid", "success", "succeeded"}:
        return "APROVADO", "active"
    if s in {"pending", "pendente", "in_process", "processing"}:
        return "PENDENTE", "pending"
    if s in {"rejected", "failed", "erro", "cancelled", "canceled", "recusado"}:
        return "RECUSADO", "canceled"
    return "ERRO", "pending"


def _processar_status_pagamento(payment_id, external_reference, status_pagamento):
    if not external_reference:
        return False

    status_pg, status_ass = _mapear_status_pagamento(status_pagamento)

    try:
        with conectar() as conn:
            pagamento = conn.execute("""
                SELECT usuario_id, plano, status
                FROM pagamentos_assinatura
                WHERE external_reference = ?
            """, (external_reference,)).fetchone()

            if pagamento:
                conn.execute("""
                    UPDATE pagamentos_assinatura
                    SET status = ?, mp_payment_id = ?, atualizado_em = datetime('now')
                    WHERE external_reference = ?
                """, (status_pg, str(payment_id or ""), external_reference))

                # Atualiza status do usuario conforme resultado.
                if status_ass == "active":
                    conn.execute("""
                        UPDATE usuarios
                        SET plano = ?,
                            plan_type = ?,
                            status_assinatura = 'active',
                            subscription_status = 'active',
                            is_blocked = 0,
                            trial_start_date = NULL,
                            trial_end_date = NULL,
                            pago_em = datetime('now')
                        WHERE id = ?
                    """, (pagamento["plano"], pagamento["plano"], pagamento["usuario_id"]))
                elif status_ass in {"pending", "canceled"}:
                    conn.execute("""
                        UPDATE usuarios
                        SET status_assinatura = ?,
                            subscription_status = ?,
                            is_blocked = CASE WHEN ? = 'canceled' THEN 1 ELSE is_blocked END
                        WHERE id = ?
                    """, (status_ass, status_ass, status_ass, pagamento["usuario_id"]))

                conn.commit()
                return True

            compra = conn.execute("""
                SELECT id, nome, email, plano, status, token_cadastro, token_expira_em
                FROM checkout_assinaturas
                WHERE external_reference = ?
            """, (external_reference,)).fetchone()

            if not compra:
                return False

            status_atual = (compra["status"] or "").upper()
            if status_pg == "APROVADO" and status_atual not in {"APROVADO", "CADASTRO_CRIADO"}:
                token = compra["token_cadastro"] or uuid.uuid4().hex
                expira_em = (datetime.utcnow() + timedelta(hours=TOKEN_CADASTRO_VALIDADE_HORAS)).strftime("%Y-%m-%d %H:%M:%S")
                conn.execute("""
                    UPDATE checkout_assinaturas
                    SET status = ?, mp_payment_id = ?, token_cadastro = ?, token_expira_em = ?, atualizado_em = datetime('now')
                    WHERE id = ?
                """, ("APROVADO", str(payment_id or ""), token, expira_em, compra["id"]))
                conn.commit()

                link_cadastro = url_for("cadastro_convite", token=token, _external=True)
                enviado = enviar_email_compra(compra["email"], compra["nome"], link_cadastro)
                if not enviado:
                    logger_payments.warning("Pagamento aprovado, mas falhou envio de email. external_reference=%s", external_reference)
                return True

            if status_pg != status_atual and status_atual not in {"CADASTRO_CRIADO"}:
                conn.execute("""
                    UPDATE checkout_assinaturas
                    SET status = ?, mp_payment_id = COALESCE(?, mp_payment_id), atualizado_em = datetime('now')
                    WHERE id = ?
                """, (status_pg, str(payment_id or ""), compra["id"]))
                conn.commit()
            return True
    except Exception:
        logger_payments.exception("Falha ao processar status de pagamento. payment_id=%s external_reference=%s", payment_id, external_reference)
        return False


@app.route("/webhooks/stripe", methods=["POST"])
def webhook_stripe():
    payload = request.get_data() or b""
    assinatura = request.headers.get("Stripe-Signature", "")
    try:
        evento = payments.validar_evento_webhook_stripe(payload, assinatura)
    except RuntimeError:
        logger_payments.exception("Webhook Stripe sem configuracao de secret.")
        return {"ok": False}, 400
    except Exception:
        logger_payments.exception("Falha ao validar assinatura do webhook Stripe.")
        return {"ok": False}, 400

    tipo = (evento.get("type") or "").strip().lower()
    objeto = ((evento.get("data") or {}).get("object") or {})
    external_reference = (
        (objeto.get("client_reference_id") or "").strip()
        or str(((objeto.get("metadata") or {}).get("external_reference") or "")).strip()
    )

    if tipo == "checkout.session.completed":
        pagamento_id = str(objeto.get("payment_intent") or objeto.get("id") or "")
        status = (objeto.get("payment_status") or "").strip().lower() or "approved"
        _processar_status_pagamento(pagamento_id, external_reference, status)
    elif tipo == "checkout.session.async_payment_succeeded":
        pagamento_id = str(objeto.get("payment_intent") or objeto.get("id") or "")
        _processar_status_pagamento(pagamento_id, external_reference, "approved")
    elif tipo == "checkout.session.async_payment_failed":
        pagamento_id = str(objeto.get("payment_intent") or objeto.get("id") or "")
        _processar_status_pagamento(pagamento_id, external_reference, "rejected")

    return {"ok": True}, 200


@app.route("/pagamento/sucesso")
def pagamento_sucesso():
    status = (request.args.get("status") or request.args.get("collection_status") or "approved").lower()
    external_reference = request.args.get("external_reference") or ""
    payment_id = request.args.get("payment_id") or request.args.get("collection_id")
    session_id = (request.args.get("session_id") or "").strip()

    if external_reference and payments.stripe_configurado():
        if not session_id:
            flash("Retorno da Stripe sem session_id. Nao foi possivel validar pagamento.", "erro")
            return redirect(url_for("checkout_plano"))
        if not payments.checkout_session_pago(session_id, external_reference):
            flash("Nao foi possivel validar o pagamento com seguranca na Stripe.", "erro")
            return redirect(url_for("checkout_plano"))
        if not payment_id:
            payment_id = session_id
        status = "approved"

    if external_reference and _processar_status_pagamento(str(payment_id or ""), external_reference, status):
        session.pop("cadastro_pendente_id", None)
        session.pop("cadastro_pendente_plano", None)
        session.pop("cadastro_pendente_email", None)

        if external_reference.startswith("user_"):
            flash("Pagamento confirmado. Agora voce ja pode fazer login.", "sucesso")
            return redirect(url_for("login"))

        flash("Pagamento confirmado. Enviamos um email com o link para criar seu cadastro.", "sucesso")
        return redirect(url_for("checkout_plano"))

    flash("Pagamento nao confirmado. Tente novamente.", "erro")
    return redirect(url_for("checkout_plano"))


@app.route("/pagamento/pendente")
def pagamento_pendente():
    external_reference = request.args.get("external_reference") or ""
    payment_id = request.args.get("payment_id") or request.args.get("collection_id")
    if external_reference:
        _processar_status_pagamento(str(payment_id or ""), external_reference, "pending")
    flash("Pagamento pendente. Assim que confirmar, o login sera liberado.", "erro")
    return redirect(url_for("checkout_plano"))


@app.route("/pagamento/falha")
def pagamento_falha():
    external_reference = request.args.get("external_reference") or ""
    payment_id = request.args.get("payment_id") or request.args.get("collection_id")
    if external_reference:
        _processar_status_pagamento(str(payment_id or ""), external_reference, "rejected")
    flash("Pagamento nao aprovado. Tente novamente.", "erro")
    return redirect(url_for("checkout_plano"))

@app.route("/relatorios")
@login_required
@permissao_pagina_required("relatorios")
@plano_minimo_required("medio")
def relatorios():
    return render_template("relatorios.html")


@app.route("/crm")
@login_required
@permissao_pagina_required("crm")
def crm():
    return render_template("crm.html")




@app.route("/api/agendamento/<int:id>")
@login_required
def api_agendamento(id):
    empresa = session["empresa"]

    with conectar() as conn:
        ag = conn.execute("""
            SELECT 
              a.*, 
              c.nome AS cliente_nome,
              c.telefone,
              p.nome AS profissional_nome,
              GROUP_CONCAT(s.nome, ' + ') AS servicos_nomes,
              GROUP_CONCAT(s.id) AS servicos_ids,
              COALESCE(SUM(s.valor), 0) AS valor_total,
              COALESCE(SUM(CAST(s.duracao AS INTEGER)), 0) AS duracao_total
            FROM agendamentos a
            JOIN clientes c ON c.id = a.cliente_id
            JOIN profissionais p ON p.id = a.profissional_id
            LEFT JOIN agendamento_servicos ags
              ON ags.agendamento_id = a.id
              AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            WHERE a.id = ? AND a.empresa = ?
            GROUP BY a.id
        """, (id, empresa)).fetchone()

    if not ag:
        return {"erro": "Agendamento não encontrado"}, 404

    resposta = dict(ag)
    servicos_ids = resposta.get("servicos_ids") or ""
    resposta["servicos_ids"] = [int(x) for x in servicos_ids.split(",") if x.strip().isdigit()]
    resposta["servico_nome"] = resposta.get("servicos_nomes") or resposta.get("servico_nome")
    return resposta









@app.route("/agenda/status/<int:id>", methods=["PUT"])
@login_required
def atualizar_status(id):
    empresa = session["empresa"]
    data = request.get_json()
    novo_status = (data.get("status") or "").strip().upper()

    with conectar() as conn:
        agendamento_id = data["agendamento_id"]
        ag = conn.execute("""
            SELECT a.status, a.cliente_id, a.data, a.profissional_id,
                   COALESCE(GROUP_CONCAT(s.nome, ' + '), '') AS servicos
            FROM agendamentos a
            LEFT JOIN agendamento_servicos ags
              ON ags.agendamento_id = a.id
              AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            WHERE a.id = ? AND a.empresa = ?
            GROUP BY a.id
        """, (id, empresa)).fetchone()

        conn.execute("""
            UPDATE agendamentos
            SET status = ?
            WHERE id = ? AND empresa = ?
        """, (novo_status, id, empresa))

        if novo_status and not novo_status.startswith("CHECKIN"):
            conn.execute("""
                UPDATE agendamentos
                SET checkin_status = NULL,
                    checkin_at = NULL,
                    checkin_expira_em = NULL
                WHERE id = ? AND empresa = ?
            """, (id, empresa))

        if ag and novo_status == "ATENDIDO" and (ag["status"] or "") != "ATENDIDO":
            conn.execute("""
                DELETE FROM crm_excluidos
                WHERE cliente_id = ? AND empresa = ?
            """, (ag["cliente_id"], empresa))
            data_retorno = None
            if ag["data"]:
                data_retorno = conn.execute("SELECT date(?, '+6 day')", (ag["data"],)).fetchone()[0]
            if data_retorno:
                conn.execute("""
                    INSERT INTO retorno_alertas (
                        cliente_id, profissional_id, servico_texto, data_retorno,
                        observacao, status, empresa
                    ) VALUES (?, ?, ?, ?, ?, 'AGUARDANDO', ?)
                """, (
                    ag["cliente_id"],
                    ag["profissional_id"],
                    ag["servicos"],
                    data_retorno,
                    "Alerta automatico 6 dias apos atendimento.",
                    empresa,
                ))
        elif ag and novo_status == "FALTOU" and (ag["status"] or "") != "FALTOU":
            # Garante alerta de faltante para aparecer no CRM
            conn.execute("""
                DELETE FROM crm_excluidos
                WHERE cliente_id = ? AND empresa = ?
            """, (ag["cliente_id"], empresa))
            cursor = conn.execute("""
                UPDATE retorno_alertas
                SET status = 'FALTOU',
                    data_retorno = date('now'),
                    atualizado_em = datetime('now')
                WHERE cliente_id = ?
                  AND empresa = ?
                  AND UPPER(COALESCE(status, '')) <> 'ARQUIVADO'
            """, (ag["cliente_id"], empresa))
            if cursor.rowcount == 0:
                conn.execute("""
                    INSERT INTO retorno_alertas (
                        cliente_id, profissional_id, servico_texto, data_retorno,
                        observacao, status, empresa
                    ) VALUES (?, ?, ?, date('now'), ?, 'FALTOU', ?)
                """, (
                    ag["cliente_id"],
                    ag["profissional_id"],
                    ag["servicos"],
                    "Cliente faltou ao agendamento.",
                    empresa,
                ))
        elif ag and (("AGEND" in novo_status) or ("ESPERA" in novo_status) or ("CONFIRM" in novo_status)):
            # Se reagendou/confirmou, tira da coluna de faltantes e leva para agendados no CRM
            conn.execute("""
                DELETE FROM crm_excluidos
                WHERE cliente_id = ? AND empresa = ?
            """, (ag["cliente_id"], empresa))
            data_retorno = ag["data"] or None
            alerta_row = conn.execute("""
                SELECT id
                FROM retorno_alertas
                WHERE cliente_id = ?
                  AND empresa = ?
                  AND UPPER(COALESCE(status, '')) <> 'ARQUIVADO'
                ORDER BY data_retorno DESC, id DESC
                LIMIT 1
            """, (ag["cliente_id"], empresa)).fetchone()
            if alerta_row:
                if data_retorno:
                    conn.execute("""
                        UPDATE retorno_alertas
                        SET status = 'AGENDADO', data_retorno = ?, atualizado_em = datetime('now')
                        WHERE id = ? AND empresa = ?
                    """, (data_retorno, alerta_row["id"], empresa))
                else:
                    conn.execute("""
                        UPDATE retorno_alertas
                        SET status = 'AGENDADO', atualizado_em = datetime('now')
                        WHERE id = ? AND empresa = ?
                    """, (alerta_row["id"], empresa))
            else:
                conn.execute("""
                    INSERT INTO retorno_alertas (
                        cliente_id, profissional_id, servico_texto, data_retorno,
                        observacao, status, empresa
                    ) VALUES (?, ?, ?, COALESCE(?, date('now')), ?, 'AGENDADO', ?)
                """, (
                    ag["cliente_id"],
                    ag["profissional_id"],
                    ag["servicos"],
                    data_retorno,
                    "Cliente reagendado na agenda.",
                    empresa,
                ))
        conn.commit()

    return {"status": "ok"}











# =========================
# EDITAR SERVIÇO
# =========================
@app.route("/servicos/editar/<int:id>", methods=["GET", "POST"])
@login_required
@permissao_required("pode_servicos")
def editar_servico(id):
    empresa = session["empresa"]
    garantir_tabela_servico_categorias()
    garantir_coluna_categoria_servico()
    garantir_colunas_comissao_servico()

    with conectar() as conn:
        servico = conn.execute("""
            SELECT * FROM servicos
            WHERE id = ? AND empresa = ?
        """, (id, empresa)).fetchone()
        categorias = conn.execute("""
            SELECT id, nome
            FROM servico_categorias
            WHERE empresa = ?
            ORDER BY nome
        """, (empresa,)).fetchall()

    if not servico:
        return redirect(url_for("servicos_meus"))

    if request.method == "POST":
        nome = request.form["nome"]
        valor_bruto = (request.form.get("valor") or "").strip()
        valor_limpo = re.sub(r"[^0-9,\.]", "", valor_bruto)
        if "," in valor_limpo:
            valor_limpo = valor_limpo.replace(".", "").replace(",", ".")
        try:
            valor = float(valor_limpo)
        except Exception:
            flash("Valor invalido. Use um formato como 49,90.", "erro")
            return redirect(url_for("editar_servico", id=id))
        duracao = request.form["duracao"]
        comissao_tipo = (request.form.get("comissao_tipo") or "").strip().upper()
        comissao_valor_bruto = (request.form.get("comissao_valor") or "").strip()
        comissao_valor = None
        if comissao_tipo or comissao_valor_bruto:
            if comissao_tipo not in ("PERCENTUAL", "VALOR"):
                flash("Tipo de comissÃ£o invÃ¡lido.", "erro")
                return redirect(url_for("editar_servico", id=id))
            valor_limpo = re.sub(r"[^0-9,\.]", "", comissao_valor_bruto)
            if "," in valor_limpo:
                valor_limpo = valor_limpo.replace(".", "").replace(",", ".")
            try:
                comissao_valor = float(valor_limpo)
            except Exception:
                flash("Valor de comissÃ£o invÃ¡lido.", "erro")
                return redirect(url_for("editar_servico", id=id))
            if comissao_valor < 0:
                flash("Valor de comissÃ£o invÃ¡lido.", "erro")
                return redirect(url_for("editar_servico", id=id))
            if comissao_tipo == "PERCENTUAL" and comissao_valor > 100:
                flash("ComissÃ£o percentual deve ser entre 0 e 100.", "erro")
                return redirect(url_for("editar_servico", id=id))
        categoria_raw = (request.form.get("categoria_id") or "").strip()
        categoria_id = int(categoria_raw) if categoria_raw.isdigit() else None

        with conectar() as conn:
            if categoria_id is not None:
                categoria_ok = conn.execute("""
                    SELECT 1
                    FROM servico_categorias
                    WHERE id = ? AND empresa = ?
                """, (categoria_id, empresa)).fetchone()
                if not categoria_ok:
                    categoria_id = None
            conn.execute("""
                UPDATE servicos
                SET nome = ?, valor = ?, duracao = ?, categoria_id = ?,
                    comissao_tipo = ?, comissao_valor = ?
                WHERE id = ? AND empresa = ?
            """, (nome, valor, duracao, categoria_id, comissao_tipo or None, comissao_valor, id, empresa))
            conn.commit()

        return redirect(url_for("servicos_meus"))

    return render_template("editar_servico.html", servico=servico, categorias=categorias)


# =========================
# EXCLUIR SERVIÇO
# =========================
@app.route("/servicos/excluir/<int:id>", methods=["POST"])
@login_required
@permissao_required("pode_servicos")
def excluir_servico(id):
    empresa = session["empresa"]

    with conectar() as conn:
        conn.execute("""
            DELETE FROM servicos
            WHERE id = ? AND empresa = ?
        """, (id, empresa))
        conn.commit()

    return redirect(url_for("servicos_meus"))






# =========================
#API de agendamentos#
# =========================
@app.route("/api/agendamentos")
@login_required
def api_agendamentos():
    empresa = session["empresa"]

    with conectar() as conn:
        ags = conn.execute("""
            SELECT a.data, a.hora_inicio, c.nome, GROUP_CONCAT(s.nome, ' + ') AS servicos
            FROM agendamentos a
            JOIN clientes c ON c.id = a.cliente_id
            LEFT JOIN agendamento_servicos ags
              ON ags.agendamento_id = a.id
              AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            WHERE a.empresa = ?
            GROUP BY a.id
        """, (empresa,)).fetchall()

    return {"agendamentos": [dict(a) for a in ags]}


# =========================E
#API CLIENTES
# =========================
@app.route("/api/clientes")
@login_required
def api_clientes():
    empresa = session["empresa"]
    garantir_colunas_clientes_extra()
    garantir_coluna_foto_cliente()
    q = (request.args.get("q", "") or "").strip()
    like = f"%{q}%"
    try:
        limite = int((request.args.get("limit") or "200").strip())
    except Exception:
        limite = 200
    limite = max(1, min(limite, 5000))

    with conectar() as conn:
        clientes = conn.execute("""
            SELECT id, nome, telefone, data_nascimento, endereco, foto
            FROM clientes
            WHERE empresa = ?
            AND ativo = 1
            AND (nome LIKE ? OR telefone LIKE ?)
            ORDER BY nome
            LIMIT ?
        """, (empresa, like, like, limite)).fetchall()

    return {"clientes": [dict(c) for c in clientes]}


@app.route("/api/clientes/<int:cliente_id>")
@login_required
def api_cliente_por_id(cliente_id):
    empresa = session["empresa"]
    garantir_colunas_clientes_extra()
    garantir_coluna_foto_cliente()
    with conectar() as conn:
        cliente = conn.execute("""
            SELECT id, nome, telefone, data_nascimento, endereco, foto
            FROM clientes
            WHERE id = ? AND empresa = ? AND ativo = 1
        """, (cliente_id, empresa)).fetchone()

    if not cliente:
        return {"erro": "Cliente não encontrado"}, 404

    return {"cliente": dict(cliente)}


@app.route("/api/clientes/novo", methods=["POST"])
@login_required
def api_clientes_novo():
    empresa = session["empresa"]
    data = request.get_json() or {}

    nome = (data.get("nome") or "").strip()
    telefone = (data.get("telefone") or "").strip()
    data_nascimento = (data.get("data_nascimento") or "").strip() or None
    endereco = (data.get("endereco") or "").strip() or None

    if not nome or not telefone:
        return {"erro": "Nome e telefone são obrigatórios"}, 400
    if nome != remover_acentos(nome):
        return {"erro": "Nome do cliente não pode conter acentos. Exemplo: use JOAO em vez de JOÃO."}, 400

    try:
        with conectar() as conn:
            cursor = conn.execute("""
                INSERT INTO clientes (nome, telefone, data_nascimento, endereco, email, criado_em, empresa)
                VALUES (?, ?, ?, ?, ?, datetime('now'), ?)
            """, (nome, telefone, data_nascimento, endereco, None, empresa))
            conn.commit()
            cliente_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        return {"erro": "Não foi possível cadastrar o cliente"}, 400

    return {
        "ok": True,
        "cliente": {
            "id": cliente_id,
            "nome": nome,
            "telefone": telefone,
            "data_nascimento": data_nascimento,
            "endereco": endereco,
            "foto": None
        }
    }

#API SERVICOS

@app.route("/api/servicos")
@login_required
def api_servicos():
    empresa = session["empresa"]
    garantir_tabela_servico_categorias()
    garantir_coluna_categoria_servico()

    with conectar() as conn:
        servicos = conn.execute("""
            SELECT s.id, s.nome, s.valor, s.duracao, c.nome AS categoria
            FROM servicos s
            LEFT JOIN servico_categorias c
              ON c.id = s.categoria_id AND c.empresa = s.empresa
            WHERE s.empresa = ?
        """, (empresa,)).fetchall()

    return {
        "servicos": [
            {
                "id": s["id"],
                "nome": s["nome"],
                "valor": s["valor"],
                "duracao": s["duracao"],
                "categoria": s["categoria"]
            } for s in servicos
        ]
    }


@app.route("/api/despesas")
@login_required
def api_despesas():
    empresa = session["empresa"]
    inicio = request.args.get("inicio")
    fim = request.args.get("fim")

    filtros = ""
    params = [empresa]
    if inicio and fim:
        filtros = " AND data BETWEEN ? AND ?"
        params += [inicio, fim]

    with conectar() as conn:
        rows = conn.execute(f"""
            SELECT *
            FROM despesas
            WHERE empresa = ? {filtros}
            ORDER BY data DESC, id DESC
        """, params).fetchall()

    return {"despesas": [dict(r) for r in rows]}


@app.route("/api/despesas", methods=["POST"])
@login_required
def criar_despesa():
    empresa = session["empresa"]
    data = request.get_json()

    with conectar() as conn:
        conn.execute("""
            INSERT INTO despesas (descricao, categoria, valor, forma_pagamento, data, empresa)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            data.get("descricao", ""),
            data.get("categoria", ""),
            data["valor"],
            data.get("forma_pagamento", ""),
            data["data"],
            empresa
        ))
        conn.commit()

    return {"ok": True}


@app.route("/api/despesas/<int:id>", methods=["DELETE"])
@login_required
def excluir_despesa(id):
    empresa = session["empresa"]
    with conectar() as conn:
        conn.execute("""
            DELETE FROM despesas
            WHERE id = ? AND empresa = ?
        """, (id, empresa))
        conn.commit()

    return {"ok": True}


@app.route("/api/despesas/<int:id>", methods=["PUT"])
@login_required
def editar_despesa(id):
    empresa = session["empresa"]
    data = request.get_json() or {}
    with conectar() as conn:
        conn.execute("""
            UPDATE despesas
            SET descricao = ?, categoria = ?, valor = ?, forma_pagamento = ?, data = ?
            WHERE id = ? AND empresa = ?
        """, (
            data.get("descricao", ""),
            data.get("categoria", ""),
            data.get("valor", 0),
            data.get("forma_pagamento", ""),
            data.get("data", ""),
            id,
            empresa
        ))
        conn.commit()

    return {"ok": True}


@app.route("/agenda/novo", methods=["POST"])
@login_required
def novo_agendamento():
    empresa = session["empresa"]
    data = request.get_json()

    data_ag = data["data"]
    intervalo_agenda = obter_intervalo_agenda_empresa(empresa)
    hora_inicio = ajustar_hora_inicio_para_intervalo(data["hora_inicio"], intervalo_agenda)
    servico_ids = data.get("servico_ids") or []
    if not servico_ids and data.get("servico_id"):
        servico_ids = [data.get("servico_id")]

    if not servico_ids:
        return {"erro": "Serviço é obrigatório"}, 400

    dia_semana = int(
        sqlite3.connect(":memory:")
        .execute("SELECT strftime('%w', ?)", (data_ag,))
        .fetchone()[0]
    )

    horarios, intervalos = obter_horarios_empresa(empresa)

    horario_dia = next((h for h in horarios if h["dia_semana"] == dia_semana), None)

    if not horario_dia or horario_dia["fechado"]:
        return {"erro": "Dia fechado"}, 400

    if not (horario_dia["hora_inicio"] <= hora_inicio < horario_dia["hora_fim"]):
        return {"erro": "Fora do horário de atendimento"}, 400

    with conectar() as conn:
        placeholders = ",".join(["?"] * len(servico_ids))
        servicos = conn.execute(f"""
            SELECT id, valor, duracao
            FROM servicos
            WHERE empresa = ? AND id IN ({placeholders})
        """, [empresa, *servico_ids]).fetchall()

        if len(servicos) != len(servico_ids):
            return {"erro": "Serviço inválido"}, 400

        total_duracao = sum(int(s["duracao"]) for s in servicos)
        hora_fim = calcular_hora_fim(hora_inicio, total_duracao)

        if hora_fim > horario_dia["hora_fim"]:
            return {"erro": "Fora do horário de atendimento"}, 400

        for i in intervalos:
            if i["dia_semana"] == dia_semana:
                if i["inicio"] < hora_fim and hora_inicio < i["fim"]:
                    return {"erro": "Horário em intervalo"}, 400

        cursor = conn.execute("""
            INSERT INTO agendamentos
            (cliente_id, servico_id, profissional_id, data, hora_inicio, hora_fim, status, empresa)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["cliente_id"],
            servico_ids[0],
            data["profissional_id"],
            data_ag,
            hora_inicio,
            hora_fim,
            data.get("status", "AGENDADO"),
            empresa
        ))

        agendamento_id = cursor.lastrowid
        for servico_id in servico_ids:
            conn.execute("""
                INSERT OR IGNORE INTO agendamento_servicos
                (agendamento_id, servico_id, empresa)
                VALUES (?, ?, ?)
            """, (agendamento_id, servico_id, empresa))

        status_norm = (data.get("status", "AGENDADO") or "").strip().upper()
        if ("AGEND" in status_norm) or ("ESPERA" in status_norm) or ("CONFIRM" in status_norm):
            conn.execute("""
                DELETE FROM crm_excluidos
                WHERE cliente_id = ? AND empresa = ?
            """, (data["cliente_id"], empresa))
            servico_texto = ""
            if servico_ids:
                placeholders = ",".join(["?"] * len(servico_ids))
                servico_texto = conn.execute(
                    f"SELECT COALESCE(GROUP_CONCAT(nome, ' + '), '') FROM servicos WHERE id IN ({placeholders}) AND empresa = ?",
                    (*servico_ids, empresa)
                ).fetchone()[0]
            data_retorno = data_ag or None
            alerta_row = conn.execute("""
                SELECT id
                FROM retorno_alertas
                WHERE cliente_id = ?
                  AND empresa = ?
                  AND UPPER(COALESCE(status, '')) <> 'ARQUIVADO'
                ORDER BY data_retorno DESC, id DESC
                LIMIT 1
            """, (data["cliente_id"], empresa)).fetchone()
            if alerta_row:
                if data_retorno:
                    conn.execute("""
                        UPDATE retorno_alertas
                        SET status = 'AGENDADO', data_retorno = ?, atualizado_em = datetime('now')
                        WHERE id = ? AND empresa = ?
                    """, (data_retorno, alerta_row["id"], empresa))
                else:
                    conn.execute("""
                        UPDATE retorno_alertas
                        SET status = 'AGENDADO', atualizado_em = datetime('now')
                        WHERE id = ? AND empresa = ?
                    """, (alerta_row["id"], empresa))
            else:
                conn.execute("""
                    INSERT INTO retorno_alertas (
                        cliente_id, profissional_id, servico_texto, data_retorno,
                        observacao, status, empresa
                    ) VALUES (?, ?, ?, COALESCE(?, date('now')), ?, 'AGENDADO', ?)
                """, (
                    data["cliente_id"],
                    data["profissional_id"],
                    servico_texto,
                    data_retorno,
                    "Cliente agendado na agenda.",
                    empresa,
                ))
        conn.commit()

    return {"status": "ok", "hora_inicio": hora_inicio}



@app.route("/api/checkout/agendamentos")
@login_required
@permissao_pagina_required("checkout")
def checkout_agendamentos():
    empresa = session["empresa"]

    with conectar() as conn:
        rows = conn.execute("""
            SELECT 
                a.id,
                a.data,
                a.hora_inicio,
                c.nome AS cliente,
                GROUP_CONCAT(s.nome, ' + ') AS servico,
                COALESCE(SUM(s.valor), 0) AS valor
            FROM agendamentos a
            JOIN clientes c ON c.id = a.cliente_id
            LEFT JOIN agendamento_servicos ags
              ON ags.agendamento_id = a.id
              AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            WHERE a.status = 'ATENDIDO'
            AND a.empresa = ?
            AND a.id NOT IN (
                SELECT agendamento_id FROM checkout WHERE empresa = ?
            )
            GROUP BY a.id
            ORDER BY a.data DESC
        """, (empresa, empresa)).fetchall()

    return {"agendamentos": [dict(r) for r in rows]}


@app.route("/api/checkout/finalizar", methods=["POST"])
@login_required
@permissao_pagina_required("checkout")
def finalizar_checkout():
    empresa = session["empresa"]
    data = request.get_json()

    with conectar() as conn:
        agendamento_id = data["agendamento_id"]
        ag = conn.execute("""
            SELECT a.status, a.cliente_id, a.data, a.profissional_id,
                   COALESCE(GROUP_CONCAT(s.nome, ' + '), '') AS servicos
            FROM agendamentos a
            LEFT JOIN agendamento_servicos ags
              ON ags.agendamento_id = a.id
              AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            WHERE a.id = ? AND a.empresa = ?
            GROUP BY a.id
        """, (agendamento_id, empresa)).fetchone()

        forma_pagamento = data["forma_pagamento"].strip().upper()
        parcelas = 1
        if forma_pagamento == "CARTAO":
            try:
                parcelas = int(data.get("parcelas", 1))
            except Exception:
                return {"erro": "Informe um numero de parcelas valido para pagamento no cartao."}, 400
            if parcelas < 1 or parcelas > 12:
                return {"erro": "Parcelas devem estar entre 1 e 12 para pagamento no cartao."}, 400

        conn.execute("""
            INSERT INTO checkout
            (agendamento_id, valor, forma_pagamento, parcelas, observacao, data_pagamento, empresa)
            VALUES (?, ?, ?, ?, ?, datetime('now'), ?)
        """, (
            agendamento_id,
            data["valor"],
            forma_pagamento,
            parcelas,
            data.get("observacao", ""),
            empresa
        ))

        conn.execute("""
            UPDATE agendamentos
            SET status = 'ATENDIDO'
            WHERE id = ? AND empresa = ?
        """, (agendamento_id, empresa))

        cliente_row = conn.execute("""
            SELECT cliente_id FROM agendamentos
            WHERE id = ? AND empresa = ?
        """, (agendamento_id, empresa)).fetchone()
        if cliente_row:
            conn.execute("""
                DELETE FROM crm_excluidos
                WHERE cliente_id = ? AND empresa = ?
            """, (cliente_row["cliente_id"], empresa))

        if ag and (ag["status"] or "") != "ATENDIDO":
            data_retorno = None
            if ag["data"]:
                data_retorno = conn.execute("SELECT date(?, '+6 day')", (ag["data"],)).fetchone()[0]
            if data_retorno:
                conn.execute("""
                    INSERT INTO retorno_alertas (
                        cliente_id, profissional_id, servico_texto, data_retorno,
                        observacao, status, empresa
                    ) VALUES (?, ?, ?, ?, ?, 'AGUARDANDO', ?)
                """, (
                    ag["cliente_id"],
                    ag["profissional_id"],
                    ag["servicos"],
                    data_retorno,
                    "Alerta automatico 6 dias apos atendimento.",
                    empresa,
                ))

        conn.commit()

    return {"status": "ok"}


@app.route("/agenda/excluir/<int:id>", methods=["DELETE"])
@login_required
def excluir_agendamento(id):
    empresa = session["empresa"]

    with conectar() as conn:
        conn.execute("""
            DELETE FROM agendamento_servicos
            WHERE agendamento_id = ? AND empresa = ?
        """, (id, empresa))
        conn.execute("""
            DELETE FROM agendamentos
            WHERE id = ? AND empresa = ?
        """, (id, empresa))
        conn.commit()

    return {"status": "excluido"}

@app.route("/agenda/editar/<int:id>", methods=["PUT"])
@login_required
def editar_agendamento(id):
    empresa = session["empresa"]
    data = request.get_json() or {}
    cliente_id = data.get("cliente_id")
    profissional_id = data.get("profissional_id")
    data_ag = data.get("data")
    hora_inicio = data.get("hora_inicio")
    servico_ids = data.get("servico_ids") or []
    if not servico_ids and data.get("servico_id"):
        servico_ids = [data.get("servico_id")]
    status = data.get("status") or "AGENDADO"

    if not cliente_id:
        return {"erro": "Cliente \u00e9 obrigat\u00f3rio."}, 400
    if not profissional_id:
        return {"erro": "Profissional \u00e9 obrigat\u00f3rio."}, 400
    if not data_ag or not hora_inicio:
        return {"erro": "Data e hor\u00e1rio s\u00e3o obrigat\u00f3rios."}, 400

    with conectar() as conn:
        ag_atual = conn.execute("""
            SELECT id, status, cliente_id, profissional_id, data
            FROM agendamentos
            WHERE id = ? AND empresa = ?
        """, (id, empresa)).fetchone()
        if not ag_atual:
            return {"erro": "Agendamento n\u00e3o encontrado."}, 404

        cliente_row = conn.execute("""
            SELECT id FROM clientes WHERE id = ? AND empresa = ?
        """, (cliente_id, empresa)).fetchone()
        if not cliente_row:
            return {"erro": "Cliente inv\u00e1lido."}, 400

        ok, erro, detalhes = _validar_agendamento_edicao(
            conn,
            empresa,
            data_ag,
            hora_inicio,
            servico_ids,
            profissional_id,
            agendamento_id=id
        )
        if not ok:
            return {"erro": erro}, 400

        hora_inicio_ajustada = detalhes["hora_inicio"]
        hora_fim_ajustada = detalhes["hora_fim"]
        servicos = detalhes["servicos"]
        servico_ids = _normalizar_lista_ids(servico_ids)

        conn.execute("""
            UPDATE agendamentos
            SET cliente_id = ?, servico_id = ?, profissional_id = ?, data = ?,
                hora_inicio = ?, hora_fim = ?, status = ?
            WHERE id = ? AND empresa = ?
        """, (
            cliente_id,
            servico_ids[0],
            profissional_id,
            data_ag,
            hora_inicio_ajustada,
            hora_fim_ajustada,
            status,
            id,
            empresa
        ))

        conn.execute("""
            DELETE FROM agendamento_servicos
            WHERE agendamento_id = ? AND empresa = ?
        """, (id, empresa))

        for servico_id in servico_ids:
            conn.execute("""
                INSERT OR IGNORE INTO agendamento_servicos
                (agendamento_id, servico_id, empresa)
                VALUES (?, ?, ?)
            """, (id, servico_id, empresa))

        status_norm = (status or "").strip().upper()
        servicos_txt = " + ".join([s["nome"] for s in servicos]) if servicos else ""

        if status_norm == "ATENDIDO" and (ag_atual["status"] or "") != "ATENDIDO":
            conn.execute("""
                DELETE FROM crm_excluidos
                WHERE cliente_id = ? AND empresa = ?
            """, (cliente_id, empresa))
            data_retorno = None
            if data_ag:
                data_retorno = conn.execute("SELECT date(?, '+6 day')", (data_ag,)).fetchone()[0]
            if data_retorno:
                conn.execute("""
                    INSERT INTO retorno_alertas (
                        cliente_id, profissional_id, servico_texto, data_retorno,
                        observacao, status, empresa
                    ) VALUES (?, ?, ?, ?, ?, 'AGUARDANDO', ?)
                """, (
                    cliente_id,
                    profissional_id,
                    servicos_txt,
                    data_retorno,
                    "Alerta automatico 6 dias apos atendimento.",
                    empresa,
                ))
        elif status_norm == "FALTOU" and (ag_atual["status"] or "") != "FALTOU":
            conn.execute("""
                DELETE FROM crm_excluidos
                WHERE cliente_id = ? AND empresa = ?
            """, (cliente_id, empresa))
            cursor = conn.execute("""
                UPDATE retorno_alertas
                SET status = 'FALTOU',
                    data_retorno = date('now'),
                    atualizado_em = datetime('now')
                WHERE cliente_id = ?
                  AND empresa = ?
                  AND UPPER(COALESCE(status, '')) <> 'ARQUIVADO'
            """, (cliente_id, empresa))
            if cursor.rowcount == 0:
                conn.execute("""
                    INSERT INTO retorno_alertas (
                        cliente_id, profissional_id, servico_texto, data_retorno,
                        observacao, status, empresa
                    ) VALUES (?, ?, ?, date('now'), ?, 'FALTOU', ?)
                """, (
                    cliente_id,
                    profissional_id,
                    servicos_txt,
                    "Cliente faltou ao agendamento.",
                    empresa,
                ))
        elif ("AGEND" in status_norm) or ("ESPERA" in status_norm) or ("CONFIRM" in status_norm):
            conn.execute("""
                DELETE FROM crm_excluidos
                WHERE cliente_id = ? AND empresa = ?
            """, (cliente_id, empresa))
            data_retorno = data_ag or None
            alerta_row = conn.execute("""
                SELECT id
                FROM retorno_alertas
                WHERE cliente_id = ?
                  AND empresa = ?
                  AND UPPER(COALESCE(status, '')) <> 'ARQUIVADO'
                ORDER BY data_retorno DESC, id DESC
                LIMIT 1
            """, (cliente_id, empresa)).fetchone()
            if alerta_row:
                if data_retorno:
                    conn.execute("""
                        UPDATE retorno_alertas
                        SET status = 'AGENDADO', data_retorno = ?, atualizado_em = datetime('now')
                        WHERE id = ? AND empresa = ?
                    """, (data_retorno, alerta_row["id"], empresa))
                else:
                    conn.execute("""
                        UPDATE retorno_alertas
                        SET status = 'AGENDADO', atualizado_em = datetime('now')
                        WHERE id = ? AND empresa = ?
                    """, (alerta_row["id"], empresa))
            else:
                conn.execute("""
                    INSERT INTO retorno_alertas (
                        cliente_id, profissional_id, servico_texto, data_retorno,
                        observacao, status, empresa
                    ) VALUES (?, ?, ?, COALESCE(?, date('now')), ?, 'AGENDADO', ?)
                """, (
                    cliente_id,
                    profissional_id,
                    servicos_txt,
                    data_retorno,
                    "Cliente reagendado na agenda.",
                    empresa,
                ))

        conn.commit()

    return {
        "status": "ok",
        "hora_inicio": hora_inicio_ajustada,
        "hora_fim": hora_fim_ajustada
    }


@app.route("/api/agenda/validar", methods=["POST"])
@login_required
def validar_agendamento_api():
    empresa = session["empresa"]
    data = request.get_json() or {}
    agendamento_id = data.get("agendamento_id")
    profissional_id = data.get("profissional_id")
    data_ag = data.get("data")
    hora_inicio = data.get("hora_inicio")
    servico_ids = data.get("servico_ids") or []
    if not servico_ids and data.get("servico_id"):
        servico_ids = [data.get("servico_id")]

    if not profissional_id:
        return {"erro": "Profissional \u00e9 obrigat\u00f3rio."}, 400
    if not data_ag or not hora_inicio:
        return {"erro": "Data e hor\u00e1rio s\u00e3o obrigat\u00f3rios."}, 400

    with conectar() as conn:
        ok, erro, detalhes = _validar_agendamento_edicao(
            conn,
            empresa,
            data_ag,
            hora_inicio,
            servico_ids,
            profissional_id,
            agendamento_id=agendamento_id
        )
        if not ok:
            return {"erro": erro}, 400

    return {
        "ok": True,
        "hora_inicio": detalhes["hora_inicio"],
        "hora_fim": detalhes["hora_fim"],
        "duracao_total": detalhes["duracao_total"]
    }


@app.route("/agenda/mover/<int:id>", methods=["PUT"])
@login_required
def mover_agendamento(id):
    empresa = session["empresa"]
    data = request.get_json()
    intervalo_agenda = obter_intervalo_agenda_empresa(empresa)

    hora_inicio_original = data["hora_inicio"]
    hora_fim_original = data["hora_fim"]
    duracao = max(1, _hora_para_minutos(hora_fim_original) - _hora_para_minutos(hora_inicio_original))
    hora_inicio_ajustada = ajustar_hora_inicio_para_intervalo(hora_inicio_original, intervalo_agenda)
    hora_fim_ajustada = _minutos_para_hora(_hora_para_minutos(hora_inicio_ajustada) + duracao)

    with conectar() as conn:
        conn.execute("""
            UPDATE agendamentos
            SET data = ?, hora_inicio = ?, hora_fim = ?
            WHERE id = ? AND empresa = ?
        """, (
            data["data"],
            hora_inicio_ajustada,
            hora_fim_ajustada,
            id,
            empresa
        ))
        conn.commit()

    return {"status": "ok"}



@app.route("/api/profissionais", methods=["GET", "POST"])
@login_required
def api_profissionais():
    empresa = session["empresa"]

    if request.method == "POST":
        foto = None
        if request.is_json:
            data = request.get_json(silent=True) or {}
            nome = (data.get("nome") or "").strip()
            funcao = (data.get("funcao") or "").strip()
        else:
            nome = (request.form.get("nome") or "").strip()
            funcao = (request.form.get("funcao") or "").strip()

        if not nome:
            return {"erro": "Informe o nome do profissional."}, 400
        if not request.is_json:
            arquivo = request.files.get("foto")
            if arquivo and arquivo.filename:
                if not arquivo_imagem_valido(arquivo):
                    return {"erro": "Formato de foto invalido. Use PNG, JPG, JPEG, WEBP ou GIF."}, 400
                ext = os.path.splitext(secure_filename(arquivo.filename))[1].lower()
                nome_arquivo = f"{secure_filename(empresa)}_{secure_filename(nome)}_{int(time.time())}{ext}"
                caminho = os.path.join(PROFISSIONAIS_UPLOAD_FOLDER, nome_arquivo)
                arquivo.save(caminho)
                foto = nome_arquivo

        funcao = funcao or None

        if not usuario_sessao_eh_proprietario():
            if not sessao_admin_ativa():
                permissoes = obter_permissoes_usuario(session.get("usuario_id"))
                if not permissoes.get("profissionais"):
                    return {"erro": "Acesso negado."}, 403

        with conectar() as conn:
            existente = conn.execute("""
                SELECT id
                FROM profissionais
                WHERE empresa = ? AND lower(nome) = lower(?)
                LIMIT 1
            """, (empresa, nome)).fetchone()
            if existente:
                return {"erro": "Profissional já cadastrado."}, 409

            cursor = conn.execute("""
                INSERT INTO profissionais (nome, funcao, foto, empresa)
                VALUES (?, ?, ?, ?)
            """, (nome, funcao, foto, empresa))
            prof_id = cursor.lastrowid
            row = conn.execute("""
                SELECT id, nome, funcao, foto
                FROM profissionais
                WHERE id = ? AND empresa = ?
            """, (prof_id, empresa)).fetchone()
            conn.commit()

        return {"profissional": dict(row)}, 201

    with conectar() as conn:
        profs = conn.execute("""
            SELECT id, nome, foto
            FROM profissionais
            WHERE empresa = ?
            ORDER BY nome
        """, (empresa,)).fetchall()

    return {"profissionais": [dict(p) for p in profs]}


@app.route("/api/profissionais/<int:id>/resumo-semana")
@login_required
def api_profissional_resumo_semana(id):
    empresa = session["empresa"]
    hoje = date.today()
    inicio = hoje - timedelta(days=hoje.weekday())
    fim = inicio + timedelta(days=6)

    with conectar() as conn:
        prof = conn.execute("""
            SELECT id, nome, funcao, foto
            FROM profissionais
            WHERE id = ? AND empresa = ?
        """, (id, empresa)).fetchone()

        if not prof:
            return {"erro": "Profissional n\u00e3o encontrado"}, 404

        rows = conn.execute("""
            SELECT status, COUNT(*) AS total
            FROM agendamentos
            WHERE profissional_id = ?
              AND empresa = ?
              AND data BETWEEN ? AND ?
            GROUP BY status
        """, (
            id,
            empresa,
            inicio.strftime("%Y-%m-%d"),
            fim.strftime("%Y-%m-%d")
        )).fetchall()

    mapa = {r["status"]: r["total"] for r in rows}
    total = sum(mapa.values())

    return {
        "profissional": dict(prof),
        "totais": {
            "agendamentos": total,
            "confirmados": mapa.get("CONFIRMADO", 0),
            "em_espera": mapa.get("EM ESPERA", 0),
            "atendidos": mapa.get("ATENDIDO", 0),
            "faltantes": mapa.get("FALTOU", 0)
        },
        "periodo": {
            "inicio": inicio.strftime("%Y-%m-%d"),
            "fim": fim.strftime("%Y-%m-%d")
        }
    }


@app.route("/api/profissionais/<int:id>/clientes-semana")
@login_required
def api_profissional_clientes_semana(id):
    empresa = session["empresa"]
    tipo = (request.args.get("tipo") or "agendamentos").strip().lower()
    hoje = date.today()
    inicio = hoje - timedelta(days=hoje.weekday())
    fim = inicio + timedelta(days=6)

    filtros_tipo = {
        "agendamentos": "",
        "confirmados": "AND a.status = 'CONFIRMADO'",
        "em_espera": "AND a.status = 'EM ESPERA'",
        "atendidos": "AND a.status = 'ATENDIDO'",
        "faltantes": "AND a.status = 'FALTOU'",
    }
    if tipo not in filtros_tipo:
        return {"erro": "Tipo invalido."}, 400

    with conectar() as conn:
        prof = conn.execute("""
            SELECT id, nome
            FROM profissionais
            WHERE id = ? AND empresa = ?
        """, (id, empresa)).fetchone()
        if not prof:
            return {"erro": "Profissional n\u00e3o encontrado"}, 404

        rows = conn.execute(f"""
            SELECT
                a.id,
                a.data,
                a.hora_inicio,
                a.status,
                c.nome AS cliente
            FROM agendamentos a
            JOIN clientes c ON c.id = a.cliente_id
            WHERE a.profissional_id = ?
              AND a.empresa = ?
              AND a.data BETWEEN ? AND ?
              {filtros_tipo[tipo]}
            ORDER BY a.data, a.hora_inicio
        """, (
            id,
            empresa,
            inicio.strftime("%Y-%m-%d"),
            fim.strftime("%Y-%m-%d")
        )).fetchall()

    return {
        "profissional": {"id": prof["id"], "nome": prof["nome"]},
        "tipo": tipo,
        "periodo": {
            "inicio": inicio.strftime("%Y-%m-%d"),
            "fim": fim.strftime("%Y-%m-%d")
        },
        "clientes": [dict(r) for r in rows]
    }


@app.route("/api/comissoes")
@login_required
@permissao_required("pode_comissoes")
def api_comissoes():
    empresa = session["empresa"]

    with conectar() as conn:
        rows = conn.execute("""
            SELECT
                c.id,
                c.profissional_id,
                c.servico_id,
                c.tipo,
                c.valor,
                p.nome AS profissional,
                s.nome AS servico,
                s.valor AS valor_servico
            FROM comissoes c
            JOIN profissionais p ON p.id = c.profissional_id
            JOIN servicos s ON s.id = c.servico_id
            WHERE c.empresa = ?
            ORDER BY p.nome, s.nome
        """, (empresa,)).fetchall()

    return {"comissoes": [dict(r) for r in rows]}


@app.route("/api/comissoes", methods=["POST"])
@login_required
@permissao_required("pode_comissoes")
def salvar_comissao():
    empresa = session["empresa"]
    data = request.get_json()

    profissional_id = data.get("profissional_id")
    servico_id = data.get("servico_id")
    tipo = (data.get("tipo") or "").upper()
    valor = data.get("valor")

    if not profissional_id or not servico_id:
        return {"erro": "Profissional e servi\u00e7o s\u00e3o obrigat\u00f3rios"}, 400

    if tipo not in ("PERCENTUAL", "VALOR"):
        return {"erro": "Tipo inv\u00e1lido"}, 400

    try:
        valor = float(str(valor).replace(",", "."))
    except Exception:
        return {"erro": "Valor inv\u00e1lido"}, 400

    with conectar() as conn:
        conn.execute("""
            INSERT INTO comissoes
            (profissional_id, servico_id, tipo, valor, empresa)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(profissional_id, servico_id, empresa)
            DO UPDATE SET
                tipo = excluded.tipo,
                valor = excluded.valor
        """, (profissional_id, servico_id, tipo, valor, empresa))
        conn.commit()

    return {"ok": True}


@app.route("/api/comissoes/<int:id>", methods=["DELETE"])
@login_required
@permissao_required("pode_comissoes")
def excluir_comissao(id):
    empresa = session["empresa"]
    with conectar() as conn:
        conn.execute("""
            DELETE FROM comissoes
            WHERE id = ? AND empresa = ?
        """, (id, empresa))
        conn.commit()

    return {"ok": True}






@app.route("/api/agenda/horario-dia")
@login_required
def horario_dia():
    empresa = session["empresa"]
    data = request.args.get("data")  # YYYY-MM-DD
    intervalo_agenda = obter_intervalo_agenda_empresa(empresa)

    dia_semana = int(
        sqlite3.connect(":memory:")
        .execute("SELECT strftime('%w', ?)", (data,))
        .fetchone()[0]
    )

    with conectar() as conn:
        horario = conn.execute("""
            SELECT hora_inicio, hora_fim, fechado
            FROM horarios_funcionamento
            WHERE empresa = ? AND dia_semana = ?
        """, (empresa, dia_semana)).fetchone()

        intervalos = conn.execute("""
            SELECT inicio, fim
            FROM horarios_intervalos
            WHERE empresa = ? AND dia_semana = ?
        """, (empresa, dia_semana)).fetchall()

    if not horario or horario["fechado"]:
        return {"fechado": True, "intervalo_agenda": intervalo_agenda}

    return {
        "fechado": False,
        "inicio": horario["hora_inicio"],
        "fim": horario["hora_fim"],
        "intervalos": [dict(i) for i in intervalos],
        "intervalo_agenda": intervalo_agenda
    }






@app.route("/api/relatorios/resumo")
@login_required
def relatorio_resumo():
    empresa = session["empresa"]
    status = request.args.get("status")
    pagamento = request.args.get("pagamento")
    inicio = request.args.get("inicio")
    fim = request.args.get("fim")
    profissional_id = request.args.get("profissional_id")

    filtros_ag = ""
    filtros_ch = ""
    filtros_dp = ""
    filtros_com = ""

    params_ag = [empresa]
    params_ch = [empresa]
    params_dp = [empresa]
    params_com = [empresa]

    # STATUS
    if status:
        lista = status.split(",")
        filtros_ag += f" AND a.status IN ({','.join(['?']*len(lista))})"
        params_ag += lista
        filtros_com += f" AND a.status IN ({','.join(['?']*len(lista))})"
        params_com += lista

    # DATA
    if inicio and fim:
        filtros_ag += " AND a.data BETWEEN ? AND ?"
        params_ag += [inicio, fim]
        filtros_ch += " AND data_pagamento BETWEEN ? AND ?"
        params_ch += [inicio, fim]
        filtros_dp += " AND data BETWEEN ? AND ?"
        params_dp += [inicio, fim]
        filtros_com += " AND a.data BETWEEN ? AND ?"
        params_com += [inicio, fim]

    # PAGAMENTO
    # "CARTAO_TODOS" no relatorio agrega credito + debito.
    if pagamento:
        lista = []
        for item in pagamento.split(","):
            valor = (item or "").strip().upper()
            if not valor:
                continue
            if valor == "CARTAO_TODOS":
                lista.extend(["CARTAO", "CARTAO_DEBITO"])
            else:
                lista.append(valor)
        lista = list(dict.fromkeys(lista))
        filtros_ch += f" AND forma_pagamento IN ({','.join(['?']*len(lista))})"
        params_ch += lista
        filtros_com += f" AND ch.forma_pagamento IN ({','.join(['?']*len(lista))})"
        params_com += lista

    if profissional_id:
        filtros_ag += " AND a.profissional_id = ?"
        params_ag += [profissional_id]
        filtros_ch += " AND a.profissional_id = ?"
        params_ch += [profissional_id]
        filtros_com += " AND a.profissional_id = ?"
        params_com += [profissional_id]



    with conectar() as conn:
        clientes = conn.execute(
            "SELECT COUNT(*) FROM clientes WHERE empresa = ?",
            (empresa,)
        ).fetchone()[0]

        agendamentos = conn.execute(f"""
            SELECT COUNT(*)
            FROM agendamentos a
            WHERE a.empresa = ? {filtros_ag}
        """, params_ag).fetchone()[0]

        atendidos = conn.execute(f"""
            SELECT COUNT(*)
            FROM agendamentos a
            WHERE a.empresa = ?
              AND a.status = 'ATENDIDO'
              {filtros_ag}
        """, params_ag).fetchone()[0]

        faturamento = conn.execute(f"""
            SELECT COALESCE(SUM(ch.valor), 0)
            FROM checkout ch
            JOIN agendamentos a ON a.id = ch.agendamento_id
            WHERE ch.empresa = ? {filtros_ch}
        """, params_ch).fetchone()[0]

        pagamentos = conn.execute(f"""
            SELECT ch.forma_pagamento, SUM(ch.valor) total
            FROM checkout ch
            JOIN agendamentos a ON a.id = ch.agendamento_id
            WHERE ch.empresa = ? {filtros_ch}
            GROUP BY ch.forma_pagamento
        """, params_ch).fetchall()
        cartao_split = conn.execute(f"""
            SELECT
                COALESCE(SUM(CASE WHEN ch.forma_pagamento = 'CARTAO' AND COALESCE(ch.parcelas, 1) = 1 THEN ch.valor ELSE 0 END), 0) AS avista,
                COALESCE(SUM(CASE WHEN ch.forma_pagamento = 'CARTAO' AND COALESCE(ch.parcelas, 1) > 1 THEN ch.valor ELSE 0 END), 0) AS parcelado
            FROM checkout ch
            JOIN agendamentos a ON a.id = ch.agendamento_id
            WHERE ch.empresa = ? {filtros_ch}
        """, params_ch).fetchone()

        despesas = conn.execute(f"""
            SELECT COALESCE(SUM(valor), 0)
            FROM despesas
            WHERE empresa = ? {filtros_dp}
        """, params_dp).fetchone()[0]

        comissoes = conn.execute(f"""
            SELECT COALESCE(SUM(
                CASE
                    WHEN c.tipo = 'PERCENTUAL' THEN s.valor * (c.valor / 100.0)
                    WHEN c.tipo = 'VALOR' THEN c.valor
                    ELSE 0
                END
            ), 0)
            FROM agendamentos a
            JOIN agendamento_servicos ags
                ON ags.agendamento_id = a.id
                AND ags.empresa = a.empresa
            JOIN servicos s ON s.id = ags.servico_id
            LEFT JOIN comissoes c
                ON c.profissional_id = a.profissional_id
                AND c.servico_id = ags.servico_id
                AND c.empresa = a.empresa
            LEFT JOIN checkout ch
                ON ch.agendamento_id = a.id
                AND ch.empresa = a.empresa
            WHERE a.empresa = ?
              AND a.status = 'ATENDIDO'
              {filtros_com}
        """, params_com).fetchone()[0]

    mapa = {p["forma_pagamento"]: p["total"] for p in pagamentos}

    return {
        "clientes": clientes,
        "agendamentos": agendamentos,
        "atendidos": atendidos,
        "faturamento": faturamento,
        "despesas": despesas,
        "lucro": faturamento - despesas,
        "pix": mapa.get("PIX", 0),
        "dinheiro": mapa.get("DINHEIRO", 0),
        "cartao_credito": mapa.get("CARTAO", 0),
        "cartao": mapa.get("CARTAO", 0) + mapa.get("CARTAO_DEBITO", 0),
        "cartao_avista": cartao_split["avista"] if cartao_split else 0,
        "cartao_parcelado": cartao_split["parcelado"] if cartao_split else 0,
        "cartao_debito": mapa.get("CARTAO_DEBITO", 0),
        "comissoes": comissoes
    }




@app.route("/api/relatorios/agendamentos")
@login_required
def relatorio_agendamentos():
    empresa = session["empresa"]
    status = request.args.get("status")
    pagamento = request.args.get("pagamento")
    inicio = request.args.get("inicio")
    fim = request.args.get("fim")
    profissional_id = request.args.get("profissional_id")

    dados = obter_relatorio_agendamentos(
        empresa=empresa,
        status=status,
        pagamento=pagamento,
        inicio=inicio,
        fim=fim,
        profissional_id=profissional_id
    )

    return {"dados": dados}


def obter_relatorio_agendamentos(empresa, status=None, pagamento=None, inicio=None, fim=None, profissional_id=None):
    query = """
        SELECT 
            a.data,
            a.hora_inicio,
            c.nome AS cliente,
            GROUP_CONCAT(s.nome, ' + ') AS servico,
            a.status,
            ch.forma_pagamento AS pagamento,
            COALESCE(ch.parcelas, 1) AS parcelas,
            CASE
                WHEN ch.forma_pagamento = 'CARTAO' THEN ch.forma_pagamento || ' ' || COALESCE(ch.parcelas, 1) || 'x'
                WHEN ch.forma_pagamento = 'CARTAO_DEBITO' THEN 'CARTAO DEBITO'
                ELSE ch.forma_pagamento
            END AS pagamento_label
        FROM agendamentos a
        JOIN clientes c ON c.id = a.cliente_id
        LEFT JOIN agendamento_servicos ags
            ON ags.agendamento_id = a.id
            AND ags.empresa = a.empresa
        LEFT JOIN servicos s ON s.id = ags.servico_id
        LEFT JOIN checkout ch 
            ON ch.agendamento_id = a.id
            AND ch.empresa = ?
        WHERE a.empresa = ?
    """

    params = [empresa, empresa]

    if status:
        lista = status.split(",")
        query += f" AND a.status IN ({','.join(['?']*len(lista))})"
        params += lista

    if pagamento:
        lista = []
        for item in pagamento.split(","):
            valor = (item or "").strip().upper()
            if not valor:
                continue
            if valor == "CARTAO_TODOS":
                lista.extend(["CARTAO", "CARTAO_DEBITO"])
            else:
                lista.append(valor)
        lista = list(dict.fromkeys(lista))
        query += f" AND ch.forma_pagamento IN ({','.join(['?']*len(lista))})"
        params += lista

    if inicio and fim:
        query += " AND a.data BETWEEN ? AND ?"
        params += [inicio, fim]

    if profissional_id:
        query += " AND a.profissional_id = ?"
        params += [profissional_id]

    query += " GROUP BY a.id"

    with conectar() as conn:
        rows = conn.execute(query, params).fetchall()

    def formatar_data_br(data_txt):
        raw = (data_txt or "").strip()
        if not raw:
            return ""
        try:
            return datetime.strptime(raw[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
        except Exception:
            m = re.match(r"^(\d{2})/(\d{2})/(\d{4})", raw)
            if m:
                return f"{m[1]}/{m[2]}/{m[3]}"
            return raw

    dados = []
    for r in rows:
        item = dict(r)
        item["data_formatada"] = formatar_data_br(item.get("data"))
        dados.append(item)
    return dados


@app.route("/api/relatorios/baixar")
@login_required
def baixar_relatorio_excel():
    if Workbook is None:
        return {"erro": "Biblioteca openpyxl não instalada."}, 500

    empresa = session["empresa"]
    status = request.args.get("status")
    pagamento = request.args.get("pagamento")
    inicio = request.args.get("inicio")
    fim = request.args.get("fim")
    profissional_id = request.args.get("profissional_id")

    dados = obter_relatorio_agendamentos(
        empresa=empresa,
        status=status,
        pagamento=pagamento,
        inicio=inicio,
        fim=fim,
        profissional_id=profissional_id
    )

    wb = Workbook()
    ws = wb.active
    ws.title = "Relatório"
    ws.append(["Data", "Hora", "Cliente", "Serviço", "Status", "Pagamento", "Parcelas"])
    for d in dados:
        ws.append([
            d.get("data_formatada") or d.get("data", ""),
            d.get("hora_inicio", ""),
            d.get("cliente", ""),
            d.get("servico", ""),
            d.get("status", ""),
            d.get("pagamento_label") or d.get("pagamento", ""),
            d.get("parcelas", 1),
        ])

    output = BytesIO()
    wb.save(output)
    output.seek(0)

    filename = "relatorio_agendamentos.xlsx"
    return send_file(
        output,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=filename
    )







@app.route("/api/relatorios/servicos")
@login_required
@permissao_required("pode_servicos")
def relatorio_servicos():
    empresa = session["empresa"]
    inicio = request.args.get("inicio")
    fim = request.args.get("fim")
    profissional_id = request.args.get("profissional_id")

    filtros = ""
    params = [empresa]
    if inicio and fim:
        filtros = " AND a.data BETWEEN ? AND ?"
        params += [inicio, fim]
    if profissional_id:
        filtros += " AND a.profissional_id = ?"
        params += [profissional_id]

    with conectar() as conn:
        rows = conn.execute(f"""
            SELECT 
                s.nome,
                COALESCE(c.nome, 'Sem categoria') AS categoria,
                COUNT(a.id) AS quantidade,
                SUM(s.valor) AS total
            FROM agendamentos a
            JOIN agendamento_servicos ags
                ON ags.agendamento_id = a.id
                AND ags.empresa = a.empresa
            JOIN servicos s ON s.id = ags.servico_id
            LEFT JOIN servico_categorias c
                ON c.id = s.categoria_id
                AND c.empresa = s.empresa
            WHERE a.empresa = ? AND a.status = 'ATENDIDO' {filtros}
            GROUP BY s.id
            ORDER BY quantidade DESC
        """, params).fetchall()

    return {"servicos": [dict(r) for r in rows]}


@app.route("/api/relatorios/faturamento-dia")
@login_required
def relatorio_faturamento_dia():
    empresa = session["empresa"]
    inicio = request.args.get("inicio")
    fim = request.args.get("fim")
    profissional_id = request.args.get("profissional_id")

    filtros = ""
    params = [empresa]

    if inicio and fim:
        filtros += " AND date(ch.data_pagamento) BETWEEN ? AND ?"
        params += [inicio, fim]

    if profissional_id:
        filtros += " AND a.profissional_id = ?"
        params += [profissional_id]

    with conectar() as conn:
        rows = conn.execute(f"""
            SELECT date(ch.data_pagamento) AS data,
                   SUM(ch.valor) AS total
            FROM checkout ch
            JOIN agendamentos a ON a.id = ch.agendamento_id
            WHERE ch.empresa = ? {filtros}
            GROUP BY date(ch.data_pagamento)
            ORDER BY date(ch.data_pagamento)
        """, params).fetchall()

    return {"dados": [dict(r) for r in rows]}


@app.route("/api/relatorios/comissoes-profissionais")
@login_required
@permissao_required("pode_comissoes")
def relatorio_comissoes_profissionais():
    empresa = session["empresa"]
    inicio = request.args.get("inicio")
    fim = request.args.get("fim")
    profissional_id = request.args.get("profissional_id")

    join_filtros = "a.empresa = ? AND a.status = 'ATENDIDO'"
    params = [empresa]

    if inicio and fim:
        join_filtros += " AND a.data BETWEEN ? AND ?"
        params += [inicio, fim]

    where = "p.empresa = ?"
    params.append(empresa)

    if profissional_id:
        where += " AND p.id = ?"
        params.append(profissional_id)

    with conectar() as conn:
        rows = conn.execute(f"""
            SELECT
                p.id,
                p.nome AS profissional,
                COUNT(ags.servico_id) AS quantidade,
                COALESCE(SUM(
                    CASE
                        WHEN c.tipo = 'PERCENTUAL' THEN s.valor * (c.valor / 100.0)
                        WHEN c.tipo = 'VALOR' THEN c.valor
                        ELSE 0
                    END
                ), 0) AS total
            FROM profissionais p
            LEFT JOIN agendamentos a
                ON a.profissional_id = p.id
                AND {join_filtros}
            LEFT JOIN agendamento_servicos ags
                ON ags.agendamento_id = a.id
                AND ags.empresa = a.empresa
            LEFT JOIN servicos s ON s.id = ags.servico_id
            LEFT JOIN comissoes c
                ON c.profissional_id = a.profissional_id
                AND c.servico_id = ags.servico_id
                AND c.empresa = a.empresa
            WHERE {where}
            GROUP BY p.id
            ORDER BY total DESC, p.nome
        """, params).fetchall()

    return {"comissoes": [dict(r) for r in rows]}





# =========================
# LOGOUT
# =========================
@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# =========================
# BLOQUEIA CACHE
# =========================
@app.after_request
def no_cache(response):
    path = request.path or ""
    eh_static = path.startswith("/static/")

    if eh_static:
        # Em producao (Render), alguns ambientes podem retornar mime generico para CSS/JS.
        # Ajustamos explicitamente para evitar bloqueio do navegador por nosniff.
        if path.endswith(".css"):
            response.headers["Content-Type"] = "text/css; charset=utf-8"
        elif path.endswith(".js"):
            response.headers["Content-Type"] = "application/javascript; charset=utf-8"

        if response.status_code >= 400:
            # Evita cachear 404 de estatico com immutable (quebra imagens/arquivos novos).
            response.headers["Cache-Control"] = "no-store, max-age=0"
        else:
            if IS_PROD:
                response.headers["Cache-Control"] = "public, max-age=604800, immutable"
            else:
                # Em dev, desativa cache de estaticos para refletir mudancas imediatamente.
                response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers.pop("Pragma", None)
        response.headers.pop("Expires", None)
    else:
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Server"] = "Goagendy"
    response.headers.pop("X-Powered-By", None)
    if not eh_static:
        response.headers["Content-Security-Policy"] = montar_csp()
        response = _localizar_recursos_externos_html(response)
        response = _injetar_sri_html(response)
        response = _injetar_suporte_meta_html(response)
        response = _injetar_centro_notificacoes_html(response)
        response = _injetar_header_app_html(response)
        response = _injetar_csrf_html(response)
        response = _injetar_reload_auto_dev_html(response)
        response = _injetar_nonces_html(response)
    else:
        response.headers.pop("Content-Security-Policy", None)
    try:
        if response.status_code >= 500 and not path.startswith("/static/"):
            garantir_tabela_error_events()
            empresa = session.get("empresa") or "PUBLIC"
            with conectar() as conn:
                conn.execute("""
                    INSERT INTO error_events
                    (empresa, path, method, status_code, created_ts)
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    empresa,
                    path,
                    request.method,
                    response.status_code,
                    int(time.time())
                ))
                conn.commit()
    except Exception:
        pass
    return response


def _deve_registrar_pageview():
    if request.method != "GET":
        return False
    path = request.path or ""
    if path.startswith("/static/"):
        return False
    if path.startswith("/api/"):
        return False
    if path in {"/__dev_reload_marker", "__dev_reload_marker"} or path.startswith("/__dev_reload_marker/"):
        return False
    if path.startswith("/favicon"):
        return False
    if "usuario_id" not in session:
        return False
    return True


def _is_https_request():
    if request.is_secure:
        return True
    proto = request.headers.get("X-Forwarded-Proto") or request.headers.get("X-Forwarded-Protocol") or ""
    if proto:
        proto = proto.split(",")[0].strip().lower()
        return proto == "https"
    return False


def _rate_limit_key():
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "unknown")
    ip = (ip or "unknown").split(",")[0].strip()
    bucket = "api" if request.path.startswith("/api/") else "web"
    return f"{ip}:{bucket}"


def _limite_por_bucket(bucket):
    return RATE_LIMIT_MAX_API if bucket == "api" else RATE_LIMIT_MAX


@app.before_request
def aplicar_rate_limit():
    if not IS_PROD:
        return None
    path = request.path or ""
    if any(path.startswith(prefixo) for prefixo in RATE_LIMIT_EXEMPT_PATH_PREFIXES):
        return None
    chave = _rate_limit_key()
    agora = time.time()
    janela = RATE_LIMIT_WINDOW_SEC
    limite = _limite_por_bucket("api" if path.startswith("/api/") else "web")
    with _rate_limit_lock:
        hits = _rate_limit_hits.get(chave, [])
        hits = [t for t in hits if (agora - t) <= janela]
        hits.append(agora)
        _rate_limit_hits[chave] = hits
        if len(hits) > limite:
            if path.startswith("/api/"):
                return {"erro": "Limite de requisições excedido. Tente novamente em instantes."}, 429
            flash("Muitas requisições. Aguarde alguns instantes e tente novamente.", "erro")
            return redirect(url_for("login"))
    return None


@app.before_request
def forcar_https():
    if not IS_PROD:
        return None
    if request.method == "OPTIONS":
        return None
    path = request.path or ""
    if any(path.startswith(prefixo) for prefixo in RATE_LIMIT_EXEMPT_PATH_PREFIXES):
        return None
    if _is_https_request():
        return None
    url = request.url.replace("http://", "https://", 1)
    return redirect(url, code=301)


@app.before_request
def proteger_requisicoes_mutantes():
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return None
    if request.path.startswith("/static/"):
        return None
    if not mesmo_host_requisicao():
        if request.path.startswith("/api/"):
            return {"erro": "Requisicao bloqueada por seguranca (origem invalida)."}, 403
        flash("Requisicao bloqueada por seguranca. Atualize a pagina e tente novamente.", "erro")
        return redirect(url_for("login"))
    if _deve_validar_csrf() and not csrf_valido():
        if request.path.startswith("/api/"):
            return {"erro": "Token CSRF invalido ou ausente."}, 403
        flash("Sua sessao de seguranca expirou. Atualize a pagina e tente novamente.", "erro")
        return redirect(url_for("login"))
    return None


@app.before_request
def bloquear_acesso_trial_expirado():
    if "usuario_id" not in session:
        return None
    path = request.path or ""
    if any(path.startswith(prefixo) for prefixo in TRIAL_ACCESS_EXEMPT_PREFIXES):
        return None

    usuario_id = session.get("usuario_id")
    empresa = session.get("empresa")
    if not usuario_id or not empresa:
        return None

    status_trial = obter_status_trial_usuario(usuario_id, empresa)
    if not status_trial or not status_trial.get("bloqueado"):
        return None

    mensagem = (
        "Seu periodo gratuito expirou. Assine um plano para continuar "
        "utilizando a Goagendy sem interrupcoes."
    )
    checkout_url = url_for("checkout_plano")
    trial_expirado_url = url_for("trial_expirado")
    if path.startswith("/api/"):
        return {
            "erro": mensagem,
            "trial_blocked": True,
            "checkout_url": checkout_url,
            "trial_expirado_url": trial_expirado_url,
        }, 402

    flash(mensagem, "erro")
    return redirect(trial_expirado_url)


@app.before_request
def registrar_pageview():
    try:
        if not _deve_registrar_pageview():
            return None
        empresa = session.get("empresa")
        usuario_id = session.get("usuario_id")
        if not empresa or not usuario_id:
            return None
        garantir_tabela_page_views()
        sess_id = session.get("sess_id")
        if not sess_id:
            sess_id = uuid.uuid4().hex
            session["sess_id"] = sess_id
        with conectar() as conn:
            usuario = conn.execute("""
                SELECT nome, email
                FROM usuarios
                WHERE id = ? AND empresa = ?
            """, (usuario_id, empresa)).fetchone()
            if not usuario:
                return None
            conn.execute("""
                INSERT INTO page_views
                (sess_id, user_id, user_email, user_nome, path, method, empresa, created_ts)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                sess_id,
                usuario_id,
                usuario["email"],
                usuario["nome"],
                request.path,
                request.method,
                empresa,
                int(time.time())
            ))
            conn.commit()
    except Exception:
        return None


@app.errorhandler(404)
def erro_404(error):
    if request.path.startswith("/api/"):
        return {"erro": "Rota nao encontrada."}, 404
    return renderizar_pagina_status_sistema(
        codigo="404",
        titulo="Pagina nao encontrada",
        descricao="A tela que voce tentou abrir nao existe mais ou foi movida dentro do sistema.",
        detalhe="Confira o endereco acessado ou volte para uma area principal da plataforma.",
        status_code=404,
    )


@app.errorhandler(500)
def erro_500(error):
    if request.path.startswith("/api/"):
        return {"erro": "Erro interno do sistema."}, 500
    return renderizar_pagina_status_sistema(
        codigo="500",
        titulo="Instabilidade temporaria no sistema",
        descricao="Ocorreu um problema interno ao processar sua solicitacao.",
        detalhe="Nossa recomendacao e tentar novamente em alguns instantes. Se persistir, registre o fluxo para o suporte verificar.",
        status_code=500,
    )


@app.errorhandler(502)
@app.errorhandler(503)
def erro_servico_indisponivel(error):
    status_code = getattr(error, "code", 503)
    if request.path.startswith("/api/"):
        return {"erro": "Servico temporariamente indisponivel."}, status_code
    return renderizar_pagina_status_sistema(
        codigo=str(status_code),
        titulo="Servico temporariamente indisponivel",
        descricao="A Goagendy nao conseguiu concluir essa operacao agora por uma falha temporaria de disponibilidade.",
        detalhe="Tente novamente em alguns instantes. Se esse status continuar, use o suporte para investigarmos a origem.",
        status_code=status_code,
    )


@app.errorhandler(Exception)
def erro_nao_tratado(error):
    if isinstance(error, HTTPException):
        return error
    if request.path.startswith("/api/"):
        return {"erro": "Erro interno do sistema."}, 500
    return renderizar_pagina_status_sistema(
        codigo="Erro",
        titulo="Nao foi possivel concluir esta tela",
        descricao="A pagina encontrou uma falha inesperada antes de terminar o carregamento.",
        detalhe="Atualize a pagina para tentar novamente. Se o comportamento se repetir, use o painel de suporte para investigarmos o caso.",
        status_code=500,
    )

criar_tabelas()
garantir_coluna_foto_profissional()
garantir_coluna_foto_usuario()
garantir_colunas_permissoes_usuario()
garantir_colunas_usuario_extra()
garantir_coluna_tutorial_init_usuario()
garantir_coluna_onboarding_concluido_em_usuario()
garantir_coluna_boas_vindas_ultima_data_usuario()
garantir_coluna_ultima_notificacao_card_data_usuario()
garantir_colunas_assinatura_usuario()
garantir_colunas_trial_usuario()
garantir_colunas_reset_senha_temporaria_usuario()
garantir_tabela_trial_empresas()
garantir_usuario_dev()
garantir_email_empresa_dev()
garantir_acesso_total_usuario_proprietario()
garantir_agendamento_servicos()
garantir_colunas_checkin_agendamentos()
garantir_status_checkin()
normalizar_checkins_realizados()
limpar_status_checkin_antigos()
garantir_coluna_cliente_ativo()
garantir_colunas_clientes_extra()
garantir_coluna_foto_cliente()
garantir_clientes_sem_unico_telefone()
garantir_tabela_clientes_fotos()
garantir_tabela_page_views()
garantir_tabela_login_events()
garantir_tabela_error_events()
garantir_tabela_support_chat_events()
garantir_tabelas_support_center()
garantir_tabela_retorno_alertas()
garantir_tabela_crm_excluidos()
garantir_tabela_notificacoes_lidas()
garantir_tabela_notifications()
garantir_tabela_agendamento_solicitacoes()
garantir_coluna_token_expira_checkout()
garantir_coluna_parcelas_checkout()
garantir_tabela_servico_categorias()
garantir_coluna_categoria_servico()
garantir_coluna_forma_pagamento_despesas()
garantir_tabela_vendas_pipeline()
garantir_tabelas_desenvolvimento()


# =========================
# RUN
# =========================
if __name__ == "__main__":
    debug_habilitado = os.getenv("FLASK_DEBUG", "1" if DEV_AUTO_RELOAD else "0") == "1"
    reloader_habilitado = os.getenv("FLASK_USE_RELOADER", "1" if debug_habilitado else "0") == "1"
    app.run(
        debug=debug_habilitado,
        use_reloader=reloader_habilitado,
        host=os.getenv("FLASK_HOST", "0.0.0.0" if not IS_PROD else "127.0.0.1"),
        port=int(os.getenv("FLASK_PORT", "5000")),
        request_handler=DevQuietWSGIRequestHandler,
    )
