#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""List Amazon Brasil products from search pages using anyfetch."""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone

MD_LINK_RE = re.compile(
    r"\[([^\]]+)\]\((https://(?:www\.)?amazon\.com\.br/(?:[^)\s]*/)?(?:dp|gp/product)/([A-Z0-9]{10})(?:[/?#][^)\s]*)?)\)",
    re.I,
)
PRICE_RE = re.compile(r"R\\?\$\s*([0-9]{1,3}(?:\\?\.[0-9]{3})*|[0-9]+)(?:,([0-9]{2}))?")
COUNTER_RE = re.compile(r"(\d+\s*[-–]\s*\d+\s+de\s+(?:mais\s+de\s+)?[\d\.]+(?:\s+mil)?\s+resultados?)", re.I)
RATING_PREFIX_RE = re.compile(r"^\\?\(\s*[\d,\.]+\s*(?:mil)?\s*\\?\)$")


def configure_utf8():
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def _clean_text(text):
    text = text.replace("\\.", ".").replace("\\(", "(").replace("\\)", ")").replace("\\$", "$")
    return " ".join(text.split())


def _extract_price(text):
    match = PRICE_RE.search(text)
    if not match:
        return None
    whole = match.group(1).replace("\\.", "").replace(".", "")
    cents = match.group(2) or "00"
    try:
        value = float(f"{whole}.{cents}")
        return value if value > 0 else None
    except ValueError:
        return None


def _is_candidate_title(text):
    if not text or len(text) < 4:
        return False
    if text.startswith("![") or text.startswith("R$") or text.startswith("R\\$"):
        return False
    if RATING_PREFIX_RE.match(text):
        return False
    lower = text.lower()
    if lower.startswith(("ver opções", "mais opções", "adicionar ao carrinho")):
        return False
    return True


def parse_markdown(document):
    """Extract unique Amazon Brasil products (amazon:<ASIN>) from anyfetch markdown."""
    ads = {}
    for raw_label, _raw_url, raw_asin in MD_LINK_RE.findall(document):
        asin = raw_asin.upper()
        key = f"amazon:{asin}"
        label = _clean_text(raw_label)
        entry = ads.get(key)
        if entry is None:
            entry = {
                "id": key,
                "url": f"https://www.amazon.com.br/dp/{asin}",
                "title": "",
                "list_price": None,
            }
            ads[key] = entry

        if entry["list_price"] is None and ("R$" in raw_label or "R\\$" in raw_label):
            price = _extract_price(raw_label)
            if price is not None:
                entry["list_price"] = price

        if _is_candidate_title(label) and len(label) > len(entry["title"]):
            entry["title"] = label

    return list(ads.values())


def parse_counter(document):
    match = COUNTER_RE.search(document)
    return _clean_text(match.group(1)) if match else None


def resolve_anyfetch(binary):
    if os.path.isfile(binary):
        return [binary]
    found = shutil.which(binary)
    if not found:
        raise RuntimeError(
            "anyfetch não encontrado. Instale com `scripts/setup-deps.sh --install` "
            "(Linux/macOS) ou `scripts/setup-deps.ps1 -Install` / `npm install -g @aliasmode/anyfetch` (Windows)."
        )
    # No Windows, wrappers .cmd/.bat interpretam '&' em URLs como separador de comandos;
    # prefere o binário nativo .exe instalado dentro do pacote npm quando existir.
    if os.name == "nt" and found.lower().endswith((".cmd", ".bat")):
        npm_dir = os.path.dirname(found)
        pattern = os.path.join(
            npm_dir,
            "node_modules",
            "@aliasmode",
            "anyfetch",
            "node_modules",
            "@aliasmode",
            "anyfetch-win32-*",
            "anyfetch.exe",
        )
        matches = glob.glob(pattern)
        if matches:
            return [matches[0]]
    return [found]


def fetch(urls, anyfetch_bin, max_chars):
    command = [
        *resolve_anyfetch(anyfetch_bin),
        "fetch",
        *urls,
        "--format",
        "json",
        "--fresh",
        "--max-chars",
        str(max_chars),
    ]
    proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[:800])
    data = json.loads(proc.stdout)
    return data.get("pages", [data])


def main():
    parser = argparse.ArgumentParser(
        description="Extrai produtos de páginas de busca da Amazon Brasil usando anyfetch."
    )
    parser.add_argument("urls", nargs="*", help="URLs de listagem da Amazon Brasil (aceita várias).")
    parser.add_argument(
        "--anyfetch",
        default=os.environ.get("ANYFETCH", "anyfetch"),
        help="Caminho do binário do anyfetch (padrão: ANYFETCH ou PATH).",
    )
    parser.add_argument(
        "--from-markdown",
        action="append",
        default=[],
        metavar="PATH",
        help="Lê Markdown local em vez de buscar (útil para testes).",
    )
    parser.add_argument(
        "--from-json",
        action="append",
        default=[],
        metavar="PATH",
        help="Lê JSON salvo do anyfetch em vez de buscar (útil para testes).",
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=200000,
        help="Limite de caracteres por página no anyfetch (padrão: 200000).",
    )
    parser.add_argument("--pretty", action="store_true", help="JSON indentado.")
    args = parser.parse_args()

    if not args.urls and not args.from_markdown and not args.from_json:
        parser.error("Informe ao menos uma URL, --from-markdown ou --from-json.")

    pages = []
    ads = {}

    if args.from_markdown:
        for path in args.from_markdown:
            with open(path, encoding="utf-8-sig") as handle:
                content = handle.read()
            found = parse_markdown(content)
            pages.append(
                {
                    "url": path,
                    "http_status": None,
                    "counter": parse_counter(content),
                    "ads": len(found),
                }
            )
            for ad in found:
                ads.setdefault(ad["id"], ad)
    elif args.from_json:
        for path in args.from_json:
            with open(path, encoding="utf-8-sig") as handle:
                data = json.load(handle)
            for page in data.get("pages", [data]):
                content = page.get("content") or ""
                found = parse_markdown(content)
                pages.append(
                    {
                        "url": page.get("requested_url") or page.get("url") or path,
                        "http_status": page.get("status"),
                        "counter": parse_counter(content),
                        "ads": len(found),
                    }
                )
                for ad in found:
                    ads.setdefault(ad["id"], ad)
    else:
        results = fetch(args.urls, args.anyfetch, args.max_chars)
        for page in results:
            content = page.get("content") or ""
            found = parse_markdown(content)
            pages.append(
                {
                    "url": page.get("requested_url") or page.get("url"),
                    "http_status": page.get("status"),
                    "counter": parse_counter(content),
                    "ads": len(found),
                    "error": page.get("error"),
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
            "Nenhum produto encontrado; a página pode ter bloqueio, CAPTCHA ou extração incompleta.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    configure_utf8()
    try:
        sys.exit(main())
    except (RuntimeError, OSError, json.JSONDecodeError) as exc:
        print("Erro: " + str(exc), file=sys.stderr)
        sys.exit(1)
