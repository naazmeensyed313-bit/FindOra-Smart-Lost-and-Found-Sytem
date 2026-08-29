import os
import json
import base64
from typing import Tuple, Dict, Any, List
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

def get_client(api_key: str = None) -> genai.Client | None:
    api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return None
    
    # The google-genai SDK prioritizes GOOGLE_API_KEY and fails if it's invalid.
    # We remove it from os.environ here to force it to use the valid GEMINI_API_KEY.
    if "GOOGLE_API_KEY" in os.environ:
        del os.environ["GOOGLE_API_KEY"]
        
    try:
        return genai.Client(api_key=api_key)
    except Exception:
        return None

# Feature 1: AI Auto-Tagging
class ItemDetails(BaseModel):
    item_name: str = Field(description="A short, clear name for the item")
    category: str = Field(description="Must be one of: ID Card, Earphones, Charger, Water Bottle, Calculator, Lab Record, USB Drive, Book, Keys, Wallet, Laptop, Phone, Backpack, Glasses, Watch, Documents, Jewelry, Other")
    color: str = Field(description="Primary color of the item")
    description: str = Field(description="Detailed description including brand, condition, text on item, and unique marks.")

def auto_tag_image(image_bytes: bytes, api_key: str, mime_type: str = 'image/jpeg') -> dict | None:
    client = get_client(api_key)
    if not client: return None
    
    response = client.models.generate_content(
        model='gemini-3.6-flash',
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            "Analyze this lost/found item image and extract its details. If it's a person or inappropriate, return empty or safe generic details."
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ItemDetails,
            temperature=0.1
        )
    )
    return json.loads(response.text)

# Feature 5: Moderation
def moderate_content(text: str, image_bytes: bytes | None, api_key: str, mime_type: str = 'image/jpeg') -> Tuple[bool, str]:
    client = get_client(api_key)
    if not client: return True, "" # Passthrough if no AI
    
    contents = []
    if image_bytes:
        contents.append(types.Part.from_bytes(data=image_bytes, mime_type=mime_type))
    contents.append(f"Analyze this submission for a college lost and found portal: '{text}'. Check for: 1. Highly inappropriate content/NSFW, 2. Spam/Junk, 3. Sensitive PII (like full SSN/credit cards). Return JSON with boolean 'is_safe' and string 'reason' if not safe.")
    
    class ModerationResult(BaseModel):
        is_safe: bool
        reason: str
        
    try:
        response = client.models.generate_content(
            model='gemini-3.6-flash',
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ModerationResult,
                temperature=0.1
            )
        )
        res = json.loads(response.text)
        return res.get("is_safe", True), res.get("reason", "")
    except Exception:
        return True, ""

# Feature 4: Smart Search
class SearchFilters(BaseModel):
    query: str = Field(description="Main keywords to search for, empty if none")
    report_type: str = Field(description="One of: 'All', 'Lost', 'Found'")
    category: str = Field(description="One of: ID Card, Earphones, Charger, Water Bottle, Calculator, Lab Record, USB Drive, Book, Keys, Wallet, Laptop, Phone, Backpack, Glasses, Watch, Documents, Jewelry, Other. Default 'All'")
    color: str = Field(description="Color mentioned, or empty")

def extract_search_filters(natural_query: str, api_key: str) -> dict | None:
    client = get_client(api_key)
    if not client: return None
    
    try:
        response = client.models.generate_content(
            model='gemini-3.6-flash',
            contents=[f"Extract search filters from this natural language query for a lost and found system: '{natural_query}'"],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=SearchFilters,
                temperature=0.1
            )
        )
        return json.loads(response.text)
    except Exception:
        return None

# Feature 2: Matchmaker
class MatchEvaluation(BaseModel):
    confidence: int = Field(description="Score from 0 to 100 on how likely these are the exact same physical item")
    reasoning: str = Field(description="One short sentence explaining why")

def evaluate_match(lost_desc: str, found_desc: str, api_key: str) -> dict | None:
    client = get_client(api_key)
    if not client: return None
    
    prompt = f"Lost item description: {lost_desc}\nFound item description: {found_desc}\nEvaluate the probability these are the exact same item. Consider color, category, location, and unique details."
    try:
        response = client.models.generate_content(
            model='gemini-3.6-flash',
            contents=[prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=MatchEvaluation,
                temperature=0.1
            )
        )
        return json.loads(response.text)
    except Exception:
        return None

# Feature 3: Chatbot Agent
class ChatAction(BaseModel):
    reply_message: str = Field(description="Message to show to the user")
    is_report_complete: bool = Field(description="True if we have enough info to file a report (item name, category, color, location, description)")
    extracted_report_type: str = Field(description="'Lost' or 'Found' or empty")
    extracted_item_name: str = Field(description="Extracted item name or empty")
    extracted_category: str = Field(description="Matched category or empty")
    extracted_color: str = Field(description="Extracted color or empty")
    extracted_location: str = Field(description="Extracted location or empty")
    extracted_description: str = Field(description="Detailed description or empty")

def chat_agent_step(chat_history: list[dict], api_key: str) -> dict | None:
    client = get_client(api_key)
    if not client: return None
    
    system_prompt = "You are a helpful AI assistant for a college Lost & Found portal. Your goal is to gather information from the user to file either a 'Lost' or 'Found' report. You need: Report Type, Item Name, Category, Color, Location, and Description. Be conversational, concise, and helpful. Ask for missing details one by one."
    
    # format chat history for Gemini
    contents = []
    for msg in chat_history:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))
        
    try:
        response = client.models.generate_content(
            model='gemini-3.6-flash',
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                response_schema=ChatAction,
                temperature=0.3
            )
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"Chat API error: {e}")
        return str(e)
