from locust import HttpUser, between, task


class CatalogUser(HttpUser):
    wait_time = between(0.05, 0.2)

    def on_start(self):
        self.client.headers.update({"Host": "shop.local"})

    @task(4)
    def list_products(self):
        self.client.get(
            "/api/catalog/products?limit=100",
            name="/api/catalog/products",
        )

    @task
    def product(self):
        self.client.get(
            "/api/catalog/products/1",
            name="/api/catalog/products/[id]",
        )
