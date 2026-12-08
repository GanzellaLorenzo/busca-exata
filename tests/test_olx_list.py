# SPDX-License-Identifier: MIT
import unittest

from scripts.olx_list import parse_counter, parse_html

HTML = """
<a href="https://sp.olx.com.br/sao-paulo-e-regiao/informatica/placas-de-video/rtx-3060-12gb-1559430792">
  <h2 class="olx-adcard__title">RTX 3060 12GB</h2>
</a>
<a href="https://sp.olx.com.br/sao-paulo-e-regiao/informatica/placas-de-video/rtx-3060-12gb-1559430792">
  <h2>RTX 3060 12GB duplicado</h2>
</a>
<a href="https://rj.olx.com.br/rio-de-janeiro-e-regiao/informatica/placas-de-video/placa-1559280127">
  <h2>Placa &amp; Cia</h2>
</a>
<a href="https://www.olx.com.br/anuncios/rtx-3060">página de listagem</a>
"""


class OlxListTest(unittest.TestCase):
    def test_parses_unique_ads(self):
        ads = parse_html(HTML)
        self.assertEqual(len(ads), 2)
        self.assertEqual(ads[0]["id"], "olx:1559430792")
        self.assertEqual(ads[0]["title"], "RTX 3060 12GB")
        self.assertEqual(ads[1]["id"], "olx:1559280127")
        self.assertEqual(ads[1]["title"], "Placa & Cia")

    def test_ignores_listing_urls(self):
        ads = parse_html('<a href="https://www.olx.com.br/anuncios/rtx-3060">listagem</a>')
        self.assertEqual(ads, [])

    def test_ignores_other_domains(self):
        ads = parse_html(
            '<a href="https://sp.mercadolivre.com.br/anuncio/rtx-3060-1559430792">fora</a>'
        )
        self.assertEqual(ads, [])

    def test_parses_counter(self):
        self.assertEqual(
            parse_counter("1 - 50 de 1.234 resultados"),
            {"shown_start": 1, "shown_end": 50, "counter_total": 1234},
        )

    def test_counter_absent(self):
        self.assertEqual(parse_counter("sem contador"), {})


if __name__ == "__main__":
    unittest.main()
