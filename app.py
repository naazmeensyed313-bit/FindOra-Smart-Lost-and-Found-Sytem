from __future__ import annotations

import hashlib
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

import pandas as pd
import streamlit as st

import os
from dotenv import load_dotenv

load_dotenv(override=True)

from ai_features import auto_tag_image, moderate_content, extract_search_filters, evaluate_match, chat_agent_step

APP_TITLE = "FindOra"
DB_PATH = Path(__file__).with_name("findora.db")
IMAGES_DIR = Path(__file__).with_name("images")
IMAGES_DIR.mkdir(exist_ok=True)

ITEM_CATEGORIES = [
    "ID Card", "Earphones", "Charger", "Water Bottle", "Calculator", "Lab Record",
    "USB Drive", "Book", "Keys", "Wallet", "Laptop", "Phone", "Backpack", "Glasses",
    "Watch", "Documents", "Jewelry", "Other",
]
COMMON_LOCATIONS = [
    "Main Block", "Library", "Cafeteria", "Computer Lab", "Science Lab", "Auditorium",
    "Sports Ground", "Parking Area", "Hostel", "Bus Stop", "Gate", "Washroom", "Corridor",
    "Classroom", "Other",
]
CONDITION_OPTIONS = ["Excellent", "Good", "Fair", "Poor"]
NAV_PAGES = [
    "Dashboard", "Register", "Sign In", "Report Lost", "Report Found",
    "Search", "Match Engine", "My Reports", "Analytics", "AI Assistant",
]


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@st.cache_resource
def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                roll_no TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL,
                phone TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                report_type TEXT NOT NULL CHECK(report_type IN ('Lost', 'Found')),
                item_name TEXT NOT NULL,
                category TEXT NOT NULL,
                color TEXT NOT NULL,
                location TEXT NOT NULL,
                condition TEXT NOT NULL DEFAULT 'Good',
                event_date TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open',
                image_path TEXT,
                views INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS recovery_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lost_item_id INTEGER NOT NULL,
                found_item_id INTEGER NOT NULL,
                requester_id INTEGER NOT NULL,
                finder_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'Sent',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(lost_item_id, found_item_id, requester_id),
                FOREIGN KEY (lost_item_id) REFERENCES items(id),
                FOREIGN KEY (found_item_id) REFERENCES items(id),
                FOREIGN KEY (requester_id) REFERENCES users(id),
                FOREIGN KEY (finder_id) REFERENCES users(id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, item_id),
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (item_id) REFERENCES items(id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                item_id INTEGER,
                notification_type TEXT,
                is_read INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id),
                FOREIGN KEY (item_id) REFERENCES items(id)
            )
            """
        )


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def create_user(name: str, roll_no: str, email: str, phone: str, password: str) -> tuple[bool, str]:
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO users (name, roll_no, email, phone, password_hash) VALUES (?, ?, ?, ?, ?)",
                (name.strip(), roll_no.strip().upper(), email.strip(), phone.strip(), hash_password(password)),
            )
        return True, "✅ Registration successful. Sign in now!"
    except sqlite3.IntegrityError:
        return False, "❌ Roll number already exists."


def authenticate_user(roll_no: str, password: str) -> sqlite3.Row | None:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM users WHERE roll_no = ? AND password_hash = ?",
            (roll_no.strip().upper(), hash_password(password)),
        ).fetchone()


def save_image(uploaded_file) -> str | None:
    try:
        if uploaded_file is None:
            return None
        file_hash = hashlib.md5(uploaded_file.getvalue()).hexdigest()
        ext = Path(uploaded_file.name).suffix
        filename = f"{file_hash}{ext}"
        filepath = IMAGES_DIR / filename
        with open(filepath, "wb") as f:
            f.write(uploaded_file.getvalue())
        return str(filepath)
    except Exception:
        return None


def render_item_image(image_source, unavailable_text: str = "Preview unavailable for this image format.", **kwargs) -> bool:
    try:
        st.image(image_source, **kwargs)
        return True
    except Exception:
        st.caption(unavailable_text)
        return False


def add_item(user_id: int, report_type: str, item_name: str, category: str, color: str,
             location: str, condition: str, event_date: date, description: str, image_path: str | None = None) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO items (user_id, report_type, item_name, category, color, location,
               condition, event_date, description, image_path)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, report_type, item_name.strip(), category, color.strip(), location.strip(),
             condition, event_date.isoformat(), description.strip(), image_path),
        )
        item_id = cursor.lastrowid
        conn.commit()
        return item_id


def increment_item_views(item_id: int) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE items SET views = views + 1 WHERE id = ?", (item_id,))
        conn.commit()


def add_notification(user_id: int, message: str, item_id: int = None, notif_type: str = "general") -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO notifications (user_id, message, item_id, notification_type) VALUES (?, ?, ?, ?)",
            (user_id, message, item_id, notif_type),
        )
        conn.commit()


def get_item_with_reporter(item_id: int) -> sqlite3.Row | None:
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT
                i.*,
                u.name AS reporter_name,
                u.roll_no AS reporter_roll_no,
                u.email AS reporter_email,
                u.phone AS reporter_phone
            FROM items i
            JOIN users u ON u.id = i.user_id
            WHERE i.id = ?
            """,
            (item_id,),
        ).fetchone()


def create_recovery_request(lost_item_id: int, found_item_id: int, requester_id: int) -> tuple[bool, str]:
    lost_item = get_item_with_reporter(lost_item_id)
    found_item = get_item_with_reporter(found_item_id)
    if not lost_item or not found_item:
        return False, "Could not find this matched record."

    if lost_item["report_type"] != "Lost" or found_item["report_type"] != "Found":
        return False, "Recovery requests must connect one lost report with one found report."

    if lost_item["status"] != "Open" or found_item["status"] != "Open":
        return False, "This item is no longer open for recovery."

    if lost_item["user_id"] != requester_id:
        return False, "Select one of your own lost reports before contacting the finder."

    if found_item["user_id"] == requester_id:
        return False, "This found item is already reported by you."

    requester = None
    with get_connection() as conn:
        requester = conn.execute("SELECT * FROM users WHERE id = ?", (requester_id,)).fetchone()
        try:
            conn.execute(
                """
                INSERT INTO recovery_requests (lost_item_id, found_item_id, requester_id, finder_id)
                VALUES (?, ?, ?, ?)
                """,
                (lost_item_id, found_item_id, requester_id, found_item["user_id"]),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            return False, "You already contacted the finder for this match."

    requester_name = requester["name"] if requester else "A student"
    add_notification(
        found_item["user_id"],
        f"{requester_name} wants to recover their lost item from your found report: {found_item['item_name']}.",
        found_item_id,
        "recovery_request",
    )
    return True, "Finder contacted. Your recovery request has been saved."


def get_unread_notifications(user_id: int) -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM notifications WHERE user_id = ? AND is_read = 0 ORDER BY created_at DESC LIMIT 10",
            (user_id,),
        ).fetchall()


def mark_notification_read(notif_id: int) -> None:
    with get_connection() as conn:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
        conn.commit()


def add_to_favorites(user_id: int, item_id: int) -> bool:
    try:
        with get_connection() as conn:
            conn.execute("INSERT INTO favorites (user_id, item_id) VALUES (?, ?)", (user_id, item_id))
            conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def remove_from_favorites(user_id: int, item_id: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM favorites WHERE user_id = ? AND item_id = ?", (user_id, item_id))
        conn.commit()


def is_favorited(user_id: int, item_id: int) -> bool:
    with get_connection() as conn:
        return conn.execute(
            "SELECT id FROM favorites WHERE user_id = ? AND item_id = ?", (user_id, item_id)
        ).fetchone() is not None


def get_user_favorites(user_id: int) -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            """SELECT i.* FROM items i JOIN favorites f ON i.id = f.item_id
               WHERE f.user_id = ? AND i.status = 'Open' ORDER BY f.created_at DESC""",
            (user_id,),
        ).fetchall()


def get_trending_items() -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            """SELECT * FROM items WHERE status = 'Open' ORDER BY views DESC, created_at DESC LIMIT 10"""
        ).fetchall()


def get_top_finders() -> list[dict]:
    with get_connection() as conn:
        results = conn.execute(
            """SELECT u.name, u.roll_no, COUNT(*) as claimed_count
               FROM items i JOIN users u ON i.user_id = u.id
               WHERE i.report_type = 'Found' AND i.status = 'Claimed'
               GROUP BY u.id ORDER BY claimed_count DESC LIMIT 10"""
        ).fetchall()
        return [{"Finder": r["name"], "Roll No": r["roll_no"], "Items Found": r["claimed_count"]} for r in results]


def fetch_items(report_type: str | None = None, query: str = "", category: str = "All", condition: str = "All") -> list[sqlite3.Row]:
    filters = ["1 = 1"]
    params: list[str] = []
    if report_type and report_type != "All":
        filters.append("i.report_type = ?")
        params.append(report_type)
    if category != "All":
        filters.append("i.category = ?")
        params.append(category)
    if condition != "All":
        filters.append("i.condition = ?")
        params.append(condition)
    if query.strip():
        filters.append("(i.item_name LIKE ? OR i.color LIKE ? OR i.location LIKE ? OR i.description LIKE ?)")
        keyword = f"%{query.strip()}%"
        params.extend([keyword] * 4)

    sql = f"""SELECT i.id, i.user_id, i.report_type, i.item_name, i.category, i.color, i.location,
              i.condition, i.event_date, i.description, i.status, i.image_path, i.views, i.created_at,
              u.name AS reporter_name, u.roll_no, u.phone, u.email
              FROM items i JOIN users u ON u.id = i.user_id
              WHERE {' AND '.join(filters)} ORDER BY i.created_at DESC"""
    with get_connection() as conn:
        return conn.execute(sql, params).fetchall()


def fetch_user_items(user_id: int) -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM items WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()


def mark_item_recovered(item_id: int, user_id: int) -> tuple[bool, str]:
    item = get_item_with_reporter(item_id)
    if not item:
        return False, "Could not find this report."
    if item["user_id"] != user_id:
        return False, "You can only update your own reports."
    if item["status"] == "Claimed":
        return False, "This report is already marked recovered."

    with get_connection() as conn:
        conn.execute("UPDATE items SET status = 'Claimed' WHERE id = ?", (item_id,))
        if item["report_type"] == "Lost":
            conn.execute(
                """
                UPDATE items
                SET status = 'Claimed'
                WHERE id IN (
                    SELECT found_item_id FROM recovery_requests WHERE lost_item_id = ?
                )
                """,
                (item_id,),
            )
            conn.execute(
                "UPDATE recovery_requests SET status = 'Completed' WHERE lost_item_id = ?",
                (item_id,),
            )
        elif item["report_type"] == "Found":
            conn.execute(
                """
                UPDATE items
                SET status = 'Claimed'
                WHERE id IN (
                    SELECT lost_item_id FROM recovery_requests WHERE found_item_id = ?
                )
                """,
                (item_id,),
            )
            conn.execute(
                "UPDATE recovery_requests SET status = 'Completed' WHERE found_item_id = ?",
                (item_id,),
            )
        conn.commit()

    return True, "Marked as recovered. Dashboard stats will update now."


def fetch_user_open_items(user_id: int, report_type: str) -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            """SELECT * FROM items
               WHERE user_id = ? AND report_type = ? AND status = 'Open'
               ORDER BY created_at DESC""",
            (user_id, report_type),
        ).fetchall()


def match_score(lost_item: sqlite3.Row, found_item: sqlite3.Row) -> int:
    score = 0
    if lost_item["category"] == found_item["category"]:
        score += 35
    if lost_item["color"].strip().lower() == found_item["color"].strip().lower():
        score += 20
    if lost_item["location"] == found_item["location"]:
        score += 20
    lost_words = set((lost_item["item_name"] + " " + lost_item["description"]).lower().split())
    found_words = set((found_item["item_name"] + " " + found_item["description"]).lower().split())
    score += min(len(lost_words.intersection(found_words)) * 5, 25)
    return min(score, 100)


@st.cache_data(ttl=60)
def find_matches() -> list[dict]:
    lost_items = fetch_items("Lost")
    found_items = fetch_items("Found")
    matches = []
    for lost in lost_items:
        if lost["status"] != "Open":
            continue
        for found in found_items:
            if found["status"] != "Open":
                continue
            score = match_score(lost, found)
            if score >= 45:
                matches.append({
                    "Match %": score,
                    "Lost Item": f"#{lost['id']} - {lost['item_name']}",
                    "Found Item": f"#{found['id']} - {found['item_name']}",
                    "Category": lost["category"],
                    "Color": found["color"],
                    "Location": found["location"],
                    "Lost Reporter": lost["reporter_name"],
                    "Found Reporter": found["reporter_name"],
                })
    return sorted(matches, key=lambda x: x["Match %"], reverse=True)


@st.cache_data(ttl=60)
def get_analytics() -> dict:
    with get_connection() as conn:
        all_items = conn.execute("SELECT * FROM items").fetchall()
        lost_count = sum(1 for i in all_items if i["report_type"] == "Lost")
        found_count = sum(1 for i in all_items if i["report_type"] == "Found")
        recovered_lost_count = sum(
            1 for i in all_items if i["report_type"] == "Lost" and i["status"] == "Claimed"
        )
        recovery_rate = (recovered_lost_count / lost_count * 100) if lost_count > 0 else 0
        return {
            "lost": lost_count,
            "found": found_count,
            "claimed": recovered_lost_count,
            "open": sum(1 for i in all_items if i["status"] == "Open"),
            "recovery_rate": recovery_rate,
            "total_views": sum(i["views"] for i in all_items),
            "total_items": len(all_items),
        }


def require_login() -> sqlite3.Row | None:
    user = st.session_state.get("user")
    if user is None:
        st.info("🔐 Please sign in to use FindOra.")
    return user


def inject_scifi_theme() -> None:
    st.markdown(
        """
        <style>
            /* Dark Sci-Fi Theme Global */
            :root {
                --primary: #0a1428;
                --secondary: #1a2332;
                --accent: #00d9ff;
                --neon-purple: #b800ff;
                --neon-cyan: #00d9ff;
                --neon-pink: #ff006b;
                --text-light: #e0e0e0;
            }
            
            * { box-sizing: border-box; }
            
            /* Animated Background */
            html, body, #root, .stApp, .stAppViewContainer {
                min-height: 100vh !important;
            }

            .stApp {
                background:
                    linear-gradient(115deg, rgba(2, 8, 20, 0.98) 0%, rgba(7, 20, 42, 0.98) 52%, rgba(5, 31, 48, 0.98) 100%),
                    linear-gradient(rgba(0, 217, 255, 0.06) 1px, transparent 1px),
                    linear-gradient(90deg, rgba(0, 217, 255, 0.05) 1px, transparent 1px);
                background-size: auto, 72px 72px, 72px 72px;
                position: relative;
            }

            .stAppViewContainer {
                position: relative !important;
                min-height: 100vh !important;
            }

            .block-container {
                position: relative;
                z-index: 1;
                min-height: calc(100vh - 0.5rem);
            }

            [data-testid="stHeader"] {
                height: 0 !important;
                min-height: 0 !important;
                background: transparent !important;
            }
            
            .stApp::before {
                content: '';
                position: fixed;
                top: 0;
                left: 0;
                width: 100%;
                height: 100%;
                background:
                    linear-gradient(120deg, transparent 0 42%, rgba(0, 217, 255, 0.08) 43%, transparent 44% 100%),
                    linear-gradient(240deg, transparent 0 55%, rgba(184, 0, 255, 0.08) 56%, transparent 57% 100%),
                    repeating-linear-gradient(90deg, rgba(255,255,255,0.02) 0 1px, transparent 1px 120px);
                pointer-events: none;
                z-index: 0;
                opacity: 0.8;
            }

            .stApp::after {
                content: '';
                position: fixed;
                left: 16%;
                right: 2%;
                bottom: -24%;
                height: 55vh;
                background:
                    linear-gradient(rgba(0, 217, 255, 0.20) 1px, transparent 1px),
                    linear-gradient(90deg, rgba(0, 217, 255, 0.12) 1px, transparent 1px);
                background-size: 42px 42px;
                transform: perspective(760px) rotateX(64deg);
                transform-origin: bottom center;
                pointer-events: none;
                z-index: 0;
                opacity: 0.22;
                mask-image: linear-gradient(to top, rgba(0,0,0,0.9), transparent 76%);
            }
            
            /* Hero Section - Sci-Fi Style */
            .hero {
                background: linear-gradient(135deg, rgba(0, 217, 255, 0.1) 0%, rgba(184, 0, 255, 0.1) 50%, rgba(255, 0, 107, 0.08) 100%);
                border: 2px solid rgba(0, 217, 255, 0.3);
                border-radius: 20px;
                padding: 3rem 3rem;
                color: white;
                margin-bottom: 2rem;
                position: relative;
                overflow: hidden;
                box-shadow: 
                    0 0 30px rgba(0, 217, 255, 0.2),
                    inset 0 0 30px rgba(0, 217, 255, 0.05),
                    0 25px 50px rgba(0, 0, 0, 0.5);
            }
            
            .hero::before {
                content: '';
                position: absolute;
                top: -50%;
                right: -50%;
                width: 200%;
                height: 200%;
                background: radial-gradient(circle, rgba(0, 217, 255, 0.1) 0%, transparent 70%);
                animation: rotate 20s linear infinite;
                pointer-events: none;
            }
            
            @keyframes rotate {
                from { transform: rotate(0deg); }
                to { transform: rotate(360deg); }
            }
            
            .hero h1 { 
                margin: 0; 
                font-size: 4rem; 
                font-weight: 900;
                background: linear-gradient(135deg, #00d9ff 0%, #b800ff 50%, #ff006b 100%);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
                background-clip: text;
                text-shadow: 0 0 20px rgba(0, 217, 255, 0.3);
                position: relative;
                z-index: 1;
                letter-spacing: 2px;
            }
            
            .hero p { 
                margin: 1rem 0 0;
                color: rgba(224, 224, 224, 0.9);
                font-size: 1.2rem;
                position: relative;
                z-index: 1;
                font-weight: 300;
                letter-spacing: 0.5px;
            }
            
            /* Card Styling */
            .metric-card {
                background:
                    linear-gradient(145deg, rgba(9, 21, 38, 0.92) 0%, rgba(10, 38, 58, 0.76) 100%);
                border: 1px solid rgba(0, 217, 255, 0.24);
                border-radius: 8px;
                padding: 1rem;
                margin: 0.35rem 0 0.65rem;
                min-height: 104px;
                box-shadow:
                    0 18px 36px rgba(0, 0, 0, 0.34),
                    inset 0 1px 0 rgba(255, 255, 255, 0.06),
                    inset 0 0 24px rgba(0, 217, 255, 0.035);
                transition: all 0.3s ease;
                backdrop-filter: blur(12px);
            }

            .metric-pill {
                width: max-content;
                padding: 0.45rem 1rem;
                border-radius: 999px;
                background: linear-gradient(90deg, rgba(0,217,255,0.14), rgba(184,0,255,0.12));
                color: #e8faff;
                font-weight: 700;
                display: inline-block;
                margin-bottom: 0.5rem;
                box-shadow: 0 8px 20px rgba(0,0,0,0.45), inset 0 2px 6px rgba(255,255,255,0.02);
            }
            
            .metric-card:hover {
                border-color: rgba(0, 217, 255, 0.5);
                box-shadow: 0 8px 32px rgba(0, 217, 255, 0.2), inset 0 0 20px rgba(0, 217, 255, 0.08);
                transform: translateY(-5px);
            }
            
            /* Image Upload - Enhanced */
            .upload-box {
                background: linear-gradient(135deg, rgba(0, 217, 255, 0.05) 0%, rgba(184, 0, 255, 0.05) 100%);
                border: 2px dashed rgba(0, 217, 255, 0.5);
                border-radius: 15px;
                padding: 2.5rem;
                text-align: center;
                margin: 1.5rem 0;
                transition: all 0.3s ease;
                position: relative;
                overflow: hidden;
            }
            
            .upload-box::before {
                content: '';
                position: absolute;
                top: -50%;
                left: -50%;
                width: 200%;
                height: 200%;
                background: radial-gradient(circle, rgba(0, 217, 255, 0.1) 0%, transparent 70%);
                animation: pulse-glow 3s ease-in-out infinite;
            }
            
            @keyframes pulse-glow {
                0%, 100% { transform: scale(1); opacity: 0.5; }
                50% { transform: scale(1.1); opacity: 1; }
            }
            
            .upload-box:hover {
                border-color: rgba(0, 217, 255, 0.8);
                box-shadow: 0 0 30px rgba(0, 217, 255, 0.3);
            }
            
            /* Form Styling */
            .stTextInput > div > div > input,
            .stTextArea > div > div > textarea,
            .stSelectbox > div > div > select,
            .stDateInput > div > div > input {
                background: linear-gradient(135deg, rgba(26, 35, 50, 0.8) 0%, rgba(13, 46, 74, 0.6) 100%) !important;
                border: 1px solid rgba(0, 217, 255, 0.3) !important;
                color: #e0e0e0 !important;
                border-radius: 10px !important;
                font-size: 1rem !important;
            }
            
            .stTextInput > div > div > input:focus,
            .stTextArea > div > div > textarea:focus,
            .stSelectbox > div > div > select:focus,
            .stDateInput > div > div > input:focus {
                border-color: rgba(0, 217, 255, 0.8) !important;
                box-shadow: 0 0 15px rgba(0, 217, 255, 0.2) !important;
            }
            
            /* Button Styling */
            .stButton > button {
                background: linear-gradient(135deg, #00d9ff 0%, #b800ff 100%) !important;
                color: white !important;
                border: none !important;
                border-radius: 10px !important;
                padding: 0.75rem 1.5rem !important;
                font-weight: 600 !important;
                font-size: 1rem !important;
                letter-spacing: 0.5px !important;
                box-shadow: 0 8px 24px rgba(0, 217, 255, 0.2) !important;
                transition: all 0.3s ease !important;
            }
            
            .stButton > button:hover {
                box-shadow: 0 12px 36px rgba(0, 217, 255, 0.4) !important;
                transform: translateY(-2px) !important;
            }
            
            .stButton > button:active {
                transform: translateY(0) !important;
            }

            /* Sidebar */
            [data-testid="stSidebar"] {
                background: linear-gradient(180deg, rgba(10, 20, 40, 0.95) 0%, rgba(13, 46, 74, 0.95) 100%) !important;
                border-right: 1px solid rgba(0, 217, 255, 0.2) !important;
                min-width: 250px !important;
                max-width: 250px !important;
                width: 250px !important;
            }

            [data-testid="stSidebar"] > div:first-child {
                min-width: 250px !important;
                max-width: 250px !important;
                width: 250px !important;
                padding: 0.85rem 0.75rem !important;
            }

            [data-testid="stSidebar"] .stButton {
                margin: 0.25rem 0;
            }

            [data-testid="stSidebar"] .stButton > button {
                width: 100% !important;
                justify-content: flex-start !important;
                background:
                    linear-gradient(135deg, rgba(0, 217, 255, 0.24) 0%, rgba(184, 0, 255, 0.22) 100%) !important;
                border: 1px solid rgba(0, 217, 255, 0.32) !important;
                color: #e8faff !important;
                padding: 0.6rem 0.9rem !important;
                box-shadow: 0 8px 22px rgba(0, 0, 0, 0.24), inset 0 1px 0 rgba(255,255,255,0.08) !important;
                text-align: left !important;
            }

            [data-testid="stSidebar"] .stButton > button:hover {
                background:
                    linear-gradient(135deg, rgba(0, 217, 255, 0.42) 0%, rgba(184, 0, 255, 0.36) 100%) !important;
                border-color: rgba(0, 217, 255, 0.64) !important;
            }

            [data-testid="stSidebar"] .stButton > button:disabled {
                opacity: 1 !important;
                background:
                    linear-gradient(135deg, rgba(0, 217, 255, 0.14) 0%, rgba(184, 0, 255, 0.12) 100%) !important;
                border-color: rgba(0, 217, 255, 0.48) !important;
                color: #ffffff !important;
                box-shadow: inset 3px 0 0 #00d9ff, 0 8px 22px rgba(0, 0, 0, 0.22) !important;
            }
            
            /* Expander */
            .streamlit-expanderHeader {
                background: linear-gradient(135deg, rgba(26, 35, 50, 0.8) 0%, rgba(13, 46, 74, 0.6) 100%) !important;
                border-left: 3px solid rgba(0, 217, 255, 0.5) !important;
            }
            
            /* Text Color */
            body, .stMarkdown, .stMetric {
                color: #e0e0e0 !important;
            }
            
            h1, h2, h3, h4, h5, h6 {
                color: #e0e0e0 !important;
                text-shadow: 0 0 10px rgba(0, 217, 255, 0.2);
            }

            .match-card {
                background:
                    linear-gradient(145deg, rgba(8, 18, 34, 0.94), rgba(10, 35, 52, 0.82));
                border: 1px solid rgba(0, 217, 255, 0.28);
                border-radius: 8px;
                padding: 1.1rem 1.25rem;
                margin: 1rem 0;
                box-shadow:
                    0 20px 46px rgba(0, 0, 0, 0.38),
                    inset 0 0 28px rgba(0, 217, 255, 0.04);
            }

            .conf-badge {
                width: 82px;
                min-height: 82px;
                border: 1px solid var(--conf-color);
                border-radius: 8px;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                color: #ffffff;
                background: linear-gradient(145deg, rgba(255,255,255,0.08), rgba(255,255,255,0.02));
                box-shadow: 0 0 22px color-mix(in srgb, var(--conf-color) 34%, transparent);
            }

            .conf-value {
                font-size: 1.6rem;
                font-weight: 800;
                line-height: 1;
            }

            .conf-label {
                color: #b9d8e7;
                font-size: 0.82rem;
                margin-top: 0.35rem;
                text-transform: uppercase;
                letter-spacing: 0;
            }

            .match-pair {
                display: grid;
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 0.55rem;
                margin-bottom: 0.5rem;
            }

            .lost-item,
            .found-item,
            .match-detail-line {
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 8px;
                padding: 0.55rem 0.7rem;
                background: rgba(255, 255, 255, 0.035);
                color: #e7f7ff;
                font-weight: 650;
            }

            .lost-item {
                border-left: 3px solid #ff4d8d;
            }

            .found-item {
                border-left: 3px solid #00e6a8;
            }

            .match-detail-line {
                margin: 0.3rem 0;
                font-weight: 500;
                color: #c8dce8;
            }
            
            /* Success/Error Messages */
            .stSuccess {
                background: linear-gradient(135deg, rgba(0, 217, 255, 0.1) 0%, rgba(0, 200, 150, 0.1) 100%) !important;
                border-left: 4px solid #00d9ff !important;
            }
            
            .stError {
                background: linear-gradient(135deg, rgba(255, 0, 107, 0.1) 0%, rgba(255, 50, 150, 0.1) 100%) !important;
                border-left: 4px solid #ff006b !important;
            }
            
            .stWarning {
                background: linear-gradient(135deg, rgba(184, 0, 255, 0.1) 0%, rgba(255, 100, 200, 0.1) 100%) !important;
                border-left: 4px solid #b800ff !important;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header() -> None:
    st.markdown(
        """
        <div class="hero">
            <h1>🔍 FindOra</h1>
            <p>⚡ Next-Gen Lost & Found Portal — Smart Matching • Recovery Requests • Analytics • Leaderboards</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_notifications() -> None:
    user = st.session_state.get("user")
    if not user:
        return
    notifications = get_unread_notifications(user["id"])
    if notifications:
        with st.expander(f"🔔 Notifications ({len(notifications)})"):
            for notif in notifications:
                col1, col2 = st.columns([5, 1])
                with col1:
                    st.write(f"**{notif['message']}**")
                    st.caption(notif["created_at"])
                with col2:
                    if st.button("✓", key=f"notif_{notif['id']}"):
                        mark_notification_read(notif["id"])
                        st.rerun()


def render_metric_card(title: str, value: str | int, color: str, label: str | None = None) -> None:
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-pill">{title}</div>
            <h3 style="color: {color}; margin: 0; font-size: 1.65rem;">{value}</h3>
            <p style="margin: 0.55rem 0 0; color: #b8ccd8; font-size: 0.9rem;">{label or title}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_registration() -> None:
    st.subheader("📝 Create Account")
    with st.form("register_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        name = col1.text_input("Full Name")
        roll_no = col2.text_input("Roll Number")
        email = col1.text_input("Email")
        phone = col2.text_input("Phone")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("📝 Create Account", use_container_width=True):
            if not all([name, roll_no, email, phone, password]):
                st.error("Fill all fields.")
                return
            success, msg = create_user(name, roll_no, email, phone, password)
            (st.success if success else st.error)(msg)


def render_login() -> None:
    st.subheader("🔐 Sign In")
    with st.form("login_form"):
        roll_no = st.text_input("Roll Number")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("🔓 Sign In", use_container_width=True):
            user = authenticate_user(roll_no, password)
            if user:
                st.session_state["user"] = dict(user)
                st.success(f"Welcome back, {user['name']}! 👋")
                st.rerun()
            else:
                st.error("Invalid credentials.")


def render_report(report_type: str) -> None:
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
    
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if photo and api_key:
        if st.button("✨ Auto-fill with AI", use_container_width=True):
            with st.spinner("AI is analyzing the image..."):
                try:
                    res = auto_tag_image(photo.getvalue(), api_key, mime_type=photo.type)
                    if res:
                        st.session_state[f"{prefix}item_name"] = res.get("item_name", "")
                        cat = res.get("category", "")
                        if cat in ITEM_CATEGORIES:
                            st.session_state[f"{prefix}category"] = cat
                        st.session_state[f"{prefix}color"] = res.get("color", "")
                        st.session_state[f"{prefix}description"] = res.get("description", "")
                        st.success("✅ Form auto-filled based on image!")
                        st.rerun()
                    else:
                        st.error("❌ API returned None for the client.")
                except Exception as e:
                    st.error(f"❌ Failed to process image: {str(e)}")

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
                is_safe, reason = moderate_content(
                    description, 
                    photo.getvalue() if photo else None, 
                    api_key,
                    mime_type=photo.type if photo else 'image/jpeg'
                )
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


def render_reporter_contact(label: str, row: sqlite3.Row) -> None:
    email = row["reporter_email"] or "Not available"
    phone = row["reporter_phone"] or "Not available"
    st.info(f"{label}\n\nEmail: {email}\nPhone: {phone}")


def render_item_recovery_actions(row: sqlite3.Row, user: dict | None, idx: int) -> None:
    if not user:
        st.caption("Sign in to claim this item or contact the reporter.")
        return

    if row["user_id"] == user["id"]:
        st.caption("This is your report.")
        return

    if row["report_type"] == "Found":
        lost_reports = fetch_user_open_items(user["id"], "Lost")
        if not lost_reports:
            st.warning("Report your lost item first, then claim this found item.")
            return

        options = {
            f"#{item['id']} - {item['item_name']} ({item['category']})": item["id"]
            for item in lost_reports
        }
        selected = st.selectbox(
            "Your lost report",
            list(options.keys()),
            key=f"claim_lost_select_{row['id']}_{idx}",
        )
        if st.button("Claim / Contact Finder", key=f"claim_found_{row['id']}_{idx}", use_container_width=True):
            ok, message = create_recovery_request(options[selected], row["id"], user["id"])
            if ok:
                st.success(message)
                render_reporter_contact("Finder contact:", row)
            else:
                st.info(message)
        return

    if st.button("Contact Owner", key=f"contact_owner_{row['id']}_{idx}", use_container_width=True):
        add_notification(
            row["user_id"],
            f"{user['name']} may have found your lost item: {row['item_name']}.",
            row["id"],
            "owner_contact",
        )
        st.success("Owner notified. Please verify ownership before handover.")
        render_reporter_contact("Owner contact:", row)


def render_search() -> None:
    st.markdown("### 🔍 Search Items")
    user = st.session_state.get("user")
    api_key = os.environ.get("GEMINI_API_KEY", "")

    use_ai = st.toggle("✨ Natural Language Search (AI)") if api_key else False

    if use_ai:
        nl_query = st.text_input("💬 Tell me what you're looking for (e.g. 'I lost my red hydroflask near the cafeteria')")
        submitted = st.button("🚀 AI Search", use_container_width=True)
        if submitted and nl_query:
            with st.spinner("AI is extracting search filters..."):
                res = extract_search_filters(nl_query, api_key)
                if res:
                    cat = res.get("category", "All")
                    if cat not in ITEM_CATEGORIES and cat != "All": cat = "All"
                    st.session_state["search_filters"] = {
                        "report_type": res.get("report_type", "All"),
                        "query": res.get("query", ""),
                        "category": cat,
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
            }

    filters = st.session_state.get("search_filters")
    if not filters:
        st.info("Search found items to claim them, or search lost items to contact the owner.")
        return

    rows = fetch_items(
        filters["report_type"],
        filters["query"],
        filters["category"],
        filters["condition"],
    )
    if not rows:
        st.warning("❌ No items found. Try different search terms!")
        return

    st.success(f"✅ Found **{len(rows)}** item(s)!")
    st.markdown("---")

    cols = st.columns(3)
    for idx, row in enumerate(rows):
        increment_item_views(row["id"])
        with cols[idx % 3]:
            icon = "📌" if row["report_type"] == "Lost" else "✅"
            st.markdown(f'<p style="margin: 0; color: #00d9ff; font-weight: bold;">{icon} Item #{row["id"]}</p>', unsafe_allow_html=True)

            if row["image_path"] and Path(row["image_path"]).exists():
                render_item_image(row["image_path"], use_container_width=True)

            st.markdown(f'<h4 style="margin: 0.5rem 0; color: #e0e0e0;">{row["item_name"]}</h4>', unsafe_allow_html=True)
            st.markdown(f'<p style="margin: 0.25rem 0; color: #b0b0b0; font-size: 0.9rem;"><strong>📂 Category:</strong> {row["category"]}</p>', unsafe_allow_html=True)
            st.markdown(f'<p style="margin: 0.25rem 0; color: #b0b0b0; font-size: 0.9rem;\"><strong>🎨 Color:</strong> {row["color"]}</p>', unsafe_allow_html=True)
            st.markdown(f'<p style="margin: 0.25rem 0; color: #b0b0b0; font-size: 0.9rem;\"><strong>📍 Location:</strong> {row["location"]}</p>', unsafe_allow_html=True)
            st.markdown(f'<p style="margin: 0.25rem 0; color: #b0b0b0; font-size: 0.9rem;\"><strong>⚙️ Condition:</strong> {row["condition"]}</p>', unsafe_allow_html=True)
            st.markdown(f'<p style="margin: 0.5rem 0 0; color: #ffd700; font-size: 0.85rem;">👁️ {row["views"]} views</p>', unsafe_allow_html=True)

            if user:
                fav = is_favorited(user["id"], row["id"])
                btn = "❤️ Favorite" if fav else "🤍 Add Favorite"
                if st.button(btn, key=f"fav_{row['id']}_{idx}", use_container_width=True):
                    if fav:
                        remove_from_favorites(user["id"], row["id"])
                    else:
                        add_to_favorites(user["id"], row["id"])
                    st.rerun()

            render_item_recovery_actions(row, user, idx)


def render_trending() -> None:
    st.markdown("### 🔥 Trending Items")
    trending = get_trending_items()[:6]
    if not trending:
        st.info("No items yet. Be the first to report!")
        return
    
    st.success(f"⚡ **{len(trending)}** hottest items right now")
    cols = st.columns(3)
    for idx, item in enumerate(trending):
        with cols[idx % 3]:
            icon = "📌" if item["report_type"] == "Lost" else "✅"
            st.markdown(f'<p style="margin: 0; color: #ffd700; font-weight: bold;">{icon} Trending #{idx + 1}</p>', unsafe_allow_html=True)
            
            if item["image_path"] and Path(item["image_path"]).exists():
                render_item_image(item["image_path"], use_container_width=True)
            
            st.markdown(f'<h4 style="margin: 0.5rem 0; color: #e0e0e0;">{item["item_name"]}</h4>', unsafe_allow_html=True)
            st.markdown(f'<p style="margin: 0.25rem 0; color: #b0b0b0; font-size: 0.9rem;">{item["category"]} • {item["condition"]}</p>', unsafe_allow_html=True)
            st.markdown(f'<p style="margin: 0.5rem 0; color: #ffd700; font-weight: bold;">👁️ {item["views"]} Views</p>', unsafe_allow_html=True)


def render_leaderboard() -> None:
    st.subheader("🏆 Top Finders Leaderboard")
    top = get_top_finders()
    if not top:
        st.info("No recoveries yet.")
        return
    df = pd.DataFrame(top)
    st.dataframe(df, use_container_width=True, hide_index=True)


def render_favorites() -> None:
    user = require_login()
    if not user:
        return
    st.subheader("❤️ My Favorites")
    favs = get_user_favorites(user["id"])
    if not favs:
        st.info("No favorites yet.")
        return
    for item in favs:
        col1, col2 = st.columns([3, 1])
        with col1:
            st.write(f"**{item['item_name']}** ({item['category']}) - {item['condition']}")
            st.caption(f"{item['location']} | Views: {item['views']}")
        with col2:
            if st.button("Remove", key=f"rem_{item['id']}"):
                remove_from_favorites(user['id'], item['id'])
                st.rerun()


def render_matches() -> None:
    st.markdown("### 🎯 Match Engine")
    st.markdown("#### Found a match? Contact the finder from here to recover your item.")
    matches = find_matches()
    if not matches:
        st.info("🔍 No matches found yet. Add more lost or found reports.")
        return
    st.success(f"✅ **{len(matches)}** potential matches!")
    st.markdown("---")
    
    for idx, match in enumerate(matches[:10]):
        confidence = int(match['Match %'])
        color = "#00ff88" if confidence >= 75 else ("#ffaa00" if confidence >= 50 else "#ff3366")
        
        # Header row with confidence and items
        col_conf, col_items = st.columns([1, 4])
        with col_conf:
            st.markdown(f'<div class="conf-badge" style="--conf-color: {color};"><div class="conf-value">{confidence}%</div><div class="conf-label">Match</div></div>', unsafe_allow_html=True)
        
        with col_items:
            st.markdown(f'<div class="match-pair"><div class="lost-item">📌 {match["Lost Item"]}</div><div class="found-item">✅ {match["Found Item"]}</div></div>', unsafe_allow_html=True)
        
        # Details row
        lost_id = int(match['Lost Item'].split()[0].lstrip('#'))
        found_id = int(match['Found Item'].split()[0].lstrip('#'))
        lost_row = get_item_with_reporter(lost_id)
        found_row = get_item_with_reporter(found_id)
        if not lost_row or not found_row:
            continue
        
        col_img1, col_detail, col_img2, col_action = st.columns([1.2, 2.5, 1.2, 1])
        
        with col_img1:
            if lost_row['image_path'] and Path(lost_row['image_path']).exists():
                render_item_image(lost_row['image_path'], use_container_width=True)
        
        with col_detail:
            st.markdown(f'<div class="match-detail-line"><strong>Lost by:</strong> {match["Lost Reporter"]}</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="match-detail-line"><strong>Found by:</strong> {match["Found Reporter"]}</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="match-detail-line"><strong>Location:</strong> {match["Location"]} &nbsp; | &nbsp; <strong>Category:</strong> {match["Category"]}</div>', unsafe_allow_html=True)
            
            api_key = os.environ.get("GEMINI_API_KEY", "")
            if api_key:
                if st.button("✨ Evaluate Match with AI", key=f"ai_eval_{idx}"):
                    with st.spinner("AI evaluating..."):
                        ai_res = evaluate_match(lost_row["description"], found_row["description"], api_key)
                        if ai_res:
                            st.info(f"**AI Confidence:** {ai_res.get('confidence')}%\n**Reasoning:** {ai_res.get('reasoning')}")
                            
            st.caption("Click Contact Finder to save a recovery request and view contact details.")
        
        with col_img2:
            if found_row['image_path'] and Path(found_row['image_path']).exists():
                render_item_image(found_row['image_path'], use_container_width=True)
        
        with col_action:
            user = st.session_state.get("user")
            if not user:
                st.caption("Sign in to contact.")
            elif user["id"] == lost_row["user_id"]:
                # The user is the one who lost the item
                if st.button("Contact Finder", key=f"contact_{idx}", use_container_width=True):
                    ok, message = create_recovery_request(lost_id, found_id, user["id"])
                    if ok:
                        email = found_row["reporter_email"] or "Not available"
                        phone = found_row["reporter_phone"] or "Not available"
                        st.success(f"{message}\n\nFinder contact:\nEmail: {email}\nPhone: {phone}")
                    else:
                        st.info(message)
            elif user["id"] == found_row["user_id"]:
                # The user is the one who found the item
                if st.button("Contact Owner", key=f"contact_owner_{idx}", use_container_width=True):
                    add_notification(
                        lost_row["user_id"],
                        f"{user['name']} has a match for your lost item: {lost_row['item_name']}.",
                        lost_row["id"],
                        "owner_contact",
                    )
                    st.success("Owner notified!")
                    render_reporter_contact("Owner contact:", lost_row)
            else:
                # The user is neither the loser nor the finder
                st.caption("This match belongs to other users.")


def render_analytics() -> None:
    st.markdown("### 📊 Analytics Dashboard")
    a = get_analytics()
    
    st.markdown("#### Core Statistics")
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        render_metric_card("Lost", a["lost"], "#ff4d8d", "Lost Items")
    
    with col2:
        render_metric_card("Found", a["found"], "#00d9ff", "Found Items")
    
    with col3:
        render_metric_card("Recovered", a["claimed"], "#b800ff", "Recovered Items")
    
    with col4:
        render_metric_card("Views", a["total_views"], "#ffd166", "Total Views")
    
    st.markdown("---")
    st.markdown("#### Advanced Metrics")
    col1, col2, col3 = st.columns(3)
    
    with col1:
        render_metric_card("Recovery Rate", f'{a["recovery_rate"]:.1f}%', "#00d9ff")
    
    with col2:
        render_metric_card("Open Cases", a["open"], "#ff4d8d")
    
    with col3:
        render_metric_card("Total Items", a["total_items"], "#b800ff")


def render_dashboard() -> None:
    st.markdown("### 🏠 Dashboard Metrics")
    all_items = fetch_items("All")
    lost_count = sum(1 for i in all_items if i["report_type"] == "Lost")
    found_count = sum(1 for i in all_items if i["report_type"] == "Found")
    matches_count = len(find_matches())
    analytics = get_analytics()
    user = st.session_state.get("user")
    unread = len(get_unread_notifications(user["id"])) if user else 0
    
    col1, col2, col3, col4, col5 = st.columns([1,1,1,1,1])
    with col1:
        render_metric_card("Lost", lost_count, "#ff4d8d", "Lost Items")
    with col2:
        render_metric_card("Found", found_count, "#00d9ff", "Found Items")
    with col3:
        render_metric_card("Recovery", f'{analytics["recovery_rate"]:.1f}%', "#b800ff", "Recovery Rate")
    with col4:
        render_metric_card("Recovered", analytics["claimed"], "#ffd166", "Recovered Items")
    with col5:
        render_metric_card("Alerts", unread, "#00d9ff", "Unread Notifications")
    
    st.markdown("---")
    st.markdown("### 📷 Image Gallery")
    gallery_items = [item for item in all_items if item["image_path"] and Path(item["image_path"]).exists()][:9]
    if gallery_items:
        cols = st.columns(3)
        for idx, item in enumerate(gallery_items):
            with cols[idx % 3]:
                render_item_image(item["image_path"], use_container_width=True)
                st.markdown(f'<p style="margin: 0.5rem 0 0; color: #e0e0e0; font-weight: bold;">#{item["id"]} {item["item_name"]}</p>', unsafe_allow_html=True)
                st.markdown(f'<p style="margin: 0.25rem 0 0; color: #b0b0b0; font-size: 0.85rem;">{item["report_type"]} • {item["location"]}</p>', unsafe_allow_html=True)
    else:
        st.info("No gallery images yet. Add a lost or found item with a photo to populate the gallery.")
    
    st.markdown("---")
    st.markdown("### 📋 Recent Items")
    items = fetch_items("All")[:6]
    if items:
        cols = st.columns(3)
        for idx, item in enumerate(items):
            with cols[idx % 3]:
                icon = "📌" if item["report_type"] == "Lost" else "✅"
                st.markdown(f'<p style="margin: 0; color: #00d9ff;"><strong>{icon} #{item["id"]}</strong></p>', unsafe_allow_html=True)
                st.markdown(f'<p style="margin: 0.5rem 0; color: #e0e0e0;"><strong>{item["item_name"]}</strong></p>', unsafe_allow_html=True)
                if item["image_path"] and Path(item["image_path"]).exists():
                    render_item_image(item["image_path"], use_container_width=True)
                st.markdown(f'<p style="margin: 0.5rem 0 0; color: #b0b0b0; font-size: 0.85rem;">{item["category"]} • {item["location"]}</p>', unsafe_allow_html=True)


def render_my_records() -> None:
    user = require_login()
    if not user:
        return
    st.subheader("📚 My Reports")
    rows = fetch_user_items(user["id"])
    if not rows:
        st.info("No reports yet.")
        return
    for row in rows:
        col1, col2, col3 = st.columns([3, 1, 1])
        with col1:
            icon = "❌" if row["report_type"] == "Lost" else "✅"
            st.write(f"{icon} **#{row['id']}** - {row['item_name']} ({row['condition']})")
            st.caption(f"{row['category']} | {row['location']} | Status: {row['status']} | Views: {row['views']}")
        with col2:
            if row["image_path"] and Path(row["image_path"]).exists():
                render_item_image(row["image_path"], width=100)
        with col3:
            if row["status"] == "Open":
                if st.button("Mark Recovered", key=f"recover_{row['id']}", use_container_width=True):
                    ok, message = mark_item_recovered(row["id"], user["id"])
                    (st.success if ok else st.info)(message)
                    st.rerun()
            else:
                st.success("Recovered")


def render_sidebar_navigation() -> str:
    if "page" not in st.session_state or st.session_state["page"] not in NAV_PAGES:
        st.session_state["page"] = "Dashboard"

    st.markdown("#### Navigate")
    for nav_page in NAV_PAGES:
        is_active = st.session_state["page"] == nav_page
        label = f"● {nav_page}" if is_active else nav_page
        if st.button(label, key=f"nav_{nav_page}", use_container_width=True, disabled=is_active):
            st.session_state["page"] = nav_page
            st.rerun()

    return st.session_state["page"]


def render_ai_assistant() -> None:
    st.markdown("### 💬 AI Chatbot Assistant")
    user = require_login()
    if not user: return
    
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        st.warning("Please configure your Gemini API Key in the .env file to use the AI Assistant.")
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
                if isinstance(res, dict):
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
                    st.error(f"Error: {res}" if isinstance(res, str) else "Sorry, I encountered an error.")


def main() -> None:
    st.set_page_config(
        page_title=APP_TITLE,
        page_icon="🔍",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    # Apply sci-fi dark theme
    inject_scifi_theme()
    init_db()
    render_header()
    user = st.session_state.get("user")
    if user:
        render_notifications()
    with st.sidebar:
        st.title("🔍 Menu")
        if user:
            st.success(f"✅ {user['name']}")
            if st.button("🚪 Sign Out", use_container_width=True):
                st.session_state.pop("user", None)
                st.rerun()
        page = render_sidebar_navigation()

    if page == "Dashboard":
        render_dashboard()
    elif page == "Analytics":
        render_analytics()
    elif page == "Register":
        render_registration()
    elif page == "Sign In":
        render_login()
    elif page == "Report Lost":
        render_report("Lost")
    elif page == "Report Found":
        render_report("Found")
    elif page == "Search":
        render_search()
    elif page == "Match Engine":
        render_matches()
    elif page == "My Reports":
        render_my_records()
    elif page == "AI Assistant":
        render_ai_assistant()

if __name__ == "__main__":
    main()

