from concurrent.futures import ThreadPoolExecutor
import os
import tempfile
import unittest
from unittest.mock import patch

from campus import sites


class SitesTest(unittest.TestCase):
    spec = {"nodes": [{"id": "s1", "site": "norte", "ip": "192.0.2.1"}, {"id": "s2", "ip": "192.0.2.2"}]}
    data = {"sites": [{"id": k, "name": k.title()} for k in ("norte", "sul", "vazio")],
            "default_site": "sul", "assignments": {"s2": "sul"}}

    def test_keeps_empty_site_and_target_identity(self):
        assigned = sites.parse(self.spec, self.data)
        self.assertEqual(["norte", "sul"], [node["site"] for node in assigned["nodes"]])
        self.assertEqual("sul", assigned["default_site"])
        self.assertEqual(3, len(assigned["sites"]))
        self.assertEqual(["192.0.2.1", "192.0.2.2"], [node["ip"] for node in assigned["nodes"]])
        self.assertNotIn("site", self.spec["nodes"][1])

    def test_rejects_unregistered_targets_fields_and_sites(self):
        for bad in ({"assignments":{"outro":"norte"}}, {"default_site":"outro"},
                    {"assignments":{"s1":"outro"}}, {"ip":"192.0.2.9"}, {"sites":[self.data["sites"][0]] * 2}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                sites.parse(self.spec, dict(self.data, **bad))

    def test_parallel_creation_deduplicates_and_keeps_the_other_site(self):
        spec = sites.parse(self.spec, self.data)
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, CAMPUS_STATE_DIR=root))

        def create_site(name):
            try:
                return sites.create(spec, name)
            except sites.Conflict:
                return None

        with ThreadPoolExecutor() as workers:
            created = list(workers.map(create_site, ("Novos enlaces", "novos enlaces", "Site extra")))
        self.assertEqual(sum(record is None for record in created), 1)
        self.assertCountEqual([record for record in created if record is not None], sites.registered(spec))

    def test_removed_site_does_not_move_target_to_another_site(self):
        assigned = sites.parse(self.spec, {"sites":[self.data["sites"][1]]})
        self.assertEqual([None, None], [node["site"] for node in assigned["nodes"]])
