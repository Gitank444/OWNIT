import secrets


def make_token(name):
    return f"token-{name.lower()}-{secrets.token_hex(4)}"


def create_user(db, name):
    token = make_token(name)
    cursor = db.execute("INSERT INTO users (name, token) VALUES (?, ?)", (name, token))
    return {"id": cursor.lastrowid, "name": name, "token": token}


def find_by_token(db, token):
    row = db.execute("SELECT * FROM users WHERE token = ?", (token,)).fetchone()
    return dict(row) if row else None
