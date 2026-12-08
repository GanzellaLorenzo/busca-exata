#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate an auditable offer ranking from validated observations on stdin."""
import json
import re
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

AMAZON_ASIN_URL_RE = re.compile(r"/(?:dp|gp/product)/([A-Z0-9]{10})(?:/|$)", re.I)


def fail(message):
    raise ValueError(message)


def json_default(value):
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def configure_utf8():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def validate_base_url(key, url):
    parsed_url = urlparse(url)
    host = (parsed_url.hostname or "").lower()
    if parsed_url.scheme not in ("http", "https") or not host or "..." in url or "…" in url:
        fail("URL completa obrigatória: " + key)
    return parsed_url, host


def validate_olx_url(key, url):
    parsed_url, host = validate_base_url(key, url)
    if host != "olx.com.br" and not host.endswith(".olx.com.br"):
        fail("URL deve ser de anúncio da OLX: " + key)
    match = re.search(r"-(\d+)/?$", parsed_url.path)
    if not match:
        fail("URL deve terminar no ID do anúncio: " + key)
    if match.group(1) != key.split(":", 1)[1]:
        fail("ID não confere com a URL: " + key)


def validate_amazon_url(key, url):
    parsed_url, host = validate_base_url(key, url)
    if host != "amazon.com.br" and not host.endswith(".amazon.com.br"):
        fail("URL deve ser de produto da Amazon Brasil: " + key)
    match = AMAZON_ASIN_URL_RE.search(parsed_url.path)
    if not match:
        fail("URL deve conter /dp/<ASIN> ou /gp/product/<ASIN>: " + key)
    if match.group(1).upper() != key.split(":", 1)[1]:
        fail("ID não confere com a URL: " + key)


# Registro extensível de marketplaces suportados: prefixo -> (regex do ID, validador de URL).
MARKETPLACES = {
    "olx": (re.compile(r"^[0-9]+$"), validate_olx_url),
    "amazon": (re.compile(r"^[A-Z0-9]{10}$"), validate_amazon_url),
}


def parse_canonical_id(key):
    if not isinstance(key, str) or ":" not in key:
        fail("id deve ser olx:<digitos> ou amazon:<ASIN>: " + repr(key))
    source, raw_id = key.split(":", 1)
    spec = MARKETPLACES.get(source)
    if not spec or not spec[0].match(raw_id):
        fail("id deve ser olx:<digitos> ou amazon:<ASIN>: " + repr(key))
    return source, spec[1]


def main():
    data = json.load(sys.stdin, parse_float=Decimal)
    criterion = data.get("criterio")
    if criterion not in ("anunciado", "pix", "total"):
        fail("criterio deve ser anunciado, pix ou total")
    observations = data.get("observacoes")
    if not isinstance(observations, list):
        fail("observacoes deve ser uma lista")

    latest = {}
    for item in observations:
        if not isinstance(item, dict):
            fail("observacao deve ser um objeto")
        key = item.get("id")
        parse_canonical_id(key)
        stamp = item.get("verificado_em")
        try:
            parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if parsed.utcoffset() is None:
                raise ValueError()
        except (AttributeError, ValueError):
            fail("verificado_em deve ter data, hora e fuso: " + key)
        if item.get("status") not in ("confirmado", "pendente", "esgotado", "incompativel"):
            fail("status inválido: " + key)
        if key in latest and parsed == latest[key][0]:
            fail("observações com mesmo id e horário: " + key)
        if key not in latest or parsed > latest[key][0]:
            latest[key] = (parsed, item)

    ranked, excluded = [], []
    for key, (_, item) in latest.items():
        if item["status"] != "confirmado":
            excluded.append({"id": key, "motivo": item["status"], "detalhes": item})
            continue
        source, validate_url = parse_canonical_id(key)
        url = item.get("url", "")
        validate_url(key, url)
        if not isinstance(item.get("modelo"), str) or not item["modelo"].strip():
            fail("modelo obrigatório: " + key)
        if not isinstance(item.get("evidencia"), str) or not item["evidencia"].strip():
            fail("evidencia obrigatória: " + key)
        prices = item.get("precos")
        if not isinstance(prices, dict):
            fail("precos deve ser um objeto: " + key)
        raw = prices.get(criterion)
        if raw is None:
            excluded.append({"id": key, "motivo": "preço ausente para " + criterion, "detalhes": item})
            continue
        if isinstance(raw, bool):
            fail("preço inválido: " + key)
        try:
            price = Decimal(str(raw)).quantize(Decimal("0.01"))
            if not price.is_finite() or price <= 0:
                raise InvalidOperation()
        except (InvalidOperation, ValueError):
            fail("preço inválido: " + key)
        ranked.append((price, key, source, item))

    ranked.sort(key=lambda row: (row[0], row[1]))
    result = {"criterio": criterion, "ranking": [], "excluidos": excluded}
    for position, (price, key, source, item) in enumerate(ranked, 1):
        result["ranking"].append(
            {
                "posicao": position,
                "fonte": source,
                "id": key,
                "preco": format(price, ".2f"),
                "modelo": item["modelo"],
                "url": item["url"],
                "verificado_em": item["verificado_em"],
                "condicao": item.get("condicao"),
                "detalhes": item.get("detalhes"),
                "frete": item.get("frete"),
                "evidencia": item["evidencia"],
            }
        )
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2, default=json_default)
    print()


if __name__ == "__main__":
    configure_utf8()
    try:
        main()
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print("Erro: " + str(exc), file=sys.stderr)
        sys.exit(1)
