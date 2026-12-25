"""Non-destructive, idempotent migration for the Bookora admin panel.

Adds two tables and touches no existing row:
  * theatre_admins - which email addresses may manage which theatre
  * screens        - each theatre's auditoriums, with their own seat layout

Super admins are ordinary users whose users.role is 'super_admin'; see
scripts/set_super_admin.py.

Run from the project root:  python database/migrate_admin_panel.py
"""
import os
import sys

_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import mysql.connector

from database.migrate_show_scheduling import db_config

TABLES = (
    """
    CREATE TABLE IF NOT EXISTS theatre_admins (
        id INT AUTO_INCREMENT PRIMARY KEY,
        theatre_id INT NOT NULL,
        email VARCHAR(100) NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_theatre_admins_theatre FOREIGN KEY (theatre_id) REFERENCES theatres(id) ON DELETE CASCADE,
        UNIQUE KEY unique_theatre_admin (theatre_id, email),
        INDEX idx_theatre_admin_email (email)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS screens (
        id INT AUTO_INCREMENT PRIMARY KEY,
        theatre_id INT NOT NULL,
        name VARCHAR(50) NOT NULL,
        layout JSON NOT NULL,
        capacity INT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        CONSTRAINT fk_screens_theatre FOREIGN KEY (theatre_id) REFERENCES theatres(id) ON DELETE CASCADE,
        UNIQUE KEY unique_screen_name (theatre_id, name)
    )
    """,
)


def migrate(conn):
    cursor = conn.cursor()
    try:
        for statement in TABLES:
            cursor.execute(statement)
        conn.commit()
    finally:
        cursor.close()


if __name__ == '__main__':
    config = db_config()
    print(f"Target: {config['database']} on {config['host']}")
    connection = mysql.connector.connect(**config)
    try:
        migrate(connection)
        print('Admin panel tables are ready.')
    finally:
        connection.close()
