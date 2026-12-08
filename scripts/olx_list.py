#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""List OLX ads from listing pages using Lightpanda's DOM dump."""
import argparse
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone

ANCHOR_RE = re.compile(
    r'<a[^>]+href="(https://[a-z]+\.olx\.com\.br/[^"]+-(\d{9,}))"[^>]*>(.*?)</a>',
    re.S,
)
TAG_RE = re.compile(r"<[^>]+>")
COUNTER_RE = re.compile(r"(\d+)\s*-\s*(\d+)\s*de\s*([\d.]+)")


def parse_counter(document):
    match = COUNTER_RE.search(document)
    if not match:
        return {}
    return {
        "shown_start": int(match.group(1)),
        "shown_end": int(match.group(2)),
        "counter_total": int(match.group(3).replace(".", "")),
    }


def parse_html(document):
    ads = {}
    for url, ad_id, title_html in ANCHOR_RE.findall(document):
        key = f"olx:{ad_id}"
        if key in ads:
            continue
        title = " ".join(TAG_RE.sub(" ", title_html).split())
        ads[key] = {
            "id": key,
            "url": url,
            "title": html_lib.unescape(title),
        }
    return list(ads.values())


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
        description="Extrai anúncios de páginas de listagem da OLX usando o DOM do Lightpanda."
    )
    parser.add_argument("urls", nargs="*", help="URLs de listagem (aceita várias).")
    parser.add_argument(
        "--lightpanda",
        default=os.environ.get("LIGHTPANDA", "lightpanda"),
        help="Caminho do binário do Lightpanda (padrão: LIGHTPANDA ou PATH).",
    )
    parser.add_argument(
        "--from-html",
        action="append",
        default=[],
        metavar="PATH",
        help="Lê HTML local em vez de buscar (útil para testes).",
    )
    parser.add_argument(
        "--wait-ms",
        type=int,
        default=2000,
        help="Espera o DOM carregar antes do dump (padrão: 2000 ms).",
    )
    parser.add_argument("--pretty", action="store_true", help="JSON indentado.")
    args = parser.parse_args()

    if not args.urls and not args.from_html:
        parser.error("Informe ao menos uma URL ou --from-html.")

    pages = []
    ads = {}
    seen = set()

    if args.from_html:
        for path in args.from_html:
            with open(path, encoding="utf-8") as handle:
                document = handle.read()
            found = parse_html(document)
            counter = parse_counter(document)
            new = [ad for ad in found if ad["id"] not in seen]
            pages.append(
                {
                    "url": path,
                    "http_status": None,
                    "bot_challenge": None,
                    "ads": len(found),
                    "new_ads": len(new),
                    "repeat": bool(found) and not new,
                    **counter,
                }
            )
            for ad in new:
                seen.add(ad["id"])
                ads.setdefault(ad["id"], ad)
    else:
        results = fetch(args.urls, args.lightpanda, args.wait_ms)
        # Uma página pode voltar vazia por corrida de carregamento; tenta de novo sozinha.
        for attempt in range(2):
            empty = [result for result in results if not parse_html(result.get("content") or "")]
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

        for result in results:
            document = result.get("content") or ""
            found = parse_html(document)
            counter = parse_counter(document)
            new = [ad for ad in found if ad["id"] not in seen]
            pages.append(
                {
                    "url": result.get("url"),
                    "http_status": result.get("http_status"),
                    "bot_challenge": result.get("bot_challenge"),
                    "ads": len(found),
                    "new_ads": len(new),
                    "repeat": bool(found) and not new,
                    **counter,
                }
            )
            for ad in new:
                seen.add(ad["id"])
                ads.setdefault(ad["id"], ad)

    output = {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total": len(ads),
        "pages": pages,
        "ads": list(ads.values()),
    }
    json.dump(output, sys.stdout, ensure_ascii=False, indent=2 if args.pretty else None)
    print()

    if not ads:
        print(
            "Nenhum anúncio encontrado; a página pode ter bloqueio ou extração incompleta.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError, json.JSONDecodeError) as exc:
        print("Erro: " + str(exc), file=sys.stderr)
        sys.exit(1)
