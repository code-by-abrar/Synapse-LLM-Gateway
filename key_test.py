import os
import sys
import requests

# Portal se banai hui API key environment variable mein set karein:
#   PowerShell:  $env:GATEWAY_API_KEY = "sk_gtwy_..."
#   Bash:        export GATEWAY_API_KEY=sk_gtwy_...
API_KEY = os.getenv("GATEWAY_API_KEY")
if not API_KEY:
    sys.exit("GATEWAY_API_KEY environment variable set nahi hai.")

url = "http://localhost:8000/v1/chat/completions"
headers = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json"
}

data = {
    "model": "openai/gpt-oss-120b", # Ya koi bhi aur model jo aapne backend pe configure kiya ho
    "messages": [
        {"role": "system", "content": "You are a helpful and concise assistant."},
        {"role": "user", "content": "Write a short paragraph about the future of AI."}
    ]
}

print("Generating text...\n")
response = requests.post(url, headers=headers, json=data)

if response.status_code == 200:
    response_data = response.json()
    
    # Generated text extract karne ka tareeqa:
    generated_text = response_data["choices"][0]["message"]["content"]
    
    print("--- Generated Text ---")
    print(generated_text)
    print("----------------------")
else:
    print(f"Error: {response.status_code}")
    print(response.text)
