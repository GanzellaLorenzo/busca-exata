# SPDX-License-Identifier: MIT
import unittest

from scripts.amazon_list import parse_counter, parse_markdown

MARKDOWN = """
## 1-48 de 204 resultados para \\"rtx 4060\\"

[PCYES GPU Rtx 4060 GDDR6 8GB Dual Fan](https://www.amazon.com.br/PCYES-4060-GDDR6/dp/B0HL124WVX/ref=sr_1_2?dib=abc&sr=8-2)
[R$ 3\\.039,05 R$ 3\\.199,00](https://www.amazon.com.br/PCYES-4060-GDDR6/dp/B0HL124WVX/ref=sr_1_2?dib=abc&sr=8-2)
[\\(1,1 mil\\)](https://www.amazon.com.br/PCYES-4060-GDDR6/dp/B0HL124WVX/ref=sr_1_2#customerReviews)

[Placa de Video MSI RTX 4060 Ventus 2X](https://www.amazon.com.br/Placa-MSI-Ventus/dp/B0C7W8GZMJ/ref=sr_1_3)
[Ver opções](https://www.amazon.com.br/Placa-MSI-Ventus/dp/B0C7W8GZMJ/ref=sr_1_3)

[Busca Amazon](https://www.amazon.com.br/s?k=rtx+4060&page=2)
[Outro site](https://www.amazon.com/Some-GPU/dp/B0AAAAAAAA)
"""


class AmazonListTest(unittest.TestCase):
    def test_parses_unique_products_and_canonical_urls(self):
        ads = parse_markdown(MARKDOWN)
        self.assertEqual(len(ads), 2)
        self.assertEqual(ads[0]["id"], "amazon:B0HL124WVX")
        self.assertEqual(ads[0]["url"], "https://www.amazon.com.br/dp/B0HL124WVX")
        self.assertEqual(ads[0]["title"], "PCYES GPU Rtx 4060 GDDR6 8GB Dual Fan")
        self.assertEqual(ads[0]["list_price"], 3039.05)

        self.assertEqual(ads[1]["id"], "amazon:B0C7W8GZMJ")
        self.assertEqual(ads[1]["url"], "https://www.amazon.com.br/dp/B0C7W8GZMJ")
        self.assertEqual(ads[1]["title"], "Placa de Video MSI RTX 4060 Ventus 2X")
        self.assertIsNone(ads[1]["list_price"])

    def test_parses_counter(self):
        self.assertEqual(parse_counter(MARKDOWN), "1-48 de 204 resultados")

    def test_ignores_search_and_non_br_urls(self):
        md = (
            "[Busca](https://www.amazon.com.br/s?k=rtx+4060)\n"
            "[US](https://www.amazon.com/dp/B0C7W8GZMJ)\n"
        )
        self.assertEqual(parse_markdown(md), [])

    def test_parses_direct_dp_and_gp_product_urls(self):
        md = (
            "[RTX 4060 Direta](https://www.amazon.com.br/dp/B0HL124WVX)\n"
            "[RTX 4060 GP](https://www.amazon.com.br/gp/product/B0C7W8GZMJ?th=1)\n"
        )
        ads = parse_markdown(md)
        self.assertEqual(len(ads), 2)
        self.assertEqual(ads[0]["id"], "amazon:B0HL124WVX")
        self.assertEqual(ads[0]["url"], "https://www.amazon.com.br/dp/B0HL124WVX")
        self.assertEqual(ads[0]["title"], "RTX 4060 Direta")
        self.assertEqual(ads[1]["id"], "amazon:B0C7W8GZMJ")
        self.assertEqual(ads[1]["url"], "https://www.amazon.com.br/dp/B0C7W8GZMJ")
        self.assertEqual(ads[1]["title"], "RTX 4060 GP")


if __name__ == "__main__":
    unittest.main()
