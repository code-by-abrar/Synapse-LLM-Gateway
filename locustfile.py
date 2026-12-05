import uuid
from locust import HttpUser, task, between

class LLMGatewayUser(HttpUser):
    # Wait between 0.5 to 1.5 seconds between tasks
    wait_time = between(0.5, 1.5)
    
    def on_start(self):
        """
        Runs on user startup: registers a new user to obtain a unique API key.
        """
        self.email = f"locust_{uuid.uuid4().hex[:8]}@example.com"
        self.password = "locustpassword123"
        
        # Register user
        payload = {
            "email": self.email,
            "password": self.password
        }
        with self.client.post("/api/auth/register", json=payload, catch_response=True) as response:
            if response.status_code == 201:
                data = response.json()
                self.api_key = data["api_key"]
                self.headers = {"Authorization": f"Bearer {self.api_key}"}
            else:
                response.failure(f"Failed to register user: {response.text}")
                self.headers = {}

    @task(3)
    def chat_completions(self):
        """
        Simulate chat completion requests.
        """
        if not hasattr(self, "headers") or not self.headers:
            return
            
        payload = {
            "model": "openai/gpt-oss-120b",
            "messages": [
                {"role": "user", "content": "What is reinforcement learning?"}
            ],
            "temperature": 0.7
        }
        
        # Catch 429 rate limit responses as expected behavior rather than errors
        with self.client.post("/v1/chat/completions", json=payload, headers=self.headers, catch_response=True) as response:
            if response.status_code == 200:
                response.success()
            elif response.status_code == 429:
                response.success() # Rate limit hit is expected under heavy load
            else:
                response.failure(f"Unexpected status code {response.status_code}: {response.text}")

    @task(1)
    def health_check(self):
        """
        Periodically hit the health check endpoint.
        """
        self.client.get("/health")
