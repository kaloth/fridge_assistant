"""Life on arrival: days left on the pack when it was delivered."""

import unittest

from tests.hastubs import fake_hass, load_module

store_mod = load_module("store")


class TestArrival(unittest.TestCase):
    def setUp(self):
        self.store = store_mod.FridgeStore(fake_hass("en"))

    def add(self, name, added, expiry, **extra):
        return self.store.add_item(self.store.build_item(
            {"name": name, "added_date": added, "expiry_date": expiry, **extra}))

    def rows(self):
        return {r["name"]: r for r in self.store.life_on_arrival()}

    def test_average_over_deliveries_in_stock_and_finished(self):
        a = self.add("Milk 1L", "2026-12-01", "2026-12-07", date_type="use_by")
        self.store.complete_item(a["id"], "eaten")
        self.add("Milk", "2026-12-10", "2026-12-20")
        self.add("Milk", "2026-12-10", "2026-12-20")
        (r,) = self.store.life_on_arrival()
        self.assertEqual(
            (r["name"], r["deliveries"], r["packs"], r["average_days"], r["shortest"], r["longest"], r["date_type"]),
            ("Milk", 2, 3, 8.7, 6, 10, "use_by"))
        self.assertEqual([p["date"] for p in r["points"]], ["2026-12-10", "2026-12-01"])

    def test_freezing_keeps_the_date_of_the_pack(self):
        i = self.add("Pizza", "2026-12-01", "2026-12-08")
        self.store.update_item(i["id"], {"location": "freezer", "expiry_date": None})
        self.assertEqual(self.rows()["Pizza"]["average_days"], 7)
        # Thawed with a new date: still what it had on arrival.
        self.store.update_item(i["id"], {"location": "fridge", "expiry_date": "2027-02-02"})
        self.assertEqual(self.rows()["Pizza"]["average_days"], 7)

    def test_a_bought_dish_counts(self):
        self.add("Pizza", "2026-12-01", "2026-12-08", kind="dish", price=3)
        self.assertEqual(self.rows()["Pizza"]["average_days"], 7)

    def test_a_corrected_date_counts(self):
        i = self.add("Ham", "2026-12-01", "2026-12-30")
        self.store.update_item(i["id"], {"expiry_date": "2026-12-05"})
        self.assertEqual(self.rows()["Ham"]["average_days"], 4)

    def test_estimates_leftovers_and_undated_food_are_left_out(self):
        self.add("Ham", "2026-12-01", "2026-12-05", expiry_source="template")
        self.add("Soup", "2026-12-01", "2026-12-03", kind="dish")
        self.add("Chicken", "2026-12-01", "2026-12-03", kind="dish", order_ref="1", portions=2)
        self.add("Rice", "2026-12-01", None, estimate_expiry=False)
        self.assertEqual(self.store.life_on_arrival(), [])


if __name__ == "__main__":
    unittest.main()
