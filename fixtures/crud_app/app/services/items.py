from app.schemas import ItemIn, ItemOut


def row_to_item(row) -> ItemOut:
    return ItemOut(id=row["id"], title=row["title"], price=row["price"])


def list_items(db, owner_id):
    rows = db.execute("SELECT * FROM items WHERE owner_id = ?", (owner_id,)).fetchall()
    return [row_to_item(row) for row in rows]


def get_item(db, item_id):
    row = db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        return None
    return row_to_item(row)


def create_item(db, owner_id, data: ItemIn):
    cursor = db.execute(
        "INSERT INTO items (owner_id, title, price) VALUES (?, ?, ?)", (owner_id, data.title, data.price)
    )
    return get_item(db, cursor.lastrowid)


def remove_item(db, item_id):
    db.execute("DELETE FROM items WHERE id = ?", (item_id,))
