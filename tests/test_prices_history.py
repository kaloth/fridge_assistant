"""Price history: like with like, and the index over the years."""

import asyncio
import unittest

from tests.hastubs import fake_hass, load_module

prices = load_module("prices")
store_mod = load_module("store")


def buy(date, name, price, amount=None, unit=None, quantity=1, order=None):
    return prices.clean_purchase({
        "date": date, "name": name, "price": price, "amount": amount,
        "unit": unit, "quantity": quantity, "order": order,
    })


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

    def test_nonsense_is_refused(self):
        for bad in ({}, {"date": "x", "name": "A", "price": 1},
                    {"date": "2020-01-01", "name": "", "price": 1},
                    {"date": "2020-01-01", "name": "A", "price": "free"},
                    {"date": "2020-01-01", "name": "A", "price": -1},
                    {"date": "2020-01-01", "name": "A", "price": "nan"}):
            self.assertIsNone(prices.clean_purchase(bad), bad)

    def test_index_finds_the_rise_with_gaps_in_the_data(self):
        level = {2020: 1.0, 2021: 1.1, 2022: 1.32}
        rows = [
            buy(f"{y}-05-01", f"Item {n}", (n + 1) * level[y])
            for n in range(30) for y in level if (n + y) % 3  # each skips a year
        ]
        self.assertEqual(
            [(i["year"], i["index"]) for i in prices.price_index(rows)],
            [(2020, 100.0), (2021, 110.0), (2022, 132.0)])

    def test_index_needs_enough_products(self):
        self.assertEqual(prices.price_index(
            [buy(f"{y}-01-01", "Milk", 1) for y in (2020, 2021)]), [])


class TestImport(unittest.TestCase):
    def test_import_twice_and_own_orders_win(self):
        store = store_mod.FridgeStore(fake_hass("en"))
        rows = [
            {"date": "2020-01-01", "name": "Milk", "price": "1.00", "order": "1"},
            {"date": "2021-01-01", "name": "Milk", "price": "1.10", "order": "2"},
            {"date": "2019-01-01", "name": "Milk", "price": "0.90"},
            {"date": "?", "name": "Milk", "price": "1"},
        ]
        for _ in range(2):
            self.assertEqual(
                asyncio.run(store.async_import_purchases(rows)), {"imported": 3, "skipped": 1})
            self.assertEqual(len(store.purchases), 3)
        self.assertEqual(store.items, {})
        store.add_item(store.build_item(
            {"name": "Milk", "price": 1.1, "added_date": "2021-01-01", "order_ref": "2"}))
        self.assertEqual(len(store.all_purchases()), 3)
        self.assertEqual(prices.price_history(store.all_purchases())["products"][0]["times"], 3)


if __name__ == "__main__":
    unittest.main()
