"""Amounts with units, using part of a pack, and what that does to waste."""

import unittest

from tests.hastubs import fake_hass, load_module

amounts = load_module("amounts")
store_mod = load_module("store")


class TestReading(unittest.TestCase):
    def test_text(self):
        for text, want in {
            "500g": (500, "g"), "Milk 2 ltr": (2, "l"), "Carrots 1,5 kg": (1.5, "kg"),
            "Eggs (15 pack)": (15, "units"), "Tea (20 bags)": (20, "units"),
            "Chicken (2 pack) 320g": (320, "g"), "Beer (4 pack) 440ml": (1760, "ml"),
            "6 x 330ml": (1980, "ml"), "Wine 75cl": (750, "ml"),
        }.items():
            self.assertEqual(amounts.parse_amount(text), want, text)
        for text in ("Mango", "50/50 bread", "7up", "Juice 100%", "0g", "", None):
            self.assertIsNone(amounts.parse_amount(text), text)

    def test_product_name(self):
        for text, want in {
            "Thyme 20g": "Thyme", "Thyme": "Thyme", "Bananas (5 pack)": "Bananas",
            "Chicken (2 pack) 320g": "Chicken", "Kingsmill 50/50 Bread 800g": "Kingsmill 50/50 Bread",
            "Tea (20 bags)": "Tea", "500g": "500g", "Cola 6 x 330ml": "Cola", None: "",
        }.items():
            self.assertEqual(amounts.product_name(text), want, text)

    def test_unit_suits_the_food(self):
        for args, want in {
            ("eggs", "Eggs"): "units", ("dairy", "Semi skimmed milk"): "l",
            ("dairy", "Cheddar"): "g", ("drinks", "Orange"): "l", ("meat", "Mince"): "g",
        }.items():
            self.assertEqual(amounts.default_unit(*args), want, args)

    def test_format(self):
        for args, want in {
            (0.5, "kg"): "500 g", (2.27, "l"): "2.27 L", (0.25, "l"): "250 ml",
            (1, "units"): "1 unit", (12, "units"): "12 units", (500, "g"): "500 g",
        }.items():
            self.assertEqual(amounts.format_amount(*args), want)


class TestStore(unittest.TestCase):
    def setUp(self):
        self.store = store_mod.FridgeStore(fake_hass("en"))

    def add(self, name="Potatoes 2kg", **data):
        return self.store.add_item(self.store.build_item({"name": name, **data}))

    def waste(self):
        return sum(store_mod.wasted_cost(e) or 0 for e in self.store.history)

    def test_amount_comes_from_the_name_unless_given(self):
        i = self.add()
        self.assertEqual((i["amount"], i["unit"], i["amount_left"]), (2, "kg", None))
        i = self.add(amount=1.5, unit="kg")
        self.assertEqual((i["amount"], i["unit"]), (1.5, "kg"))
        i = self.add(name="Milk", amount="2")
        self.assertEqual((i["amount"], i["unit"]), (2, "l"))
        self.assertIsNone(self.add(amount=None)["amount"])

    def test_quantity_and_amount_are_one_thing(self):
        i = self.add(name="Chives", quantity="20g")
        self.assertEqual((i["amount"], i["unit"], i["quantity"]), (20, "g", None))
        i = self.add(name="Soup", quantity="2 containers")
        self.assertEqual((i["amount"], i["quantity"]), (None, "2 containers"))
        self.store.update_item(i["id"], {"quantity": "500 ml"})
        self.assertEqual((i["amount"], i["unit"], i["quantity"]), (500, "ml", None))
        self.store.update_item(i["id"], {"quantity": "2 tubs", "amount": None})
        self.assertEqual((i["amount"], i["quantity"]), (None, "2 tubs"))
        i = self.add(name="Yoghurt", quantity="2 x 125g tubs")
        self.assertEqual((i["amount"], i["quantity"]), (250, "2 x 125g tubs"))
        i = self.add(name="Cans", quantity="2 pack", amount=500, unit="g")
        self.assertEqual((i["amount"], i["quantity"]), (500, "2 pack"))

    def test_use_some_then_the_rest(self):
        i = self.add(price=2)
        r = self.store.use_amount(i["id"], left=500, unit="g")
        self.assertEqual((r["completed"], i["amount_left"], r["event"]["amount"]), (False, 0.5, 1.5))
        self.assertEqual(self.store.stats()["stock_value"], 0.5)
        r = self.store.use_amount(i["id"], used=0.1, action="tossed")
        self.assertEqual(i["amount_left"], 0.4)
        self.assertAlmostEqual(self.waste(), 0.1)
        self.assertTrue(self.store.use_amount(i["id"], left=0)["completed"])
        self.assertAlmostEqual(self.waste(), 0.1)

    def test_binning_a_started_pack_only_costs_what_was_left(self):
        for finish in (
            lambda i: self.store.complete_item(i["id"], "tossed"),
            lambda i: self.store.consume_portion(i["id"], action="tossed"),
            lambda i: self.store.use_amount(i["id"], left=0, action="tossed"),
        ):
            self.setUp()
            i = self.add(price=4)
            self.store.use_amount(i["id"], left=0.5)
            finish(i)
            self.assertEqual(self.waste(), 1)
            self.assertEqual(self.store.stats()["wasted"], 1)

    def test_undo(self):
        i = self.add()
        a = self.store.use_amount(i["id"], used=0.5)["event"]["id"]
        b = self.store.use_amount(i["id"], used=0.5)["event"]["id"]
        self.store.restore_item(a)
        self.assertEqual(i["amount_left"], 1.5)
        self.store.update_item(i["id"], {"amount": 2000, "unit": "g"})
        self.store.restore_item(b)  # logged in kg, the item is in g now
        self.assertIsNone(i["amount_left"])
        self.store.use_amount(i["id"], left=300)
        done = self.store.use_amount(i["id"], left=0)["event"]["id"]
        self.assertEqual(self.store.restore_item(done)["amount_left"], 300)

    def test_errors_change_nothing(self):
        i = self.add()
        for kw in ({"used": 3}, {"left": 2}, {"left": 5}, {"used": 0}, {}, {"left": 1, "unit": "ml"}):
            self.assertEqual(self.store.use_amount(i["id"], **kw), "bad_amount", kw)
        self.assertEqual(self.store.use_amount(self.add("Mango")["id"], left=1), "no_amount")
        self.assertEqual(self.store.use_amount(self.add(portions=2)["id"], left=1), "has_portions")
        self.assertEqual(self.store.history, [])

    def test_editing(self):
        i = self.add()
        self.store.update_item(i["id"], {"amount_left": 0.5})
        self.store.update_item(i["id"], {"name": "Spuds", "amount": 2, "unit": "kg"})
        self.assertEqual(i["amount_left"], 0.5)
        self.store.update_item(i["id"], {"amount": "junk"})
        self.assertEqual(i["amount"], 2)
        self.store.update_item(i["id"], {"amount": 12, "unit": "units"})
        self.assertIsNone(i["amount_left"])
        self.store.update_item(i["id"], {"amount": None, "unit": None})
        self.assertEqual((i["amount"], i["unit"]), (None, None))

    def test_portions_share_the_amount(self):
        i = self.add(portions=4)
        self.store.consume_portion(i["id"])
        self.assertEqual(self.store.list_items()[0]["amount_left"], 1.5)


if __name__ == "__main__":
    unittest.main()
