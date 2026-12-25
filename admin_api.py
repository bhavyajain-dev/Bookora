"""Admin panel API: theatres, their admins, and their screens.

Two kinds of admin exist:
  * super admin   - users.role = 'super_admin'; manages every theatre
  * theatre admin - the account's email is listed in theatre_admins; manages
                    only those theatres

Access is looked up from the database on every request, so removing an admin
takes effect immediately. A theatre the caller cannot manage answers 404, the
same as one that does not exist.
"""
import json
from functools import wraps

import mysql.connector
from flask import Blueprint, g, jsonify, request
from mysql.connector import errorcode

from services.seat_layouts import LayoutError, validate_layout


class _Refused(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def _text(data, field, label, maximum, required=True):
    value = data.get(field)
    value = value.strip() if isinstance(value, str) else ''
    if required and not value:
        raise _Refused(400, f'{label} is required.')
    if len(value) > maximum:
        raise _Refused(400, f'{label} can be at most {maximum} characters.')
    return value


def _body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise _Refused(400, 'The request was not valid.')
    return data


def create_admin_blueprint(*, get_db, login_required, server_error, is_valid_email):
    """Build the blueprint. app.py passes its helpers in, which avoids a circular import."""
    bp = Blueprint('admin_api', __name__, url_prefix='/api/admin')

    def admin_required(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            conn = cursor = None
            try:
                conn = get_db()
                cursor = conn.cursor(dictionary=True, buffered=True)
                cursor.execute('SELECT email, role FROM users WHERE id = %s', (g.current_user['id'],))
                account = cursor.fetchone() or {}
                g.is_super_admin = account.get('role') == 'super_admin'
                cursor.execute(
                    'SELECT theatre_id FROM theatre_admins WHERE email = %s',
                    ((account.get('email') or '').lower(),),
                )
                g.admin_theatre_ids = {row['theatre_id'] for row in cursor.fetchall()}
                if not g.is_super_admin and not g.admin_theatre_ids:
                    raise _Refused(403, 'This account does not have admin access.')
                response = view(cursor, *args, **kwargs)
                conn.commit()
                return response
            except _Refused as refused:
                if conn:
                    conn.rollback()
                return jsonify({'success': False, 'message': refused.message}), refused.status
            except Exception:
                if conn:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                return server_error(f'{request.method} {request.path}')
            finally:
                if cursor:
                    cursor.close()
                if conn:
                    conn.close()
        return wrapped

    def require_super_admin():
        if not g.is_super_admin:
            raise _Refused(403, 'Only a super admin can do this.')

    def load_theatre(cursor, theatre_id):
        theatre = None
        if g.is_super_admin or theatre_id in g.admin_theatre_ids:
            cursor.execute('SELECT id, name, city, address FROM theatres WHERE id = %s', (theatre_id,))
            theatre = cursor.fetchone()
        if not theatre:
            raise _Refused(404, 'Theatre not found.')
        return theatre

    def load_screen(cursor, screen_id):
        cursor.execute('SELECT id, theatre_id, name, layout, capacity FROM screens WHERE id = %s', (screen_id,))
        screen = cursor.fetchone()
        if not screen or not (g.is_super_admin or screen['theatre_id'] in g.admin_theatre_ids):
            raise _Refused(404, 'Screen not found.')
        if isinstance(screen['layout'], (str, bytes)):
            screen['layout'] = json.loads(screen['layout'])
        return screen

    def write(cursor, sql, params, duplicate_message):
        try:
            cursor.execute(sql, params)
        except mysql.connector.IntegrityError as error:
            if error.errno == errorcode.ER_DUP_ENTRY:
                raise _Refused(409, duplicate_message)
            raise

    def theatre_fields():
        data = _body()
        return (
            _text(data, 'name', 'Theatre name', 200),
            _text(data, 'city', 'City', 100),
            _text(data, 'address', 'Address', 500, required=False),
        )

    def screen_fields():
        data = _body()
        name = _text(data, 'name', 'Screen name', 50)
        try:
            layout, capacity = validate_layout(data.get('layout'))
        except LayoutError as error:
            raise _Refused(400, str(error))
        return name, json.dumps(layout), capacity

    @bp.get('/me')
    @admin_required
    def me(cursor):
        return jsonify({
            'success': True, 'name': g.current_user['name'], 'is_super_admin': g.is_super_admin,
        })

    @bp.get('/theatres')
    @admin_required
    def list_theatres(cursor):
        where, params = '', ()
        if not g.is_super_admin:
            params = tuple(g.admin_theatre_ids)
            where = f"WHERE t.id IN ({','.join(['%s'] * len(params))})"
        cursor.execute(
            f"""SELECT t.id, t.name, t.city, t.address,
                       COUNT(s.id) AS screen_count, COALESCE(SUM(s.capacity), 0) AS seat_count
                FROM theatres t LEFT JOIN screens s ON s.theatre_id = t.id
                {where}
                GROUP BY t.id, t.name, t.city, t.address
                ORDER BY t.name""",
            params,
        )
        theatres = cursor.fetchall()
        for theatre in theatres:
            theatre['seat_count'] = int(theatre['seat_count'])
        return jsonify({'success': True, 'theatres': theatres})

    @bp.post('/theatres')
    @admin_required
    def add_theatre(cursor):
        require_super_admin()
        fields = theatre_fields()
        write(cursor, 'INSERT INTO theatres (name, city, address) VALUES (%s, %s, %s)', fields,
              'A theatre with this name already exists in this city.')
        return jsonify({'success': True, 'id': cursor.lastrowid}), 201

    @bp.get('/theatres/<int:theatre_id>')
    @admin_required
    def get_theatre(cursor, theatre_id):
        theatre = load_theatre(cursor, theatre_id)
        cursor.execute('SELECT id, name, capacity FROM screens WHERE theatre_id = %s ORDER BY name', (theatre_id,))
        theatre['screens'] = cursor.fetchall()
        if g.is_super_admin:
            cursor.execute('SELECT id, email FROM theatre_admins WHERE theatre_id = %s ORDER BY email', (theatre_id,))
            theatre['admins'] = cursor.fetchall()
        return jsonify({'success': True, 'theatre': theatre})

    @bp.put('/theatres/<int:theatre_id>')
    @admin_required
    def edit_theatre(cursor, theatre_id):
        require_super_admin()
        load_theatre(cursor, theatre_id)
        write(cursor, 'UPDATE theatres SET name = %s, city = %s, address = %s WHERE id = %s',
              (*theatre_fields(), theatre_id), 'A theatre with this name already exists in this city.')
        return jsonify({'success': True})

    @bp.post('/theatres/<int:theatre_id>/admins')
    @admin_required
    def add_theatre_admin(cursor, theatre_id):
        require_super_admin()
        load_theatre(cursor, theatre_id)
        email = _text(_body(), 'email', 'Email', 100).lower()
        if not is_valid_email(email):
            raise _Refused(400, 'Enter a valid email address.')
        write(cursor, 'INSERT INTO theatre_admins (theatre_id, email) VALUES (%s, %s)', (theatre_id, email),
              'This person already manages this theatre.')
        return jsonify({'success': True, 'id': cursor.lastrowid}), 201

    @bp.delete('/theatres/<int:theatre_id>/admins/<int:admin_id>')
    @admin_required
    def remove_theatre_admin(cursor, theatre_id, admin_id):
        require_super_admin()
        cursor.execute('DELETE FROM theatre_admins WHERE id = %s AND theatre_id = %s', (admin_id, theatre_id))
        if not cursor.rowcount:
            raise _Refused(404, 'Admin not found.')
        return jsonify({'success': True})

    @bp.post('/theatres/<int:theatre_id>/screens')
    @admin_required
    def add_screen(cursor, theatre_id):
        load_theatre(cursor, theatre_id)
        write(cursor, 'INSERT INTO screens (theatre_id, name, layout, capacity) VALUES (%s, %s, %s, %s)',
              (theatre_id, *screen_fields()), 'This theatre already has a screen with this name.')
        return jsonify({'success': True, 'id': cursor.lastrowid}), 201

    @bp.get('/screens/<int:screen_id>')
    @admin_required
    def get_screen(cursor, screen_id):
        return jsonify({'success': True, 'screen': load_screen(cursor, screen_id)})

    @bp.put('/screens/<int:screen_id>')
    @admin_required
    def edit_screen(cursor, screen_id):
        load_screen(cursor, screen_id)
        write(cursor, 'UPDATE screens SET name = %s, layout = %s, capacity = %s WHERE id = %s',
              (*screen_fields(), screen_id), 'This theatre already has a screen with this name.')
        return jsonify({'success': True})

    @bp.delete('/screens/<int:screen_id>')
    @admin_required
    def remove_screen(cursor, screen_id):
        load_screen(cursor, screen_id)
        cursor.execute('DELETE FROM screens WHERE id = %s', (screen_id,))
        return jsonify({'success': True})

    return bp
