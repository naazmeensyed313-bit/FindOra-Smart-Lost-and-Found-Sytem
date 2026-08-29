import os

def update_app():
    with open("app.py", "r", encoding="utf-8") as f:
        content = f.read()

    # 1. Imports and NAV_PAGES
    import_target = """import pandas as pd\nimport streamlit as st\n\nAPP_TITLE = "FindOra\""""
    import_repl = """import pandas as pd\nimport streamlit as st\n\nfrom ai_features import auto_tag_image, moderate_content, extract_search_filters, evaluate_match, chat_agent_step\n\nAPP_TITLE = "FindOra\""""
    content = content.replace(import_target, import_repl)

    nav_target = """NAV_PAGES = [\n    "Dashboard", "Register", "Sign In", "Report Lost", "Report Found",\n    "Search", "Match Engine", "My Reports", "Analytics",\n]"""
    nav_repl = """NAV_PAGES = [\n    "Dashboard", "Register", "Sign In", "Report Lost", "Report Found",\n    "Search", "Match Engine", "My Reports", "Analytics", "AI Assistant",\n]"""
    content = content.replace(nav_target, nav_repl)

    # 2. render_report (Replacing the whole function)
    report_start = "def render_report(report_type: str) -> None:"
    report_end = "def render_reporter_contact(label: str, row: sqlite3.Row) -> None:"
    
    report_replacement = '''def render_report(report_type: str) -> None:
    user = require_login()
    if not user:
        return
    
    icon = "📌" if report_type == "Lost" else "✅"
    st.markdown(f"## {icon} Report {report_type} Item", unsafe_allow_html=True)
    
    prefix = f"{report_type}_"
    if f"{prefix}item_name" not in st.session_state:
        st.session_state[f"{prefix}item_name"] = ""
        st.session_state[f"{prefix}category"] = ITEM_CATEGORIES[0]
        st.session_state[f"{prefix}color"] = ""
        st.session_state[f"{prefix}location"] = COMMON_LOCATIONS[0]
        st.session_state[f"{prefix}description"] = ""

    st.markdown("---")
    st.markdown("### 📸 Item Photo (Highly Recommended)")
    photo = st.file_uploader(
        "Choose image file",
        type=None,
        help="Recommended: Clear, well-lit photo. Max 200MB. Any image format is allowed."
    )
    
    api_key = st.session_state.get("gemini_api_key", "")
    if photo and api_key:
        if st.button("✨ Auto-fill with AI", use_container_width=True):
            with st.spinner("AI is analyzing the image..."):
                res = auto_tag_image(photo.getvalue(), api_key)
                if res:
                    st.session_state[f"{prefix}item_name"] = res.get("item_name", "")
                    cat = res.get("category", "")
                    if cat in ITEM_CATEGORIES:
                        st.session_state[f"{prefix}category"] = cat
                    st.session_state[f"{prefix}color"] = res.get("color", "")
                    st.session_state[f"{prefix}description"] = res.get("description", "")
                    st.success("✅ Form auto-filled based on image!")
                    st.rerun()

    if photo:
        with st.expander("👁️ Preview Photo"):
            render_item_image(
                photo,
                "This format was accepted, but Streamlit cannot preview it here.",
                use_container_width=True,
            )

    col1, col2 = st.columns(2)
    item_name = col1.text_input("🔹 Item Name", value=st.session_state[f"{prefix}item_name"])
    
    cat_index = ITEM_CATEGORIES.index(st.session_state[f"{prefix}category"]) if st.session_state[f"{prefix}category"] in ITEM_CATEGORIES else 0
    category = col2.selectbox("🏷️ Category", ITEM_CATEGORIES, index=cat_index)
    
    color = col1.text_input("🎨 Color/Mark", value=st.session_state[f"{prefix}color"])
    location = col2.selectbox("📍 Location", COMMON_LOCATIONS, index=COMMON_LOCATIONS.index(st.session_state[f"{prefix}location"]) if st.session_state[f"{prefix}location"] in COMMON_LOCATIONS else 0)
    
    condition = col1.selectbox("⚙️ Condition", CONDITION_OPTIONS)
    event_date = col2.date_input("📅 Date")
    
    description = st.text_area("📝 Description", value=st.session_state[f"{prefix}description"], height=100)
    
    st.markdown("---")
    if st.button(f"🚀 Submit {report_type} Report", use_container_width=True):
        if not all([item_name, color, location, description]):
            st.error("❌ Please fill all required fields!")
            return
            
        with st.spinner("Processing submission..."):
            if api_key:
                is_safe, reason = moderate_content(description, photo.getvalue() if photo else None, api_key)
                if not is_safe:
                    st.error(f"⚠️ Submission blocked by AI Moderation: {reason}")
                    return
        
        image_path = save_image(photo) if photo else None
        item_id = add_item(user["id"], report_type, item_name, category, color, location, condition, event_date, description, image_path)
        
        for k in ["item_name", "category", "color", "location", "description"]:
            if f"{prefix}{k}" in st.session_state:
                del st.session_state[f"{prefix}{k}"]
                
        st.balloons()
        st.success(f"✅ {report_type} item reported successfully!")
        st.info(f"📌 Your Item ID: **#{item_id}** | Share this ID for tracking!")


'''
    
    start_idx = content.find(report_start)
    end_idx = content.find(report_end)
    content = content[:start_idx] + report_replacement + content[end_idx:]

    # 3. render_search
    search_start = "def render_search() -> None:\n    st.markdown(\"### 🔍 Search Items\")\n    user = st.session_state.get(\"user\")\n\n    with st.form(\"search_form\"):\n        col1, col2, col3, col4 = st.columns([2, 1, 1, 1])\n        query = col1.text_input(\"🔎 Search keyword\")\n        report_type = col2.selectbox(\"Type\", [\"All\", \"Lost\", \"Found\"])\n        category = col3.selectbox(\"Category\", [\"All\"] + ITEM_CATEGORIES)\n        condition = col4.selectbox(\"Condition\", [\"All\"] + CONDITION_OPTIONS)\n        submitted = st.form_submit_button(\"🚀 Search\", use_container_width=True)\n\n    if submitted:\n        st.session_state[\"search_filters\"] = {\n            \"report_type\": report_type,\n            \"query\": query,\n            \"category\": category,\n            \"condition\": condition,\n        }"
    
    search_replacement = """def render_search() -> None:
    st.markdown("### 🔍 Search Items")
    user = st.session_state.get("user")
    api_key = st.session_state.get("gemini_api_key", "")

    use_ai = st.toggle("✨ Natural Language Search (AI)") if api_key else False

    if use_ai:
        nl_query = st.text_input("💬 Tell me what you're looking for (e.g. 'I lost my red hydroflask near the cafeteria')")
        submitted = st.button("🚀 AI Search", use_container_width=True)
        if submitted and nl_query:
            with st.spinner("AI is extracting search filters..."):
                res = extract_search_filters(nl_query, api_key)
                if res:
                    st.session_state["search_filters"] = {
                        "report_type": res.get("report_type", "All"),
                        "query": res.get("query", ""),
                        "category": res.get("category", "All") if res.get("category") in ITEM_CATEGORIES else "All",
                        "condition": "All",
                    }
                    st.success(f"AI filters applied!")
                else:
                    st.error("AI couldn't process the query.")
    else:
        with st.form("search_form"):
            col1, col2, col3, col4 = st.columns([2, 1, 1, 1])
            query = col1.text_input("🔎 Search keyword")
            report_type = col2.selectbox("Type", ["All", "Lost", "Found"])
            category = col3.selectbox("Category", ["All"] + ITEM_CATEGORIES)
            condition = col4.selectbox("Condition", ["All"] + CONDITION_OPTIONS)
            submitted = st.form_submit_button("🚀 Search", use_container_width=True)

        if submitted:
            st.session_state["search_filters"] = {
                "report_type": report_type,
                "query": query,
                "category": category,
                "condition": condition,
            }"""
    
    content = content.replace(search_start, search_replacement)

    # 4. render_matches
    match_target = """        with col_detail:
            st.markdown(f'<div class="match-detail-line"><strong>Lost by:</strong> {match["Lost Reporter"]}</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="match-detail-line"><strong>Found by:</strong> {match["Found Reporter"]}</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="match-detail-line"><strong>Location:</strong> {match["Location"]} &nbsp; | &nbsp; <strong>Category:</strong> {match["Category"]}</div>', unsafe_allow_html=True)
            st.caption("Click Contact Finder to save a recovery request and view contact details.")"""
            
    match_repl = """        with col_detail:
            st.markdown(f'<div class="match-detail-line"><strong>Lost by:</strong> {match["Lost Reporter"]}</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="match-detail-line"><strong>Found by:</strong> {match["Found Reporter"]}</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="match-detail-line"><strong>Location:</strong> {match["Location"]} &nbsp; | &nbsp; <strong>Category:</strong> {match["Category"]}</div>', unsafe_allow_html=True)
            
            api_key = st.session_state.get("gemini_api_key", "")
            if api_key:
                if st.button("✨ Evaluate Match with AI", key=f"ai_eval_{idx}"):
                    with st.spinner("AI evaluating..."):
                        ai_res = evaluate_match(lost_row["description"], found_row["description"], api_key)
                        if ai_res:
                            st.info(f"**AI Confidence:** {ai_res.get('confidence')}%\\n**Reasoning:** {ai_res.get('reasoning')}")
                            
            st.caption("Click Contact Finder to save a recovery request and view contact details.")"""
            
    content = content.replace(match_target, match_repl)

    # 5. render_ai_assistant
    ai_assistant_code = """
def render_ai_assistant() -> None:
    st.markdown("### 💬 AI Chatbot Assistant")
    user = require_login()
    if not user: return
    
    api_key = st.session_state.get("gemini_api_key", "")
    if not api_key:
        st.warning("Please configure your Gemini API Key in the sidebar to use the AI Assistant.")
        return
        
    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = [{"role": "assistant", "content": "Hi! I'm the FindOra AI Assistant. I can help you report a lost or found item. To get started, did you lose something or find something?"}]
        
    for msg in st.session_state["chat_history"]:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])
            
    prompt = st.chat_input("Say something...")
    if prompt:
        st.session_state["chat_history"].append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.write(prompt)
            
        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                res = chat_agent_step(st.session_state["chat_history"], api_key)
                if res:
                    reply = res.get("reply_message", "I didn't quite get that.")
                    st.write(reply)
                    st.session_state["chat_history"].append({"role": "assistant", "content": reply})
                    
                    if res.get("is_report_complete"):
                        st.success("✅ Information gathered! Filing report...")
                        try:
                            from datetime import date
                            rt = res.get("extracted_report_type")
                            if rt not in ["Lost", "Found"]: rt = "Lost"
                            cat = res.get("extracted_category")
                            if cat not in ITEM_CATEGORIES: cat = "Other"
                            loc = res.get("extracted_location")
                            if loc not in COMMON_LOCATIONS: loc = "Other"
                            
                            item_id = add_item(
                                user["id"], rt, res.get("extracted_item_name", "Unknown Item"),
                                cat, res.get("extracted_color", "Unknown"), loc, "Good", date.today(),
                                res.get("extracted_description", "Reported via AI")
                            )
                            st.success(f"Report filed successfully! Item ID: #{item_id}")
                            st.session_state["chat_history"].append({"role": "assistant", "content": f"I've successfully filed the report for you! Your item ID is #{item_id}."})
                        except Exception as e:
                            st.error(f"Failed to file report: {e}")
                else:
                    st.write("Sorry, I encountered an error.")

"""
    # Insert render_ai_assistant before main()
    main_target = "def main() -> None:"
    content = content.replace(main_target, ai_assistant_code + main_target)

    # 6. Sidebar API Key configuration
    sidebar_target = """    with st.sidebar:\n        st.title("🔍 Menu")"""
    sidebar_repl = """    with st.sidebar:\n        st.title("🔍 Menu")\n        st.markdown("---")\n        api_key_input = st.text_input("🔑 Gemini API Key", value=st.session_state.get("gemini_api_key", ""), type="password")\n        if api_key_input:\n            st.session_state["gemini_api_key"] = api_key_input\n        st.markdown("---")"""
    content = content.replace(sidebar_target, sidebar_repl)

    # 7. Add AI Assistant to routing
    routing_target = """    elif page == "My Reports":\n        render_my_records()"""
    routing_repl = """    elif page == "My Reports":\n        render_my_records()\n    elif page == "AI Assistant":\n        render_ai_assistant()"""
    content = content.replace(routing_target, routing_repl)

    with open("app.py", "w", encoding="utf-8") as f:
        f.write(content)

if __name__ == "__main__":
    update_app()
