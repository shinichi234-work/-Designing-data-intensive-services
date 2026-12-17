import random

from locust import HttpUser, between, task


class ShopUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        self.products = []
        self.user_ids = []
        self.order_ids = []
        products = self.client.get(
            "/api/catalog/products?limit=100", name="/api/catalog/products"
        )
        if products.status_code == 200:
            self.products = [
                {"id": p["id"], "price": float(p["price"])} for p in products.json()
            ]
        users = self.client.get("/api/users/?limit=50", name="/api/users")
        if users.status_code == 200:
            self.user_ids = [u["id"] for u in users.json()]

    @task(5)
    def view_products(self):
        self.client.get(
            "/api/catalog/products?limit=100", name="/api/catalog/products"
        )

    @task(3)
    def view_product(self):
        if self.products:
            pid = random.choice(self.products)["id"]
            self.client.get(
                f"/api/catalog/products/{pid}", name="/api/catalog/products/[id]"
            )

    @task(2)
    def create_order(self):
        if not (self.products and self.user_ids):
            return
        items = [
            {
                "product_id": p["id"],
                "price": p["price"],
                "quantity": random.randint(1, 3),
            }
            for p in random.sample(self.products, random.randint(1, 3))
        ]
        response = self.client.post(
            "/api/orders/",
            json={"user_id": random.choice(self.user_ids), "items": items},
            name="/api/orders",
        )
        if response.status_code == 201:
            self.order_ids.append(response.json()["order_id"])

    @task(1)
    def view_order(self):
        if self.order_ids:
            oid = random.choice(self.order_ids)
            self.client.get(f"/api/orders/{oid}", name="/api/orders/[id]")

    @task(1)
    def view_order_details(self):
        if self.order_ids:
            oid = random.choice(self.order_ids)
            self.client.get(
                f"/api/order-details/{oid}", name="/api/order-details/[id]"
            )