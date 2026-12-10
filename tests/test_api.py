import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(db_path=str(tmp_path / "test.db"))
    app.config["TESTING"] = True
    return app.test_client()


def make(client, **kw):
    body = {"sku": "A-1", "name": "Csavar", "quantity": 10, "min_quantity": 5, **kw}
    return client.post("/api/products", json=body)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.get_json()["status"] == "ok"


def test_index_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert b"StockLite" in r.data


def test_create_and_get(client):
    r = make(client)
    assert r.status_code == 201
    pid = r.get_json()["id"]
    p = client.get(f"/api/products/{pid}").get_json()
    assert p["name"] == "Csavar" and p["quantity"] == 10 and p["low_stock"] is False


def test_duplicate_sku_rejected(client):
    make(client)
    assert make(client).status_code == 409


@pytest.mark.parametrize("body", [
    {"sku": "", "name": "x"},
    {"sku": "B", "name": ""},
    {"sku": "B", "name": "x", "quantity": -1},
    {"sku": "B", "name": "x", "quantity": "sok"},
])
def test_validation(client, body):
    assert client.post("/api/products", json=body).status_code == 400


def test_stock_in_and_out(client):
    pid = make(client).get_json()["id"]
    r = client.post(f"/api/products/{pid}/movements", json={"delta": 5})
    assert r.get_json()["quantity"] == 15
    r = client.post(f"/api/products/{pid}/movements", json={"delta": -12})
    assert r.get_json()["quantity"] == 3
    assert r.get_json()["low_stock"] is True


def test_cannot_go_negative(client):
    pid = make(client).get_json()["id"]
    r = client.post(f"/api/products/{pid}/movements", json={"delta": -11})
    assert r.status_code == 409
    assert client.get(f"/api/products/{pid}").get_json()["quantity"] == 10


def test_low_stock_filter(client):
    make(client, sku="A-1", quantity=1, min_quantity=5)
    make(client, sku="A-2", quantity=50, min_quantity=5)
    items = client.get("/api/products?low_stock=true").get_json()
    assert [i["sku"] for i in items] == ["A-1"]


def test_delete(client):
    pid = make(client).get_json()["id"]
    assert client.delete(f"/api/products/{pid}").status_code == 204
    assert client.get(f"/api/products/{pid}").status_code == 404
