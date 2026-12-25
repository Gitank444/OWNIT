from app.services.items import create_item


def test_create_item_is_importable():
    assert callable(create_item)
