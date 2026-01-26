from google import genai
import os

api_key = input("Enter API Key: ")
client = genai.Client(api_key=api_key)

print("Listing models...")
try:
    for m in client.models.list():
        print(f"- {m.name} (DisplayName: {m.display_name})")
except Exception as e:
    print(f"Error: {e}")
