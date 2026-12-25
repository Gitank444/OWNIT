def count_items(db):
    return db.execute("SELECT COUNT(*) FROM items").fetchone()[0]


def average_price(db):
    if count_items(db) == 0:
        return 0.0
    return db.execute("SELECT AVG(price) FROM items").fetchone()[0]


def most_expensive(db):
    row = db.execute("SELECT title FROM items ORDER BY price DESC LIMIT 1").fetchone()
    return row["title"]
