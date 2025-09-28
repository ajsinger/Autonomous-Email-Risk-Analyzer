import os
from google import genai

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
model = "gemini-2.5-flash"

resp = client.models.generate_content(
    model=model,
    contents="Say only: ok"
)

print("Response:", resp.text)
