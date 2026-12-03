"""O catálogo aceita apenas metadados declarados; não guarda parâmetros de conexão."""
import json
import unittest

from campus.catalog import parse


class CatalogTest(unittest.TestCase):
    target = {"id":"core-01", "name":"CORE-01", "ip":"192.0.2.1"}
    base = {"id":"rack-a", "name":"Acesso do laboratório", "ip":"2001:db8::a",
            "role":"access", "platform":"Modelo declarado"}

    def test_metadata_only_and_normalized_ip(self):
        records = parse(json.dumps([dict(self.base, ip="2001:0db8:0:0::a")]), [self.target])
        self.assertEqual("catalog:rack-a", records[0]["id"])
        self.assertEqual("2001:db8::a", records[0]["ip"])
        self.assertIsNone(records[0]["serial_declared"])
        self.assertNotIn("status", records[0])

    def test_reject_collisions_and_connection_fields(self):
        variants = [dict(self.base, id="CORE-01"), dict(self.base, name="CoRe-01"),
                    dict(self.base, ip=self.target["ip"]), dict(self.base, ip="site.invalid"),
                    dict(self.base, role=""), dict(self.base, username="declared"),
                    dict(self.base, status="online"), dict(self.base, serial_declared=[])]
        for bad in variants:
            with self.subTest(record=bad), self.assertRaises(ValueError):
                parse(json.dumps([bad]), [self.target])
        with self.assertRaises(ValueError):
            parse(json.dumps([self.base, dict(self.base, id="outro", name="outro")]), [])
        with self.assertRaises(ValueError):
            parse(json.dumps([self.base] * 1001), [])
