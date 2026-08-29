import os
import re

with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

sidebar_input = """        st.markdown("---")
        api_key_input = st.text_input("🔑 Gemini API Key", value=st.session_state.get("gemini_api_key", ""), type="password")
        if api_key_input:
            st.session_state["gemini_api_key"] = api_key_input
        st.markdown("---")
"""
content = content.replace(sidebar_input, '')

# also remove a version that doesn't have the trailing newline just in case
sidebar_input2 = """        st.markdown("---")
        api_key_input = st.text_input("🔑 Gemini API Key", value=st.session_state.get("gemini_api_key", ""), type="password")
        if api_key_input:
            st.session_state["gemini_api_key"] = api_key_input
        st.markdown("---")"""
content = content.replace(sidebar_input2, '')

content = content.replace('st.session_state.get("gemini_api_key", "")', 'os.environ.get("GEMINI_API_KEY", "")')

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print("Done")
