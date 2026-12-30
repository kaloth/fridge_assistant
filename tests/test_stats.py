"""Statistics: spend, waste and how long food lasts."""

import unittest
from datetime import timedelta

from tests.hastubs import fake_hass, load_module

store_mod = load_module("store")


def day(offset):
    return (store_mod.dt_util.now().date() + timedelta(days=offset)).isoformat()


class TestStats(unittest.TestCase):
    def setUp(self):
        self.store = store_mod.FridgeStore(fake_hass("en"))

    def add(self, name, price=None, added=0, **data):
        return self.store.add_item(self.store.build_item(
            {"name": name, "price": price, "added_date": day(added), **data}
        ))["id"]

    def test_empty(self):
        s = self.store.stats()
        self.assertEqual((s["packs"], s["spent"], s["wasted_percent"]), (0, 0, None))

    def test_totals_cover_live_and_finished_items_once(self):
        self.add("Milk", 2, order_ref="A", category="dairy")
        eggs = self.add("Eggs", 3, order_ref="A", category="eggs", portions=3)
        ham = self.add("Ham", 5, order_ref="A", category="meat")
        self.store.consume_portion(eggs, action="tossed")
        self.store.consume_portion(eggs, action="eaten")
        self.store.complete_item(ham, "tossed")
        s = self.store.stats()
        self.assertEqual((s["packs"], s["spent"], s["wasted"]), (3, 10, 6))
        self.assertEqual(s["wasted_percent"], 60)
        self.assertEqual(s["stock_value"], 3)  # the milk, and one egg of three
        self.assertEqual(s["by_order"][0]["packs"], 3)
        self.assertEqual([r["name"] for r in s["most_wasted"]], ["Ham", "Eggs"])
        self.assertEqual(sum(c["spent"] for c in s["by_category"]), 10)

    def test_order_splits_into_eaten_binned_and_left(self):
        eggs = self.add("Eggs", 3, order_ref="A", portions=3)
        self.store.consume_portion(eggs, action="tossed")
        self.store.consume_portion(eggs, action="eaten")
        flour = self.add("Flour 1kg", 2, order_ref="A")
        self.store.use_amount(flour, left=250, unit="g")
        self.store.complete_item(self.add("Ham", 5, order_ref="A"), "eaten")
        self.add("Tea", 4, order_ref="B")
        o = {r["order_ref"]: r for r in self.store.stats()["by_order"]}
        self.assertEqual((o["A"]["spent"], o["A"]["wasted"], o["A"]["left"]), (10, 1, 1.5))
        self.assertEqual(o["B"]["left"], 4)
        s = self.store.stats()
        self.assertEqual(sum(c["left"] for c in s["by_category"]), s["stock_value"])

    def test_period_is_by_date_added(self):
        self.add("Old", 9, added=-30)
        self.add("New", 1, added=-29)
        self.assertEqual(self.store.stats(30)["spent"], 1)
        self.assertEqual(self.store.stats()["spent"], 10)

    def test_unpriced_items_are_reported(self):
        self.add("Gift")
        s = self.store.stats()
        self.assertEqual((s["packs"], s["unpriced"], s["spent"]), (1, 1, 0))

    def test_lasts_needs_two_different_days_and_ignores_waste(self):
        for ago in (-3, -3):
            i = self.add("Tea", added=-10)
            self.store.complete_item(i, "eaten", finished_date=day(ago))
        for ago, action in ((-6, "eaten"), (-4, "eaten"), (-1, "tossed")):
            i = self.add("Bread", added=-10)
            self.store.complete_item(i, action, finished_date=day(ago))
        self.assertEqual(
            self.store.stats()["lasts"],
            [{"name": "Bread", "packs": 2, "average_days": 5.0}],
        )

    def test_has_order_checks_stock_and_history(self):
        i = self.add("Milk", order_ref="A")
        self.assertTrue(self.store.has_order("A"))
        self.store.complete_item(i, "eaten")
        self.assertTrue(self.store.has_order("A"))
        self.assertFalse(self.store.has_order("B"))


if __name__ == "__main__":
    unittest.main()
