"""The built-in templates in English."""

import json
import unittest

from tests.hastubs import fake_hass, load_module

store_mod = load_module("store")


def make_store(language):
    store = store_mod.FridgeStore(fake_hass(language))
    store._seed = store._read_seed()
    return store


class TestEnglishSeed(unittest.TestCase):
    def setUp(self):
        self.en, self.nl = make_store("en"), make_store("nl")

    def test_every_template_is_translated(self):
        texts = json.loads(store_mod.SEED_EN_PATH.read_text(encoding="utf-8"))
        self.assertEqual(set(texts), set(self.nl._seed))
        for tid, nl in self.nl._seed.items():
            en = self.en._seed[tid]
            for key in nl:
                if key not in ("name", "aliases", "notes", "shelf_life"):
                    self.assertEqual(en[key], nl[key], tid)
            self.assertEqual(bool(en["notes"]), bool(nl["notes"]), tid)

    def test_shelf_life_is_only_ever_shorter_than_the_source(self):
        for tid, nl in self.nl._seed.items():
            en = self.en._seed[tid]["shelf_life"]
            self.assertEqual(set(en), set(nl["shelf_life"]), tid)
            for loc, days in nl["shelf_life"].items():
                self.assertLessEqual(en[loc] or 0, days or 0, (tid, loc))

    def test_uk_storage_advice(self):
        def fridge(name):
            return self.en.match_template(name)["shelf_life"]["fridge"]

        for name in ("cooked rice", "fried rice"):
            self.assertEqual(fridge(name), 1, name)
        for name in ("leftovers", "curry", "soup", "cooked chicken", "boiled eggs"):
            self.assertEqual(fridge(name), 2, name)
        limits = {"meat": 90, "vegetables": 120, "fruit": 120, "bread_bakery": 120}
        for tpl in self.en._seed.values():
            cap = limits.get(tpl["category"])
            if cap:
                self.assertLessEqual(tpl["shelf_life"]["freezer"] or 0, cap, tpl["name"])

    def test_dutch_is_unchanged(self):
        self.assertEqual(self.nl._seed["rijst-gekookt"]["shelf_life"]["fridge"], 3)
        self.assertEqual(self.nl._seed["melk"]["name"], "Melk")

    def test_every_name_and_alias_finds_its_own_template(self):
        for tid, tpl in self.en._seed.items():
            for text in [tpl["name"], *tpl["aliases"]]:
                match = self.en.match_template(text)
                self.assertEqual(match and match["id"], tid, text)

    def test_raw_and_cooked_are_kept_apart(self):
        self.assertEqual(self.en.match_template("cooked chicken")["id"], "kip-gebraden")
        self.assertEqual(self.en.match_template("raw chicken")["id"], "kipfilet-rauw")

    def test_exclusions_work_in_english(self):
        self.assertIsNone(self.en.match_template("bolognese without pasta"))


if __name__ == "__main__":
    unittest.main()
