import hashlib
import hmac
import json
import os
import time

import requests


def _env_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return str(val).strip().lower() in {"1", "true", "t", "yes", "y", "on"}


def is_test_mode() -> bool:
    # TEST_MODE=true habilita precos simbolicos dos planos para testes.
    return _env_bool("TEST_MODE", False)


def obter_config_plano(plano_id: str):
    plano_id = (plano_id or "").strip().lower()

    basico_preco = float(os.getenv("PLANO_BASICO_PRECO", "59.00"))
    medio_preco = float(os.getenv("PLANO_PADRAO_PRECO") or os.getenv("PLANO_MEDIO_PRECO", "109.00"))
    premium_preco = float(os.getenv("PLANO_PREMIUM_PRECO", "197.00"))

    planos = {
        "basico": {
            "id": "basico",
            "nome": "Plano Básico",
            "preco": basico_preco,
            "max_logins": 1,
            "descricao": "Agenda, clientes e serviços para operar o dia a dia.",
            "features_publicas": [
                "Acesso à agenda, clientes e serviços",
                "1 login (titular)",
                "Sem dashboard e relatórios",
            ],
            "permissoes": {
                "pode_servicos": 1,
                "pode_profissionais": 0,
                "pode_comissoes": 0,
                "pode_faturamento": 0,
                "pode_configuracoes": 1,
            },
        },
        "medio": {
            "id": "medio",
            "nome": "Plano Padrão",
            "preco": medio_preco,
            "max_logins": 2,
            "descricao": "Tudo do básico com visão de resultados.",
            "features_publicas": [
                "Tudo do Básico + dashboard e relatórios",
                "2 logins (titular + 1 usuário criado pelo Admin)",
                "Usuário adicional com acesso ao sistema",
            ],
            "permissoes": {
                "pode_servicos": 1,
                "pode_profissionais": 1,
                "pode_comissoes": 0,
                "pode_faturamento": 0,
                "pode_configuracoes": 1,
            },
        },
        "premium": {
            "id": "premium",
            "nome": "Plano Premium",
            "preco": premium_preco,
            "max_logins": None,
            "descricao": "Todas as funcionalidades liberadas para escalar o negócio.",
            "features_publicas": [
                "Todas as funcionalidades do sistema",
                "Controle de Admin reservado ao login Goagendy",
                "Logins ilimitados criados pelo Admin",
            ],
            "permissoes": {
                "pode_servicos": 1,
                "pode_profissionais": 1,
                "pode_comissoes": 1,
                "pode_faturamento": 1,
                "pode_configuracoes": 1,
            },
        },
    }

    plano = planos.get(plano_id)
    if not plano:
        return None

    if is_test_mode():
        teste = {"basico": 1.00, "medio": 2.00, "premium": 3.00}
        plano = dict(plano)
        plano["preco"] = float(teste.get(plano_id, plano["preco"]))

    return plano


def listar_planos():
    return [
        obter_config_plano("basico"),
        obter_config_plano("medio"),
        obter_config_plano("premium"),
    ]


def stripe_secret_key() -> str:
    return (os.getenv("STRIPE_SECRET_KEY") or "").strip()


def stripe_webhook_secret() -> str:
    return (os.getenv("STRIPE_WEBHOOK_SECRET") or "").strip()


def stripe_configurado() -> bool:
    return bool(stripe_secret_key())


def _stripe_headers() -> dict:
    key = stripe_secret_key()
    if not key:
        raise RuntimeError("STRIPE_SECRET_KEY nao configurada.")
    return {"Authorization": f"Bearer {key}"}


def _stripe_payment_method_types():
    raw = (os.getenv("STRIPE_PAYMENT_METHOD_TYPES") or "card,pix").strip()
    tipos = [x.strip().lower() for x in raw.split(",") if x.strip()]
    return tipos or ["card"]


def criar_checkout_stripe_session(
    *,
    external_reference: str,
    plano_cfg: dict,
    nome: str,
    email: str,
    success_url: str,
    failure_url: str,
) -> dict:
    unit_amount = int(round(float(plano_cfg["preco"]) * 100))
    if unit_amount < 50:
        unit_amount = 50

    payload = {
        "mode": "payment",
        "success_url": f"{success_url}?external_reference={external_reference}&session_id={{CHECKOUT_SESSION_ID}}&status=approved",
        "cancel_url": f"{failure_url}?external_reference={external_reference}&status=rejected",
        "client_reference_id": external_reference,
        "locale": "pt-BR",
        "line_items[0][price_data][currency]": "brl",
        "line_items[0][price_data][product_data][name]": f"Goagendy - {plano_cfg['nome']}",
        "line_items[0][price_data][unit_amount]": str(unit_amount),
        "line_items[0][quantity]": "1",
        "metadata[external_reference]": external_reference,
        "metadata[plan_id]": plano_cfg["id"],
        "metadata[plan_name]": plano_cfg["nome"],
    }

    if nome:
        payload["metadata[customer_name]"] = nome
    if email:
        payload["customer_email"] = email
        payload["metadata[customer_email]"] = email

    tipos = _stripe_payment_method_types()
    for idx, metodo in enumerate(tipos):
        payload[f"payment_method_types[{idx}]"] = metodo

    resp = requests.post(
        "https://api.stripe.com/v1/checkout/sessions",
        data=payload,
        headers=_stripe_headers(),
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()


def buscar_checkout_session(session_id: str) -> dict:
    if not session_id:
        return {}
    resp = requests.get(
        f"https://api.stripe.com/v1/checkout/sessions/{session_id}",
        headers=_stripe_headers(),
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()


def checkout_session_pago(session_id: str, external_reference: str) -> bool:
    try:
        sessao = buscar_checkout_session(session_id)
    except Exception:
        return False
    referencia = (sessao.get("client_reference_id") or "").strip()
    payment_status = (sessao.get("payment_status") or "").strip().lower()
    status = (sessao.get("status") or "").strip().lower()
    return referencia == (external_reference or "").strip() and status == "complete" and payment_status == "paid"


def validar_evento_webhook_stripe(payload: bytes, stripe_signature: str) -> dict:
    secret = stripe_webhook_secret()
    if not secret:
        raise RuntimeError("STRIPE_WEBHOOK_SECRET nao configurada.")
    if not payload or not stripe_signature:
        raise ValueError("Payload ou assinatura ausente.")

    partes = {}
    for token in stripe_signature.split(","):
        if "=" not in token:
            continue
        k, v = token.split("=", 1)
        partes.setdefault(k.strip(), []).append(v.strip())

    ts = (partes.get("t") or [None])[0]
    assinaturas = partes.get("v1") or []
    if not ts or not assinaturas:
        raise ValueError("Assinatura Stripe invalida.")

    now = int(time.time())
    if abs(now - int(ts)) > 300:
        raise ValueError("Webhook Stripe expirado.")

    signed_payload = f"{ts}.{payload.decode('utf-8')}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, sig) for sig in assinaturas):
        raise ValueError("Assinatura Stripe nao confere.")

    return json.loads(payload.decode("utf-8"))
