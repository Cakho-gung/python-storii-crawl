from google import genai
import os

# Create a client (assuming API key is not needed for just instantiation if passed later, 
# but for listing models we need a valid key. 
# Since I can't interactively ask for key here easily without user input, 
# I'll ask user to run it or just rely on my previous knowledge/docs if possible.
# Actually, I can use the API key if I knew it, but I don't.
# I will try to handle the error in the module directly by using getattr or just printing dir in the exception message for the user to see, 
# OR I can just try to iterate and print all attributes in a try-except block in the app.

# Let's try to fix it based on common SDK patterns first. 
# It's likely `supported_generation_methods` is not there.
# Let's just list all models regardless of method for now, or check typical attributes.

# But to be sure, I'll write a script that the user can run IF they want, 
# but better yet, I will update the translate_module to be more robust.

# Update debug_models.py to inspect one model
api_key = input("Enter API Key: ")
client = genai.Client(api_key=api_key)

print("Inspecting first model...")
try:
    for m in client.models.list():
        print(f"Name: {m.name}")
        print(f"Attributes: {dir(m)}")
        break
except Exception as e:
    print(f"Error: {e}")
