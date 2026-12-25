"""Validation rules for screen seat layouts."""
import copy
import unittest

from services.seat_layouts import LayoutError, validate_layout

GOOD = {
    'categories': [{'id': 'regular', 'name': 'Regular', 'price': 150}, {'id': 'vip', 'name': 'VIP', 'price': '299.50'}],
    'rows': [
        {'category': 'regular', 'cells': [1, 1, 0, 1], 'space_after': True},
        {'category': 'vip', 'cells': [1, 1]},
    ],
}


class SeatLayoutTests(unittest.TestCase):
    def rejects(self, change):
        layout = copy.deepcopy(GOOD)
        change(layout)
        with self.assertRaises(LayoutError):
            validate_layout(layout)

    def test_valid_layout_is_labelled_and_counted(self):
        layout, capacity = validate_layout(GOOD)
        self.assertEqual(capacity, 5)
        self.assertEqual([row['label'] for row in layout['rows']], ['A', 'B'])
        self.assertEqual(layout['categories'][1]['price'], 299.5)
        self.assertEqual([row['space_after'] for row in layout['rows']], [True, False])

    def test_saved_layout_can_be_saved_again(self):
        layout, capacity = validate_layout(GOOD)
        self.assertEqual(validate_layout(layout), (layout, capacity))

    def test_rejects_bad_prices(self):
        for price in (0, -5, 10001, 'abc', '', None, True, 'NaN', 'Infinity', 1.234, [1]):
            with self.subTest(price=price):
                self.rejects(lambda l: l['categories'][0].update(price=price))

    def test_rejects_bad_seat_types(self):
        self.rejects(lambda l: l.update(categories=[]))
        self.rejects(lambda l: l['categories'][0].update(name='  '))
        self.rejects(lambda l: l['categories'][1].update(id='regular'))
        self.rejects(lambda l: l['categories'][1].update(name='REGULAR'))

    def test_rejects_bad_rows(self):
        self.rejects(lambda l: l.update(rows=[]))
        self.rejects(lambda l: l.update(rows=l['rows'] * 14))
        self.rejects(lambda l: l['rows'][0].update(category='missing'))
        self.rejects(lambda l: l['rows'][0].update(category=['regular']))
        for cells in ([], [0, 0], [1] * 41, [2], ['1'], [True], None):
            with self.subTest(cells=cells):
                self.rejects(lambda l: l['rows'][0].update(cells=cells))

    def test_rejects_non_objects(self):
        for value in (None, [], 'x', {}, {'categories': [1], 'rows': [1]}):
            with self.subTest(value=value), self.assertRaises(LayoutError):
                validate_layout(value)


if __name__ == '__main__':
    unittest.main()
