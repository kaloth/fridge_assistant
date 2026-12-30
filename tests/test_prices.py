"""Prices, waste cost, stock listing and backdated history."""

import unittest
from datetime import timedelta

from tests.hastubs import fake_hass, load_module

store_mod = load_module("store")


def make_store():
    store = store_mod.FridgeStore(fake_hass("en"))
    store._seed = store._read_seed()
    return store


def add(store, **data):
    return store.add_item(store.build_item({"location": "fridge", **data}))


def day(offset):
    return (store_mod.dt_util.now().date() + timedelta(days=offset)).isoformat()


class TestPrices(unittest.TestCase):
    def test_new_fields_are_stored_and_bad_values_dropped(self):
        store = make_store()
        item = add(store, name="Salmon", price="4.5", order_ref="138", date_type="use_by")
        self.assertEqual(
            (item["price"], item["order_ref"], item["date_type"]), (4.5, "138", "use_by")
        )
        bad = add(store, name="X", price="nan", date_type="whenever")
        self.assertIsNone(bad["price"])
        self.assertIsNone(bad["date_type"])

    def test_update_keeps_price_on_bad_value_and_clears_on_none(self):
        store = make_store()
        item = add(store, name="Salmon", price=4.5)
        store.update_item(item["id"], {"price": -1})
        self.assertEqual(item["price"], 4.5)
        store.update_item(item["id"], {"price": None})
        self.assertIsNone(item["price"])

    def test_waste_is_split_by_portion_without_double_counting(self):
        store = make_store()
        item = add(store, name="Rocket", price=1.2, portions=4)
        events = [
            store.consume_portion(item["id"], action="tossed")["event"],
            store.consume_portion(item["id"], action="eaten")["event"],
            store.complete_item(item["id"], "tossed"),
        ]
        self.assertEqual([store_mod.wasted_cost(e) for e in events], [0.3, 0, 0.6])

    def test_last_tossed_portion_counts_once(self):
        store = make_store()
        item = add(store, name="Rocket", price=3, portions=2)
        costs = [
            store_mod.wasted_cost(store.consume_portion(item["id"], action="tossed")["event"])
            for _ in range(2)
        ]
        self.assertEqual(costs, [1.5, 1.5])

    def test_unpriced_waste_is_unknown_not_zero(self):
        store = make_store()
        item = add(store, name="Rocket")
        self.assertIsNone(store_mod.wasted_cost(store.complete_item(item["id"], "tossed")))


class TestListItems(unittest.TestCase):
    def test_order_and_filters(self):
        store = make_store()
        add(store, name="Sugar", location="pantry", estimate_expiry=False)
        add(store, name="Salmon", expiry_date=day(5), category="fish", photo="x")
        add(store, name="Rocket", expiry_date=day(-1))
        rows = store.list_items()
        self.assertEqual([r["name"] for r in rows], ["Rocket", "Salmon", "Sugar"])
        self.assertNotIn("photo", rows[1])
        names = lambda **kw: [r["name"] for r in store.list_items(**kw)]
        self.assertEqual(names(expiring_within_days=2), ["Rocket"])
        self.assertEqual(names(search="SALM"), ["Salmon"])
        self.assertEqual(names(category="fish"), ["Salmon"])
        self.assertEqual(names(location="pantry"), ["Sugar"])


class TestDates(unittest.TestCase):
    def test_estimate_can_be_turned_off(self):
        store = make_store()
        tpl = next(
            t for t in store.all_templates() if store.shelf_life_days(t, "fridge")
        )
        guess = add(store, name=tpl["name"], template_id=tpl["id"])
        self.assertIsNotNone(guess["expiry_date"])
        plain = add(store, name=tpl["name"], template_id=tpl["id"], estimate_expiry=False)
        self.assertIsNone(plain["expiry_date"])

    def test_backdated_events_are_filed_in_date_order(self):
        store = make_store()
        ids = [add(store, name=n)["id"] for n in ("now", "older", "old")]
        store.complete_item(ids[0], "eaten")
        store.complete_item(ids[1], "eaten", finished_date=day(-5))
        store.complete_item(ids[2], "eaten", finished_date=day(-2))
        self.assertEqual(
            [e["item"]["name"] for e in store.history], ["now", "old", "older"]
        )
        self.assertTrue(store.history[2]["ts"].startswith(day(-5)))

    def test_backdated_portion(self):
        store = make_store()
        item = add(store, name="Eggs", portions=2)
        store.consume_portion(item["id"], finished_date=day(-3))
        event = store.consume_portion(item["id"], finished_date=day(-1))["event"]
        self.assertTrue(event["ts"].startswith(day(-1)))
        self.assertTrue(store.history[1]["ts"].startswith(day(-3)))


if __name__ == "__main__":
    unittest.main()
