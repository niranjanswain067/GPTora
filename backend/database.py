import sqlite3
from typing import List, Dict, Any
from datetime import datetime
from backend.config import DB_PATH

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        cursor = conn.cursor()
        # Create conversations table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        ''')
        # Create messages table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
            )
        ''')
        conn.commit()

def create_conversation(title: str = "New Conversation") -> int:
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.utcnow().isoformat()
        cursor.execute(
            "INSERT INTO conversations (title, created_at, updated_at) VALUES (?, ?, ?)",
            (title, now, now)
        )
        conn.commit()
        return cursor.lastrowid

def get_conversations() -> List[Dict[str, Any]]:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM conversations ORDER BY updated_at DESC")
        return [dict(row) for row in cursor.fetchall()]

def get_conversation(conversation_id: int) -> Dict[str, Any]:
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
        conv = cursor.fetchone()
        if not conv:
            return None
            
        cursor.execute("SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY id ASC", (conversation_id,))
        messages = [{"role": row["role"], "content": row["content"]} for row in cursor.fetchall()]
        
        result = dict(conv)
        result["messages"] = messages
        return result

def add_message(conversation_id: int, role: str, content: str):
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.utcnow().isoformat()
        cursor.execute(
            "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (conversation_id, role, content, now)
        )
        cursor.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (now, conversation_id)
        )
        conn.commit()

def delete_conversation(conversation_id: int):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        cursor.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        conn.commit()

def update_conversation_title(conversation_id: int, title: str):
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.utcnow().isoformat()
        cursor.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
            (title, now, conversation_id)
        )
        conn.commit()

def delete_last_message(conversation_id: int) -> dict:
    """Delete the last message in a conversation. Returns the deleted message info."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, role, content FROM messages WHERE conversation_id = ? ORDER BY id DESC LIMIT 1",
            (conversation_id,)
        )
        row = cursor.fetchone()
        if not row:
            return None
        msg = {"id": row["id"], "role": row["role"], "content": row["content"]}
        cursor.execute("DELETE FROM messages WHERE id = ?", (row["id"],))
        conn.commit()
        return msg

def delete_messages_after(conversation_id: int, message_index: int) -> int:
    """Delete all messages at or after the given 0-based index. Returns count of deleted messages."""
    with get_db() as conn:
        cursor = conn.cursor()
        # Get all message IDs for this conversation in order
        cursor.execute(
            "SELECT id FROM messages WHERE conversation_id = ? ORDER BY id ASC",
            (conversation_id,)
        )
        all_ids = [row["id"] for row in cursor.fetchall()]
        
        if message_index >= len(all_ids):
            return 0
        
        ids_to_delete = all_ids[message_index:]
        placeholders = ",".join("?" * len(ids_to_delete))
        cursor.execute(f"DELETE FROM messages WHERE id IN ({placeholders})", ids_to_delete)
        conn.commit()
        return len(ids_to_delete)

# Initialize on import
init_db()

