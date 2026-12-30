"""Price history: like with like, and the index over the years."""

import unittest

from tests.hastubs import fake_hass, load_module

prices = load_module("prices")
store_mod = load_module("store")


def buy(day, name, price, amount=None, unit=None):
    return {"added_date": day, "name": name, "price": price, "amount": amount, "unit": unit}


class TestHistory(unittest.TestCase):
    def product(self, *rows):
        return prices.price_history(list(rows))["products"]

    def test_smaller_pack_for_the_same_price_is_dearer(self):
        (p,) = self.product(
            buy("2020-01-01", "Pizza 362g", 1.5, 362, "g"),
            buy("2024-01-01", "Pizza", 1.5, 339, "g"),
        )
        self.assertEqual((p["first_price"], p["last_price"], p["change"]), (1.4, 1.5, 6.8))
        self.assertEqual((p["first_year"], p["last_year"], p["times"]), (2020, 2024, 2))

    def test_a_much_bigger_pack_is_another_product(self):
        self.assertEqual(self.product(
            buy("2020-01-01", "Cheddar", 2, 350, "g"),
            buy("2024-01-01", "Cheddar", 5, 0.55, "kg"),
        ), [])

    def test_kilos_and_grams_go_together(self):
        (p,) = self.product(
            buy("2020-01-01", "Rice", 2, 1, "kg"), buy("2021-01-01", "rice", 3, 1000, "g"))
        self.assertEqual(p["change"], 50)

    def test_unpriced_and_undated_items_are_left_out(self):
        self.assertEqual(prices.from_items(
            [buy("2020-01-01", "A", None), buy(None, "A", 1), buy("x", "A", 1)]), [])

    def test_index_finds_the_rise_with_gaps_in_the_data(self):
        level = {2020: 1.0, 2021: 1.1, 2022: 1.32}
        rows = [
            buy(f"{y}-05-01", f"Item {n}", (n + 1) * level[y])
            for n in range(30) for y in level if (n + y) % 3  # each skips a year
        ]
        self.assertEqual(
            [(i["year"], i["index"]) for i in prices.price_index(prices.from_items(rows))],
            [(2020, 100.0), (2021, 110.0), (2022, 132.0)])

    def test_index_needs_enough_products(self):
        self.assertEqual(prices.price_index(prices.from_items(
            [buy(f"{y}-01-01", "Milk", 1) for y in (2020, 2021)])), [])


class TestOldReceipts(unittest.TestCase):
    def test_eaten_items_count_for_prices_not_for_how_long_food_lasts(self):
        store = store_mod.FridgeStore(fake_hass("en"))
        for day, price in (("2020-01-01", 1.0), ("2021-01-01", 1.1)):
            item = store.add_item(store.build_item(
                {"name": "Milk", "price": price, "added_date": day, "order_ref": day}))
            store.complete_item(item["id"], "eaten", finished_date=day)
        store.add_item(store.build_item({"name": "Milk", "price": 1.2}))
        (p,) = prices.price_history(store.known_items())["products"]
        self.assertEqual((p["times"], p["first_price"], p["last_price"]), (3, 1.0, 1.2))
        stats = store.stats()
        self.assertEqual((stats["packs"], stats["wasted"], stats["lasts"]), (3, 0, []))


if __name__ == "__main__":
    unittest.main()
