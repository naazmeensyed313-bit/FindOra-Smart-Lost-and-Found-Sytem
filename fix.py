import re

with open('ai_features.py', 'r', encoding='utf-8') as f:
    content = f.read()

content = content.replace('gemini-2.5-flash', 'gemini-2.5-pro')

old_chat = """    # format chat history for Gemini
    contents = [system_prompt]
    for msg in chat_history:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))
        
    try:
        response = client.models.generate_content(
            model='gemini-2.5-pro',
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ChatAction,
                temperature=0.3
            )
        )"""

new_chat = """    # format chat history for Gemini
    contents = []
    for msg in chat_history:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))
        
    try:
        response = client.models.generate_content(
            model='gemini-2.5-pro',
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json",
                response_schema=ChatAction,
                temperature=0.3
            )
        )"""

content = content.replace(old_chat, new_chat)

with open('ai_features.py', 'w', encoding='utf-8') as f:
    f.write(content)
print("Done")
