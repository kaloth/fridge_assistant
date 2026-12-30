"""Finding stocked items by shop barcode."""

import unittest

from tests.hastubs import fake_hass, load_module

store_mod = load_module("store")
codes = load_module("codes")


class TestShopCodes(unittest.TestCase):
    def test_own_numbers_are_told_apart(self):
        for code in ("00389457", "0000000389457", "20012345", "2001234567893", "212345678901"):
            self.assertTrue(codes.is_shop_code(code), code)
        for code in ("5000000000017", "50184385", "7394376616501", "036000291452", ""):
            self.assertFalse(codes.is_shop_code(code), code)


class TestItemsForBarcode(unittest.TestCase):
    def setUp(self):
        self.store = store_mod.FridgeStore(fake_hass("en"))

    def add(self, name, **data):
        return self.store.add_item(self.store.build_item({"name": name, **data}))["id"]

    def find(self, code):
        return [i["id"] for i in self.store.items_for_barcode(code)]

    def test_soonest_date_first_and_undated_last(self):
        c = self.add("Milk", barcode="5000000000017")
        b = self.add("Milk", barcode="5000000000017", expiry_date="2027-02-01")
        a = self.add("Milk", barcode="5000000000017", expiry_date="2027-01-01")
        self.assertEqual(self.find("5000000000017"), [a, b, c])

    def test_barcode_learned_earlier_finds_new_packs_by_name(self):
        old = self.add("Oat Drink", barcode="5000000000024")
        self.store.complete_item(old, "eaten")
        new = self.add("Oat drink")
        self.add("Oat Drink", barcode="5000000000031")  # same name, other product
        self.assertEqual(self.find("5000000000024"), [new])

    def test_upc_and_ean_are_the_same_number(self):
        a = self.add("Mustard", barcode="041500000251")
        self.assertEqual(self.find("0041500000251"), [a])

    def test_unknown_or_empty_code_matches_nothing(self):
        self.add("Rice")
        self.assertEqual(self.find("5000000000048"), [])
        self.assertEqual(self.find(""), [])
        self.assertEqual(self.find("0000"), [])

    def test_started_pack_goes_before_an_unopened_one(self):
        self.add("Eggs", barcode="5000000000055", portions=2)
        used = self.add("Eggs", barcode="5000000000055", portions=2)
        self.store.consume_portion(used)
        self.assertEqual(self.find("5000000000055")[0], used)


if __name__ == "__main__":
    unittest.main()
