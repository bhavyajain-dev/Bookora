"""Validation for a screen's seat layout.

A layout is stored as JSON:

    {
      "categories": [{"id": "regular", "name": "Regular", "price": 150}],
      "rows": [{"label": "A", "category": "regular", "cells": [1, 1, 0, 1], "space_after": false}]
    }

In ``cells`` 1 is a seat and 0 is a gap (an aisle or a pillar). Row labels are
assigned here from the row order, and seats are numbered along the row skipping
gaps, so two seats in one screen can never share a label.
"""
import re
from decimal import Decimal, InvalidOperation

MAX_ROWS = 26          # one letter per row: A-Z
MAX_CELLS = 40
MAX_CATEGORIES = 6
MAX_PRICE = Decimal('10000')
_CATEGORY_ID = re.compile(r'^[a-z0-9_-]{1,30}$')


class LayoutError(ValueError):
    """The layout cannot be saved; the message is safe to show to the admin."""


def _price(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise LayoutError(f'Enter a price for {name}.')
    try:
        price = Decimal(str(value))
    except InvalidOperation:
        raise LayoutError(f'Enter a valid price for {name}.')
    if not price.is_finite() or not 0 < price <= MAX_PRICE:
        raise LayoutError(f'The price for {name} must be between ₹1 and ₹{MAX_PRICE}.')
    if price != price.quantize(Decimal('0.01')):
        raise LayoutError(f'The price for {name} can have at most two decimal places.')
    return float(price)


def validate_layout(raw):
    """Return ``(clean_layout, capacity)`` or raise LayoutError."""
    if not isinstance(raw, dict):
        raise LayoutError('A seat layout is required.')
    raw_categories, raw_rows = raw.get('categories'), raw.get('rows')

    if not isinstance(raw_categories, list) or not 1 <= len(raw_categories) <= MAX_CATEGORIES:
        raise LayoutError(f'Add between 1 and {MAX_CATEGORIES} seat types.')
    categories, ids, names = [], set(), set()
    for item in raw_categories:
        if not isinstance(item, dict):
            raise LayoutError('A seat type is not valid.')
        category_id, name = item.get('id'), item.get('name')
        if not isinstance(category_id, str) or not _CATEGORY_ID.match(category_id) or category_id in ids:
            raise LayoutError('A seat type is not valid.')
        name = name.strip() if isinstance(name, str) else ''
        if not 1 <= len(name) <= 30:
            raise LayoutError('Every seat type needs a name of up to 30 characters.')
        if name.lower() in names:
            raise LayoutError(f'There are two seat types called {name}.')
        ids.add(category_id)
        names.add(name.lower())
        categories.append({'id': category_id, 'name': name, 'price': _price(item.get('price'), name)})

    if not isinstance(raw_rows, list) or not 1 <= len(raw_rows) <= MAX_ROWS:
        raise LayoutError(f'A screen needs between 1 and {MAX_ROWS} rows.')
    rows, capacity = [], 0
    for index, item in enumerate(raw_rows):
        label = chr(ord('A') + index)
        if not isinstance(item, dict):
            raise LayoutError(f'Row {label} is not valid.')
        cells = item.get('cells')
        if not isinstance(cells, list) or not 1 <= len(cells) <= MAX_CELLS:
            raise LayoutError(f'Row {label} must be between 1 and {MAX_CELLS} places wide.')
        if any(type(cell) is not int or cell not in (0, 1) for cell in cells):
            raise LayoutError(f'Row {label} is not valid.')
        if not any(cells):
            raise LayoutError(f'Row {label} has no seats. Add a seat or remove the row.')
        if not isinstance(item.get('category'), str) or item['category'] not in ids:
            raise LayoutError(f'Choose a seat type for row {label}.')
        capacity += sum(cells)
        rows.append({
            'label': label, 'category': item['category'], 'cells': cells,
            'space_after': item.get('space_after') is True,
        })
    return {'categories': categories, 'rows': rows}, capacity
