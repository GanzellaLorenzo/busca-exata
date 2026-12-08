#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Extract structured OLX ad data from the page's dataLayer using Lightpanda."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

DATALAYER_START = re.compile(r"window\.dataLayer\s*=\s*\[")
PUSH_START = re.compile(r"window\.dataLayer\.push\(")
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)


def _decode_at(text, start):
    value, _ = json.JSONDecoder().raw_decode(text[start:])
    return value


def _decimal(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def parse_ad(document, url=None):
    match = DATALAYER_START.search(document)
    if not match:
        return None
    try:
        data = _decode_at(document, match.end() - 1)
    except json.JSONDecodeError:
        return None

    detail = None
    for item in data if isinstance(data, list) else []:
        if isinstance(item, dict):
            candidate = item.get("page", {}).get("detail")
            if candidate:
                detail = candidate
                break
    if not detail:
        return None

    item = {}
    for push in PUSH_START.finditer(document):
        try:
            payload = _decode_at(document, push.end())
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict) and payload.get("event") == "view_item":
            products = payload.get("ecommerce", {}).get("items") or []
            if products:
                item = products[0]
                break

    fallback_id = re.search(r"-(\d+)/?$", url or "")
    list_id = detail.get("list_id") or item.get("item_list_id") or (fallback_id.group(1) if fallback_id else None)
    if not list_id:
        return None

    olx_pay = detail.get("olxPay") or {}
    delivery = detail.get("olxDelivery") or {}
    discount = olx_pay.get("paymentDiscount") or {}

    title = item.get("item_name") or ""
    if not title:
        page_title = TITLE_RE.search(document)
        title = re.sub(r"\s*\|\s*OLX.*$", "", page_title.group(1) if page_title else "").strip()

    condition = (item.get("item_variant") or detail.get("condition") or "").strip().lower() or None

    price = _decimal(detail.get("price") or item.get("price"))
    pix = _decimal(discount.get("discountedAdPriceValue"))

    return {
        "id": f"olx:{list_id}",
        "url": url,
        "title": title,
        "price": float(price) if price is not None else None,
        "pix": float(pix) if pix is not None else None,
        "olx_pay": bool(olx_pay.get("enabled")),
        "olx_delivery": bool(delivery.get("enabled")),
        "free_shipping": bool(delivery.get("isSellerPayingForShip")),
        "condition": condition,
        "category_id": detail.get("category_id"),
    }


def fetch(urls, lightpanda, wait_ms):
    if not shutil.which(lightpanda) and not os.path.isfile(lightpanda):
        raise RuntimeError(
            "lightpanda não encontrado. macOS: "
            "`brew install lightpanda-io/browser/lightpanda`. "
            "Linux: https://github.com/lightpanda-io/browser/releases. "
            "Windows: use WSL ou um navegador com DevTools."
        )
    command = [lightpanda, "fetch", *urls, "--dump", "html", "--json"]
    if wait_ms > 0:
        command += ["--wait-ms", str(wait_ms)]
    proc = subprocess.run(command, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[:800])
    data = json.loads(proc.stdout)
    return data.get("results", [data])


def main():
    parser = argparse.ArgumentParser(
        description="Extrai preço, Pix, OLX Pay, entrega e condição do dataLayer de anúncios da OLX."
    )
    parser.add_argument("urls", nargs="*", help="URLs de anúncios (aceita várias).")
    parser.add_argument(
        "--lightpanda",
        default=os.environ.get("LIGHTPANDA", "lightpanda"),
        help="Caminho do binário do Lightpanda (padrão: LIGHTPANDA ou PATH).",
    )
    parser.add_argument(
        "--wait-ms",
        type=int,
        default=2000,
        help="Espera o DOM carregar antes do dump (padrão: 2000 ms).",
    )
    parser.add_argument(
        "--from-html",
        action="append",
        default=[],
        metavar="PATH",
        help="Lê HTML local em vez de buscar (útil para testes).",
    )
    parser.add_argument("--pretty", action="store_true", help="JSON indentado.")
    args = parser.parse_args()

    if not args.urls and not args.from_html:
        parser.error("Informe ao menos uma URL ou --from-html.")

    pages = []
    ads = []

    if args.from_html:
        for path in args.from_html:
            with open(path, encoding="utf-8") as handle:
                ad = parse_ad(handle.read(), path)
            pages.append({"url": path, "http_status": None, "error": None if ad else "no_datalayer"})
            if ad:
                ads.append(ad)
    else:
        results = fetch(args.urls, args.lightpanda, args.wait_ms)
        for attempt in range(2):
            empty = [result for result in results if not parse_ad(result.get("content") or "", result.get("url"))]
            if not empty:
                break
            retry_urls = [result.get("url") for result in empty if result.get("url")]
            if not retry_urls:
                break
            try:
                retried = fetch(retry_urls, args.lightpanda, max(args.wait_ms, 3000))
            except RuntimeError:
                break
            by_url = {result.get("url"): result for result in results}
            for result in retried:
                by_url[result.get("url")] = result
            results = list(by_url.values())

        seen = set()
        for result in results:
            ad = parse_ad(result.get("content") or "", result.get("url"))
            pages.append(
                {
                    "url": result.get("url"),
                    "http_status": result.get("http_status"),
                    "error": None if ad else "no_datalayer",
                }
            )
            if ad and ad["id"] not in seen:
                seen.add(ad["id"])
                ads.append(ad)

    output = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total": len(ads),
        "pages": pages,
        "ads": ads,
    }
    json.dump(output, sys.stdout, ensure_ascii=False, indent=2 if args.pretty else None)
    print()

    if not ads:
        print("Nenhum dataLayer de anúncio encontrado.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError, json.JSONDecodeError) as exc:
        print("Erro: " + str(exc), file=sys.stderr)
        sys.exit(1)
