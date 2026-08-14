from locust import HttpUser, task, between
import string
import random
import os
from locust.exception import StopUser

class ShortenerUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        session_cookie = os.getenv("LOCUST_SESSION_COOKIE")
        if not session_cookie:
            raise StopUser("Set LOCUST_SESSION_COOKIE to a signed-in session cookie")
        self.client.cookies.set("session", session_cookie)
        # We assume there are some URLs populated to simulate the 90/10 load correctly.
        # Ideally, we should seed the database. Here we just maintain a local list
        # of created aliases to query. If none exist, we will mostly get 404s until we create some.
        self.created_aliases = []

    @task(1)
    def create_short_url(self):
        original_url = f"https://example.com/{''.join(random.choices(string.ascii_letters, k=10))}"
        response = self.client.post("/shorten", json={"original_url": original_url})
        if response.status_code == 200:
            data = response.json()
            if "short_url" in data:
                # Extract alias assuming short_url format is somewhat like http://domain/alias
                # Or just use the fact that the alias is usually the path.
                alias = data["short_url"].split("/")[-1]
                self.created_aliases.append(alias)

    @task(9)
    def access_short_url(self):
        if not self.created_aliases:
            return
        
        alias = random.choice(self.created_aliases)
        # Assuming the root path /alias redirects to original url
        self.client.get(f"/{alias}", allow_redirects=False)
