import os
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
print(f"API KEY present: {bool(api_key)}")

genai.configure(api_key=api_key)

print("\n--- Available models supporting generateContent ---")
try:
    for m in genai.list_models():
        if 'generateContent' in m.supported_generation_methods:
            print(f"- {m.name} (display: {m.display_name})")
except Exception as e:
    print(f"Error listing models: {e}")
