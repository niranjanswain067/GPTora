import json
import sqlite3
from typing import List, Dict, Any, Optional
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
                system_prompt TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        ''')
        # Migrate existing databases missing system_prompt column
        cursor.execute("PRAGMA table_info(conversations)")
        columns = {row["name"] for row in cursor.fetchall()}
        if "system_prompt" not in columns:
            cursor.execute("ALTER TABLE conversations ADD COLUMN system_prompt TEXT DEFAULT ''")
        # Create documents table for local RAG
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                chunk_count INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
            )
        ''')
        # Create document_chunks table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS document_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                conversation_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                FOREIGN KEY (document_id) REFERENCES documents (id) ON DELETE CASCADE
            )
        ''')
        # Create messages table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                stats TEXT DEFAULT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
            )
        ''')
        # Migrate existing messages table if stats column is missing
        cursor.execute("PRAGMA table_info(messages)")
        msg_columns = {row["name"] for row in cursor.fetchall()}
        if "stats" not in msg_columns:
            cursor.execute("ALTER TABLE messages ADD COLUMN stats TEXT DEFAULT NULL")
        conn.commit()

def create_conversation(title: str = "New Conversation", system_prompt: str = "") -> int:
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.utcnow().isoformat()
        cursor.execute(
            "INSERT INTO conversations (title, system_prompt, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (title, system_prompt or "", now, now)
        )
        conn.commit()
        return cursor.lastrowid


def update_conversation_system_prompt(conversation_id: int, system_prompt: str):
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.utcnow().isoformat()
        cursor.execute(
            "UPDATE conversations SET system_prompt = ?, updated_at = ? WHERE id = ?",
            (system_prompt or "", now, conversation_id)
        )
        conn.commit()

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
            
        cursor.execute("SELECT role, content, stats FROM messages WHERE conversation_id = ? ORDER BY id ASC", (conversation_id,))
        messages = []
        for row in cursor.fetchall():
            msg_dict = {"role": row["role"], "content": row["content"]}
            if row["stats"]:
                try:
                    msg_dict["stats"] = json.loads(row["stats"])
                except Exception:
                    msg_dict["stats"] = None
            messages.append(msg_dict)
        
        result = dict(conv)
        result["messages"] = messages
        return result

def add_message(conversation_id: int, role: str, content: str, stats: Optional[Dict[str, Any]] = None):
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.utcnow().isoformat()
        stats_json = json.dumps(stats) if stats else None
        cursor.execute(
            "INSERT INTO messages (conversation_id, role, content, stats, created_at) VALUES (?, ?, ?, ?, ?)",
            (conversation_id, role, content, stats_json, now)
        )
        cursor.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (now, conversation_id)
        )
        conn.commit()

def delete_conversation(conversation_id: int):
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM document_chunks WHERE conversation_id = ?", (conversation_id,))
        cursor.execute("DELETE FROM documents WHERE conversation_id = ?", (conversation_id,))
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


def add_document(conversation_id: int, filename: str, file_size: int, chunks: List[str]) -> int:
    """Store an uploaded document and its text chunks for a conversation."""
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.utcnow().isoformat()
        cursor.execute(
            """
            INSERT INTO documents (conversation_id, filename, file_size, chunk_count, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (conversation_id, filename, file_size, len(chunks), now),
        )
        doc_id = cursor.lastrowid
        cursor.executemany(
            """
            INSERT INTO document_chunks (document_id, conversation_id, chunk_index, content)
            VALUES (?, ?, ?, ?)
            """,
            [(doc_id, conversation_id, idx, text) for idx, text in enumerate(chunks)],
        )
        conn.commit()
        return doc_id


def get_documents(conversation_id: int) -> List[Dict[str, Any]]:
    """List documents attached to a conversation."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, conversation_id, filename, file_size, chunk_count, created_at FROM documents WHERE conversation_id = ? ORDER BY id ASC",
            (conversation_id,),
        )
        return [dict(row) for row in cursor.fetchall()]


def get_document_chunks(conversation_id: int) -> List[Dict[str, Any]]:
    """Retrieve all document chunks for a conversation with their source filenames."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT dc.id, dc.document_id, dc.chunk_index, dc.content, d.filename
            FROM document_chunks dc
            JOIN documents d ON dc.document_id = d.id
            WHERE dc.conversation_id = ?
            ORDER BY dc.document_id ASC, dc.chunk_index ASC
            """,
            (conversation_id,),
        )
        return [dict(row) for row in cursor.fetchall()]


def delete_document(document_id: int):
    """Delete a document and its chunks."""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM document_chunks WHERE document_id = ?", (document_id,))
        cursor.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        conn.commit()

# Initialize on import
init_db()

