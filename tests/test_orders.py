import unittest

from store import OrderError, get_order, open_store, pack_order, place_order


BUYER = 1
STAFF = 2
NOTEBOOK = 1
PEN = 2


class OrderTests(unittest.TestCase):
    def setUp(self):
        self.db = open_store(":memory:")
        self.addCleanup(self.db.close)
        self.cart = {NOTEBOOK: 2, PEN: 1}

    def stock(self):
        return dict(self.db.execute("SELECT id, stock FROM products"))

    def assert_no_sale(self, previous_stock):
        self.assertEqual(self.stock(), previous_stock)
        self.assertIsNone(self.db.execute("SELECT 1 FROM orders").fetchone())
        self.assertIsNone(self.db.execute("SELECT 1 FROM order_items").fetchone())

    def test_staff_receives_both_items_and_buyer_sees_packed_order(self):
        stock = self.stock()
        order = place_order(self.db, BUYER, self.cart, "first")
        self.assertEqual(order.total_kopecks, 15_500)
        self.assertEqual(order.buyer_id, BUYER)
        stock[NOTEBOOK] -= 2
        stock[PEN] -= 1
        self.assertEqual(self.stock(), stock)

        received = get_order(self.db, STAFF, order.id)
        self.assertEqual(received.status, "new")
        self.assertEqual(len(received.items), 2)
        self.assertEqual(received.items, order.items)
        packed = pack_order(self.db, STAFF, order.id)
        self.assertEqual(packed.status, "packed")
        self.assertEqual(get_order(self.db, BUYER, order.id).status, "packed")
        self.assertEqual(self.stock(), stock)

    def test_invalid_cart_never_creates_an_order(self):
        stock = self.stock()
        for cart in ({}, {NOTEBOOK: 0}, {PEN: -1}, {PEN: 1.5}, {PEN: True},
                     {True: 1}, {NOTEBOOK: stock[NOTEBOOK] + 1}):
            with self.subTest(cart=cart):
                with self.assertRaises(OrderError):
                    place_order(self.db, BUYER, cart, "invalid")
                self.assert_no_sale(stock)

    def test_second_item_sells_out_before_checkout(self):
        with self.db:
            self.db.execute("UPDATE products SET stock = 0 WHERE id = ?", (PEN,))
        stock = self.stock()
        with self.assertRaises(OrderError):
            place_order(self.db, BUYER, self.cart, "sold-out")
        self.assert_no_sale(stock)
        self.assertEqual(self.cart, {NOTEBOOK: 2, PEN: 1})

    def test_missing_second_product_leaves_first_product_untouched(self):
        stock = self.stock()
        missing = max(stock) + 1
        with self.assertRaises(OrderError):
            place_order(self.db, BUYER, {NOTEBOOK: 1, missing: 1}, "missing")
        self.assert_no_sale(stock)

    def test_catalog_price_change_does_not_change_receipt(self):
        order = place_order(self.db, BUYER, self.cart, "receipt")
        with self.db:
            self.db.execute("UPDATE products SET price_kopecks = 7000 WHERE id = ?",
                            (NOTEBOOK,))
        receipt = get_order(self.db, BUYER, order.id)
        self.assertEqual(receipt.total_kopecks, 15_500)
        self.assertEqual(receipt.items, order.items)

    def test_buyer_cannot_pack_an_order(self):
        order = place_order(self.db, BUYER, self.cart, "buyer")
        with self.assertRaises(OrderError):
            pack_order(self.db, BUYER, order.id)
        self.assertEqual(get_order(self.db, BUYER, order.id).status, "new")

    def test_another_buyer_cannot_read_the_order(self):
        with self.db:
            other = self.db.execute(
                "INSERT INTO users (name, role) VALUES ('Покупатель Б', 'buyer')"
            ).lastrowid
        order = place_order(self.db, BUYER, self.cart, "private")
        with self.assertRaises(OrderError):
            get_order(self.db, other, order.id)

    def test_retry_returns_the_same_order_without_a_second_sale(self):
        order = place_order(self.db, BUYER, self.cart, "retry")
        stock = self.stock()
        repeated = place_order(self.db, BUYER, dict(self.cart), "retry")
        self.assertEqual(repeated.id, order.id)
        self.assertEqual(repeated.total_kopecks, 15_500)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 1)
        self.assertEqual(self.stock(), stock)

    def test_request_id_cannot_be_reused_for_another_cart(self):
        order = place_order(self.db, BUYER, self.cart, "same-id")
        stock = self.stock()
        with self.assertRaises(OrderError):
            place_order(self.db, BUYER, {NOTEBOOK: 3, PEN: 1}, "same-id")
        self.assertEqual(self.stock(), stock)
        self.assertEqual(get_order(self.db, BUYER, order.id).items, order.items)

    def test_price_check_happens_before_the_sale(self):
        stock = self.stock()
        prices = {NOTEBOOK: 6000, PEN: 3400}
        with self.assertRaisesRegex(OrderError, "Цена"):
            place_order(self.db, BUYER, self.cart, "quote", expected_prices=prices)
        self.assert_no_sale(stock)
        prices[PEN] = 3500
        order = place_order(self.db, BUYER, self.cart, "quote", expected_prices=prices)
        self.assertEqual(order.total_kopecks, 15_500)
