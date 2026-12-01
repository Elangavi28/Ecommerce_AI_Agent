import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    print("Health check passed:", data)


def test_catalog_browsing():
    response = client.get("/products?limit=5")
    assert response.status_code == 200
    products = response.json()
    assert len(products) > 0
    print(f"Catalog fetched successfully: {len(products)} products found")


def test_auth_login():
    response = client.post("/auth/login", json={"email": "demo@example.com", "password": "password123"})
    assert response.status_code == 200
    token_data = response.json()
    assert "access_token" in token_data
    print("Auth login successful for:", token_data["user"]["email"])
    return token_data["access_token"]


def test_cart_workflow():
    token = test_auth_login()
    headers = {"Authorization": f"Bearer {token}"}

    # Fetch active product ID dynamically
    prods_resp = client.get("/products?limit=1")
    first_prod = prods_resp.json()[0]
    prod_id = first_prod["id"]

    # Clear cart first
    client.post("/cart/clear?confirmed=true", headers=headers)

    try:
        # Add item
        add_resp = client.post("/cart/items", json={"product_id": prod_id, "quantity": 1}, headers=headers)
        assert add_resp.status_code == 200
        assert len(add_resp.json()["items"]) >= 1

        # Get cart with coupon
        cart_resp = client.get("/cart?coupon_code=WELCOME10", headers=headers)
        assert cart_resp.status_code == 200
        cart_data = cart_resp.json()
        assert cart_data["discount"] > 0
        print("Cart workflow successful. Total after discount: ₹", cart_data["total"])
    finally:
        # Always clear test cart items so demo login starts with an empty cart
        client.post("/cart/clear?confirmed=true", headers=headers)


def test_chat_ai():
    token = test_auth_login()
    headers = {"Authorization": f"Bearer {token}"}

    chat_resp = client.post(
        "/chat",
        json={"message": "Show me top shoes in stock", "confirmed": False},
        headers=headers
    )
    assert chat_resp.status_code == 200
    chat_data = chat_resp.json()
    assert chat_data["reply"] != ""
    print("AI Chat responded:", chat_data["intent"], "| Reply len:", len(chat_data["reply"]))


if __name__ == "__main__":
    test_health()
    test_catalog_browsing()
    test_cart_workflow()
    test_chat_ai()
    print("ALL TESTS PASSED SUCCESSFULLY!")
