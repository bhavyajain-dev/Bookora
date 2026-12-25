"""Give an existing Bookora account super admin access, or take it away.

There is deliberately no web page for this: the first super admin can only be
created by someone who already has access to the database.

    python scripts/set_super_admin.py you@example.com
    python scripts/set_super_admin.py you@example.com --remove
"""
import argparse
import os
import sys

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import mysql.connector

from database.migrate_show_scheduling import db_config


def main():
    parser = argparse.ArgumentParser(description='Manage Bookora super admin access.')
    parser.add_argument('email')
    parser.add_argument('--remove', action='store_true', help='take super admin access away')
    args = parser.parse_args()

    email = args.email.strip().lower()
    role = 'user' if args.remove else 'super_admin'
    config = db_config()
    conn = mysql.connector.connect(**config)
    cursor = conn.cursor(buffered=True)
    try:
        cursor.execute('SELECT id FROM users WHERE LOWER(email) = %s', (email,))
        row = cursor.fetchone()
        if not row:
            sys.exit(f'No account uses {email}. Sign in to Bookora with it once, then run this again.')
        cursor.execute('UPDATE users SET role = %s WHERE id = %s', (role, row[0]))
        conn.commit()
        print(f"{email} is now '{role}' in {config['database']} on {config['host']}.")
    finally:
        cursor.close()
        conn.close()


if __name__ == '__main__':
    main()
