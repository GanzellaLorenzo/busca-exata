# SPDX-License-Identifier: MIT
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ranking.py"


def run(payload):
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(payload),
        text=True,
        encoding="utf-8",
        capture_output=True,
    )


BASE = {
    "criterio": "anunciado",
    "observacoes": [
        {
            "id": "olx:123",
            "url": "https://sp.olx.com.br/anuncio/gtx-1080-ti-123",
            "modelo": "GTX 1080 Ti",
            "status": "confirmado",
            "precos": {"anunciado": 1500},
            "verificado_em": "2026-12-08T15:42:00-03:00",
            "evidencia": "página do anúncio",
            "condicao": "usado",
        },
        {
            "id": "olx:456",
            "url": "https://rj.olx.com.br/anuncio/gtx-1080-ti-456",
            "modelo": "GTX 1080 Ti",
            "status": "confirmado",
            "precos": {"anunciado": 1200},
            "verificado_em": "2026-12-08T15:43:00-03:00",
            "evidencia": "página do anúncio",
            "condicao": "usado",
        },
    ],
}


class RankingTest(unittest.TestCase):
    def test_orders_by_price_and_formats(self):
        result = run(BASE)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual([row["id"] for row in data["ranking"]], ["olx:456", "olx:123"])
        self.assertEqual(data["ranking"][0]["preco"], "1200.00")

    def test_latest_observation_wins(self):
        payload = json.loads(json.dumps(BASE))
        payload["observacoes"].append(
            {
                "id": "olx:456",
                "url": "https://rj.olx.com.br/anuncio/gtx-1080-ti-456",
                "modelo": "GTX 1080 Ti",
                "status": "esgotado",
                "precos": {"anunciado": 1200},
                "verificado_em": "2026-12-08T15:44:00-03:00",
                "evidencia": "revalidação",
            }
        )
        result = run(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual([row["id"] for row in data["ranking"]], ["olx:123"])
        self.assertIn("olx:456", [row["id"] for row in data["excluidos"]])

    def test_excluded_keeps_details(self):
        payload = json.loads(json.dumps(BASE))
        payload["observacoes"][1]["status"] = "pendente"
        result = run(payload)
        data = json.loads(result.stdout)
        excluded = data["excluidos"][0]
        self.assertEqual(excluded["id"], "olx:456")
        self.assertEqual(excluded["motivo"], "pendente")
        self.assertEqual(excluded["detalhes"]["modelo"], "GTX 1080 Ti")

    def test_excluded_with_float_price(self):
        payload = json.loads(json.dumps(BASE))
        payload["observacoes"][1]["status"] = "pendente"
        payload["observacoes"][1]["precos"]["anunciado"] = 1200.0
        result = run(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["excluidos"][0]["detalhes"]["precos"]["anunciado"], 1200.0)

    def test_requires_canonical_id(self):
        payload = json.loads(json.dumps(BASE))
        payload["observacoes"][0]["id"] = "123"
        result = run(payload)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("olx:<digitos>", result.stderr)

    def test_rejects_non_olx_domain(self):
        payload = json.loads(json.dumps(BASE))
        payload["observacoes"][0]["url"] = "https://sp.mercadolivre.com.br/anuncio/gtx-1080-ti-123"
        result = run(payload)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("OLX", result.stderr)

    def test_requires_id_matching_url(self):
        payload = json.loads(json.dumps(BASE))
        payload["observacoes"][0]["url"] = "https://sp.olx.com.br/anuncio/gtx-1080-ti-999"
        result = run(payload)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("não confere", result.stderr)

    def test_rejects_listing_url(self):
        payload = json.loads(json.dumps(BASE))
        payload["observacoes"][0]["url"] = "https://www.olx.com.br/anuncios/gtx-1080-ti"
        result = run(payload)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("terminar no ID", result.stderr)

    def test_rejects_duplicate_timestamp(self):
        payload = json.loads(json.dumps(BASE))
        payload["observacoes"].append(dict(payload["observacoes"][0]))
        result = run(payload)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("mesmo id e horário", result.stderr)

    def test_ranks_amazon_and_olx_together(self):
        payload = json.loads(json.dumps(BASE))
        payload["observacoes"].append(
            {
                "id": "amazon:B0C7W8GZMJ",
                "url": "https://www.amazon.com.br/Placa-MSI-RTX-4060/dp/B0C7W8GZMJ",
                "modelo": "RTX 4060 8GB MSI",
                "status": "confirmado",
                "precos": {"anunciado": 1100},
                "verificado_em": "2026-12-08T15:45:00-03:00",
                "evidencia": "anyfetch fetch --fresh na Amazon Brasil",
                "condicao": "novo",
            }
        )
        result = run(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(
            [(row["id"], row["fonte"]) for row in data["ranking"]],
            [
                ("amazon:B0C7W8GZMJ", "amazon"),
                ("olx:456", "olx"),
                ("olx:123", "olx"),
            ],
        )

    def test_accepts_amazon_gp_product_url(self):
        payload = {
            "criterio": "anunciado",
            "observacoes": [
                {
                    "id": "amazon:B0F8PHNDVG",
                    "url": "https://www.amazon.com.br/gp/product/B0F8PHNDVG",
                    "modelo": "RTX 4060 Galax",
                    "status": "confirmado",
                    "precos": {"anunciado": 2199.9},
                    "verificado_em": "2026-12-08T15:46:00-03:00",
                    "evidencia": "página do produto",
                }
            ],
        }
        result = run(payload)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["ranking"][0]["fonte"], "amazon")
        self.assertEqual(data["ranking"][0]["preco"], "2199.90")

    def test_rejects_non_amazon_domain_for_amazon_id(self):
        payload = {
            "criterio": "anunciado",
            "observacoes": [
                {
                    "id": "amazon:B0C7W8GZMJ",
                    "url": "https://www.amazon.com/dp/B0C7W8GZMJ",
                    "modelo": "RTX 4060",
                    "status": "confirmado",
                    "precos": {"anunciado": 1100},
                    "verificado_em": "2026-12-08T15:45:00-03:00",
                    "evidencia": "página",
                }
            ],
        }
        result = run(payload)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Amazon Brasil", result.stderr)

    def test_rejects_amazon_listing_url(self):
        payload = {
            "criterio": "anunciado",
            "observacoes": [
                {
                    "id": "amazon:B0C7W8GZMJ",
                    "url": "https://www.amazon.com.br/s?k=rtx+4060",
                    "modelo": "RTX 4060",
                    "status": "confirmado",
                    "precos": {"anunciado": 1100},
                    "verificado_em": "2026-12-08T15:45:00-03:00",
                    "evidencia": "listagem",
                }
            ],
        }
        result = run(payload)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("/dp/<ASIN>", result.stderr)

    def test_rejects_amazon_id_mismatch(self):
        payload = {
            "criterio": "anunciado",
            "observacoes": [
                {
                    "id": "amazon:B0C7W8GZMJ",
                    "url": "https://www.amazon.com.br/dp/B0F8PHNDVG",
                    "modelo": "RTX 4060",
                    "status": "confirmado",
                    "precos": {"anunciado": 1100},
                    "verificado_em": "2026-12-08T15:45:00-03:00",
                    "evidencia": "página",
                }
            ],
        }
        result = run(payload)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("não confere", result.stderr)


if __name__ == "__main__":
    unittest.main()
