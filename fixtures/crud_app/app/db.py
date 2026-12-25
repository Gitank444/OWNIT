import os
import sqlite3

DB_PATH = os.getenv("SHOP_DB", "shop.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, token TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY, owner_id INTEGER NOT NULL, title TEXT NOT NULL, price REAL NOT NULL
);
"""


def connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def seed(conn):
    conn.execute("INSERT INTO users (id, name, token) VALUES (1, 'Asha', 'token-asha')")
    conn.execute("INSERT INTO items (owner_id, title, price) VALUES (1, 'Pen', 10.0)")
    conn.execute("INSERT INTO items (owner_id, title, price) VALUES (1, 'Notebook', 45.5)")


def init_db():
    conn = connect()
    conn.executescript(SCHEMA)
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        seed(conn)
    conn.commit()
    conn.close()


def get_db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
