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


def fetch(urls, lightpanda):
    if not shutil.which(lightpanda) and not os.path.isfile(lightpanda):
        raise RuntimeError(
            "lightpanda não encontrado. macOS: "
            "`brew install lightpanda-io/browser/lightpanda`. "
            "Linux: https://github.com/lightpanda-io/browser/releases. "
            "Windows: use WSL ou um navegador com DevTools."
        )
    proc = subprocess.run(
        [lightpanda, "fetch", *urls, "--dump", "html", "--json"],
        capture_output=True,
        text=True,
    )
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
    parser.add_argument("--pretty", action="store_true", help="JSON indentado.")
    args = parser.parse_args()

    if not args.urls and not args.from_html:
        parser.error("Informe ao menos uma URL ou --from-html.")

    pages = []
    ads = {}

    if args.from_html:
        for path in args.from_html:
            with open(path, encoding="utf-8") as handle:
                found = parse_html(handle.read())
            pages.append({"url": path, "http_status": None, "bot_challenge": None, "ads": len(found)})
            for ad in found:
                ads.setdefault(ad["id"], ad)
    else:
        for result in fetch(args.urls, args.lightpanda):
            found = parse_html(result.get("content") or "")
            pages.append(
                {
                    "url": result.get("url"),
                    "http_status": result.get("http_status"),
                    "bot_challenge": result.get("bot_challenge"),
                    "ads": len(found),
                }
            )
            for ad in found:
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
