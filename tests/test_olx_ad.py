# SPDX-License-Identifier: MIT
import json
import unittest

from scripts.olx_ad import parse_ad

HTML = """
<script>
window.dataLayer = [{"page":{"pageType":"ad_detail","detail":{
  "list_id":1555180123,"price":"1200","category_id":19100,
  "zipcode":"41830600","sellerName":"Pedro",
  "olxPay":{"enabled":true,"paymentDiscount":{"discountedAdPriceValue":1164}},
  "olxDelivery":{"enabled":false,"isSellerPayingForShip":false}
}}}];
</script>
<script>
window.dataLayer.push({"event":"view_item","ecommerce":{"items":[{
  "item_name":"Placa de Video GTX 1080ti","item_variant":"Usado","price":"1200"
}]}});
</script>
"""


class OlxAdTest(unittest.TestCase):
    def test_parses_structured_fields(self):
        ad = parse_ad(HTML, "https://ba.olx.com.br/x/placa-1555180123")
        self.assertIsNotNone(ad)
        self.assertEqual(ad["id"], "olx:1555180123")
        self.assertEqual(ad["price"], 1200.0)
        self.assertEqual(ad["pix"], 1164.0)
        self.assertTrue(ad["olx_pay"])
        self.assertFalse(ad["olx_delivery"])
        self.assertFalse(ad["free_shipping"])
        self.assertEqual(ad["condition"], "usado")
        self.assertEqual(ad["title"], "Placa de Video GTX 1080ti")

    def test_does_not_expose_pii(self):
        ad = parse_ad(HTML, "https://ba.olx.com.br/x/placa-1555180123")
        serialized = json.dumps(ad, ensure_ascii=False)
        self.assertNotIn("41830600", serialized)
        self.assertNotIn("Pedro", serialized)

    def test_missing_datalayer(self):
        self.assertIsNone(parse_ad("<html><title>OLX</title></html>"))


if __name__ == "__main__":
    unittest.main()
