"""Access rules for the admin panel API.

The database is mocked (as in test_authorization.py), so no MySQL is needed.
User 1 is a super admin, user 2 manages theatre 10 only, user 3 is a customer.
Screen 100 belongs to theatre 10 and screen 200 to theatre 20.
"""
import json
import unittest
from unittest.mock import patch

import app as bookora

LAYOUT = {'categories': [{'id': 'regular', 'name': 'Regular', 'price': 150}],
          'rows': [{'category': 'regular', 'cells': [1, 0, 1]}]}
USERS = {1: ('boss@example.com', 'super_admin'), 2: ('manager@example.com', 'user'), 3: ('fan@example.com', 'user')}
SCREENS = {100: 10, 200: 20}


class FakeCursor:
    lastrowid, rowcount = 77, 1

    def __init__(self, log):
        self.log, self.rows = log, []

    def execute(self, sql, params=()):
        self.log.append((' '.join(sql.split()), tuple(params)))
        self.rows = []
        if 'SELECT id, name, email, phone FROM users' in sql and params[0] in USERS:
            self.rows = [{'id': params[0], 'name': 'Test', 'email': USERS[params[0]][0], 'phone': None}]
        elif 'SELECT email, role FROM users' in sql:
            email, role = USERS[params[0]]
            self.rows = [{'email': email, 'role': role}]
        elif 'SELECT theatre_id FROM theatre_admins' in sql:
            self.rows = [{'theatre_id': 10}] if params[0] == 'manager@example.com' else []
        elif 'FROM theatres WHERE id' in sql and params[0] in (10, 20):
            self.rows = [{'id': params[0], 'name': 'T', 'city': 'C', 'address': ''}]
        elif 'FROM screens WHERE id' in sql and params[0] in SCREENS:
            self.rows = [{'id': params[0], 'theatre_id': SCREENS[params[0]], 'name': 'S',
                          'layout': json.dumps(LAYOUT), 'capacity': 2}]

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows

    def close(self):
        pass


class FakeConn:
    def __init__(self, log):
        self.log = log

    def cursor(self, **_):
        return FakeCursor(self.log)

    def commit(self):
        pass

    rollback = close = commit


class AdminApiTests(unittest.TestCase):
    def setUp(self):
        self.log = []
        patcher = patch.object(bookora, 'get_db', side_effect=lambda: FakeConn(self.log))
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, user_id, method, path, body=None):
        client = bookora.app.test_client()
        if user_id:
            with client.session_transaction() as session:
                session['user_id'] = user_id
        self.log.clear()
        return client.open(f'/api/admin{path}', method=method, json=body)

    def writes(self):
        return [sql for sql, _ in self.log if sql.startswith(('INSERT', 'UPDATE', 'DELETE'))]

    THEATRE = {'name': 'New', 'city': 'Surat', 'address': ''}
    SCREEN = {'name': 'Screen 1', 'layout': LAYOUT}

    def every_route(self, theatre, screen):
        return [
            ('GET', f'/theatres/{theatre}', None),
            ('POST', f'/theatres/{theatre}/screens', self.SCREEN),
            ('GET', f'/screens/{screen}', None),
            ('PUT', f'/screens/{screen}', self.SCREEN),
            ('DELETE', f'/screens/{screen}', None),
        ]

    def super_only(self):
        return [
            ('POST', '/theatres', self.THEATRE),
            ('PUT', '/theatres/10', self.THEATRE),
            ('POST', '/theatres/10/admins', {'email': 'x@example.com'}),
            ('DELETE', '/theatres/10/admins/5', None),
        ]

    def test_every_admin_route_is_covered_here(self):
        rules = [r for r in bookora.app.url_map.iter_rules() if r.rule.startswith('/api/admin')]
        self.assertEqual(len(rules), len(self.every_route(1, 1)) + len(self.super_only()) + 2)  # + /me, GET /theatres

    def test_signed_out_and_customers_are_refused(self):
        routes = self.every_route(10, 100) + self.super_only() + [('GET', '/me', None), ('GET', '/theatres', None)]
        for user, status in ((None, 401), (3, 403)):
            for method, path, body in routes:
                with self.subTest(user=user, method=method, path=path):
                    self.assertEqual(self.call(user, method, path, body).status_code, status)
                    self.assertEqual(self.writes(), [])

    def test_theatre_admin_manages_own_theatre(self):
        for method, path, body in self.every_route(10, 100):
            with self.subTest(method=method, path=path):
                self.assertIn(self.call(2, method, path, body).status_code, (200, 201))

    def test_theatre_admin_cannot_reach_another_theatre(self):
        for method, path, body in self.every_route(20, 200):
            with self.subTest(method=method, path=path):
                self.assertEqual(self.call(2, method, path, body).status_code, 404)
                self.assertEqual(self.writes(), [])

    def test_theatre_admin_cannot_use_super_admin_routes(self):
        for method, path, body in self.super_only():
            with self.subTest(method=method, path=path):
                self.assertEqual(self.call(2, method, path, body).status_code, 403)
                self.assertEqual(self.writes(), [])

    def test_theatre_admin_list_is_limited_and_hides_other_admins(self):
        self.call(2, 'GET', '/theatres')
        self.assertTrue(any('WHERE t.id IN (%s)' in sql and params == (10,) for sql, params in self.log))
        self.assertNotIn('admins', self.call(2, 'GET', '/theatres/10').get_json()['theatre'])

    def test_super_admin_reaches_everything(self):
        for method, path, body in self.every_route(20, 200) + self.super_only():
            with self.subTest(method=method, path=path):
                self.assertIn(self.call(1, method, path, body).status_code, (200, 201))

    def test_bad_input_is_refused_without_writing(self):
        for method, path, body in (
            ('POST', '/theatres', {'name': ' ', 'city': 'Surat'}),
            ('POST', '/theatres', ['not', 'an', 'object']),
            ('POST', '/theatres/10/admins', {'email': 'nope'}),
            ('POST', '/theatres/10/screens', {'name': 'S', 'layout': {}}),
            ('PUT', '/screens/100', {'layout': LAYOUT}),
        ):
            with self.subTest(path=path, body=body):
                self.assertEqual(self.call(1, method, path, body).status_code, 400)
                self.assertEqual(self.writes(), [])


if __name__ == '__main__':
    unittest.main()
