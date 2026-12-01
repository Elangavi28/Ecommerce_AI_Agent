import os
import httpx
from typing import Optional, Dict, Any, List

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


class APIClient:
    def __init__(self, base_url: str = API_BASE_URL):
        self.base_url = base_url.rstrip("/")

    def _headers(self, token: Optional[str] = None) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def register(self, name: str, email: str, password: str) -> Dict[str, Any]:
        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.post("/auth/register", json={"name": name, "email": email, "password": password})
            if resp.status_code >= 400:
                try:
                    err = resp.json()
                    if "detail" in err:
                        if isinstance(err["detail"], list):
                            msg = "; ".join([d.get("msg", "") for d in err["detail"]])
                            raise ValueError(msg)
                        raise ValueError(str(err["detail"]))
                except ValueError as ve:
                    raise ve
                except Exception:
                    pass
            resp.raise_for_status()
            return resp.json()

    def login(self, email: str, password: str) -> Dict[str, Any]:
        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.post("/auth/login", json={"email": email, "password": password})
            if resp.status_code >= 400:
                try:
                    err = resp.json()
                    if "detail" in err:
                        if isinstance(err["detail"], list):
                            msg = "; ".join([d.get("msg", "") for d in err["detail"]])
                            raise ValueError(msg)
                        raise ValueError(str(err["detail"]))
                except ValueError as ve:
                    raise ve
                except Exception:
                    pass
            resp.raise_for_status()
            return resp.json()

    def get_me(self, token: str) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        try:
            with httpx.Client(base_url=self.base_url, timeout=5.0) as client:
                resp = client.get("/auth/me", headers=self._headers(token))
                return resp.json() if resp.status_code == 200 else None
        except Exception:
            return None

    def health(self) -> Dict[str, Any]:
        with httpx.Client(base_url=self.base_url, timeout=5.0) as client:
            return client.get("/health").json()

    def send_chat(self, message: str, session_id: Optional[str] = None, confirmed: bool = False, token: Optional[str] = None) -> Dict[str, Any]:
        with httpx.Client(base_url=self.base_url, timeout=45.0) as client:
            resp = client.post(
                "/chat",
                json={"message": message, "session_id": session_id, "confirmed": confirmed},
                headers=self._headers(token)
            )
            resp.raise_for_status()
            return resp.json()

    def get_chat_sessions(self, token: Optional[str] = None) -> List[Dict[str, Any]]:
        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.get("/chat/sessions", headers=self._headers(token))
            return resp.json() if resp.status_code == 200 else []

    def get_session_messages(self, session_id: str, token: Optional[str] = None) -> List[Dict[str, Any]]:
        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.get(f"/chat/sessions/{session_id}/messages", headers=self._headers(token))
            return resp.json() if resp.status_code == 200 else []

    def get_products(
        self,
        query: Optional[str] = None,
        category: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        sort: Optional[str] = None,
        limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        params = {}
        if query:
            params["query"] = query
        if category:
            params["category"] = category
        if min_price is not None:
            params["min_price"] = min_price
        if max_price is not None:
            params["max_price"] = max_price
        if sort:
            params["sort"] = sort
        if limit is not None:
            params["limit"] = limit

        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.get("/products", params=params)
            return resp.json() if resp.status_code == 200 else []

    def get_categories(self) -> List[Dict[str, Any]]:
        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.get("/categories")
            return resp.json() if resp.status_code == 200 else []

    def get_cart(self, coupon_code: Optional[str] = None, token: Optional[str] = None) -> Dict[str, Any]:
        params = {"coupon_code": coupon_code} if coupon_code else {}
        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.get("/cart", params=params, headers=self._headers(token))
            return resp.json() if resp.status_code == 200 else {"items": [], "subtotal": 0.0, "total": 0.0}

    def add_to_cart(self, product_id: int, quantity: int = 1, token: Optional[str] = None) -> Dict[str, Any]:
        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.post("/cart/items", json={"product_id": product_id, "quantity": quantity}, headers=self._headers(token))
            try:
                data = resp.json()
                if resp.status_code >= 400:
                    detail = data.get("detail") if isinstance(data, dict) else str(data)
                    return {"success": False, "error": detail or f"HTTP {resp.status_code}"}
                if isinstance(data, dict):
                    data["success"] = True
                    return data
                return {"success": True, "data": data}
            except Exception as e:
                return {"success": False, "error": str(e)}

    def update_cart_item(self, product_id: int, quantity: int, token: Optional[str] = None) -> Dict[str, Any]:
        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.patch(f"/cart/items/{product_id}", json={"quantity": quantity}, headers=self._headers(token))
            return resp.json()

    def remove_from_cart(self, product_id: int, token: Optional[str] = None) -> Dict[str, Any]:
        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.delete(f"/cart/items/{product_id}", headers=self._headers(token))
            return resp.json()

    def clear_cart(self, confirmed: bool = True, token: Optional[str] = None) -> Dict[str, Any]:
        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.post("/cart/clear", params={"confirmed": confirmed}, headers=self._headers(token))
            return resp.json()

    def checkout(self, coupon_code: Optional[str] = None, confirmed: bool = True, token: Optional[str] = None) -> Dict[str, Any]:
        with httpx.Client(base_url=self.base_url, timeout=15.0) as client:
            resp = client.post("/checkout", json={"coupon_code": coupon_code, "confirmed": confirmed}, headers=self._headers(token))
            return resp.json()

    def get_orders(self, token: Optional[str] = None) -> List[Dict[str, Any]]:
        with httpx.Client(base_url=self.base_url, timeout=10.0) as client:
            resp = client.get("/orders", headers=self._headers(token))
            return resp.json() if resp.status_code == 200 else []


api = APIClient()
