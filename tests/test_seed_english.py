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

    def test_every_template_is_translated_and_only_texts_differ(self):
        texts = json.loads(store_mod.SEED_EN_PATH.read_text(encoding="utf-8"))
        self.assertEqual(set(texts), set(self.nl._seed))
        for tid, nl in self.nl._seed.items():
            en = self.en._seed[tid]
            for key in nl:
                if key not in ("name", "aliases", "notes"):
                    self.assertEqual(en[key], nl[key], tid)
            self.assertEqual(bool(en["notes"]), bool(nl["notes"]), tid)

    def test_dutch_is_unchanged(self):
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
