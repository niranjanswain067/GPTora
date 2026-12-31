import asyncio
import json
import threading
from fastapi import FastAPI, HTTPException, BackgroundTasks, Request, Query, UploadFile, File
from fastapi.responses import StreamingResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path

from backend.schemas import (
    ConversationCreate,
    ConversationSystemPromptUpdate,
    ChatRequest,
    ModelReloadRequest,
)
from backend import database
from backend import llm_engine
from backend import rag

app = FastAPI(title="GPTora AI API")

# Setup CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Routes
@app.get("/api/health")
def health_check():
    return {"status": "ok"}

@app.get("/api/model")
def get_model():
    return llm_engine.get_model_info()

@app.get("/api/models")
def get_models():
    """List all available .gguf models and current active model."""
    from backend.config import list_available_models
    return {
        "models": list_available_models(),
        "current_model": llm_engine.get_current_model_filename()
    }

@app.post("/api/model/reload")
def reload_model(data: ModelReloadRequest):
    """Reload the model with new GPU layer, context size, template, or model selection."""
    result = llm_engine.reload_model(
        gpu_layers=data.gpu_layers,
        model_filename=data.model_filename,
        context_size=data.context_size,
        chat_template=data.chat_template,
    )
    if result.get("status") == "error":
        raise HTTPException(status_code=500, detail=result.get("error", "Failed to reload model"))
    return result

@app.get("/api/conversations")
def get_conversations():
    return database.get_conversations()

@app.post("/api/conversations")
def create_conversation(data: ConversationCreate):
    conv_id = database.create_conversation(data.title, data.system_prompt or "")
    return {"id": conv_id, "title": data.title, "system_prompt": data.system_prompt or ""}

@app.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: int):
    conv = database.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv

@app.get("/api/conversations/{conversation_id}/context")
def get_conversation_context(conversation_id: int, system_prompt: str = Query(None)):
    """Estimate token usage and context window percentage for a conversation."""
    conv = database.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    messages = list(conv.get("messages", []))
    effective_sys = system_prompt if system_prompt is not None else conv.get("system_prompt")
    if effective_sys and effective_sys.strip():
        messages = [{"role": "system", "content": effective_sys.strip()}] + messages
    return llm_engine.estimate_context_usage(messages)

@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: int):
    database.delete_conversation(conversation_id)
    return {"status": "deleted"}

@app.put("/api/conversations/{conversation_id}/title")
def update_conversation_title(conversation_id: int, data: ConversationCreate):
    database.update_conversation_title(conversation_id, data.title)
    return {"status": "updated"}

@app.put("/api/conversations/{conversation_id}/system-prompt")
def update_conversation_system_prompt(conversation_id: int, data: ConversationSystemPromptUpdate):
    conv = database.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    database.update_conversation_system_prompt(conversation_id, data.system_prompt)
    return {"status": "updated"}

@app.delete("/api/conversations/{conversation_id}/last-message")
def delete_last_message(conversation_id: int):
    """Delete the last message in a conversation (used for regeneration)."""
    conv = database.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    msg = database.delete_last_message(conversation_id)
    if not msg:
        raise HTTPException(status_code=404, detail="No messages to delete")
    return msg

@app.delete("/api/conversations/{conversation_id}/messages-after/{message_index}")
def delete_messages_after(conversation_id: int, message_index: int):
    """Delete all messages at or after the given 0-based index (used for edit & resend)."""
    conv = database.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    count = database.delete_messages_after(conversation_id, message_index)
    return {"deleted_count": count}

@app.post("/api/conversations/{conversation_id}/documents")
async def upload_document(conversation_id: int, file: UploadFile = File(...)):
    """Upload and index a local document for offline RAG Q&A."""
    conv = database.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(raw_bytes) > 50 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File exceeds 50 MB limit")

    filename = Path(file.filename or "document.txt").name
    try:
        text = rag.extract_text(filename, raw_bytes)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    chunks = rag.chunk_text(text)
    if not chunks:
        raise HTTPException(status_code=400, detail="No text chunks could be extracted from file")

    doc_id = database.add_document(conversation_id, filename, len(raw_bytes), chunks)
    return {
        "id": doc_id,
        "conversation_id": conversation_id,
        "filename": filename,
        "file_size": len(raw_bytes),
        "chunk_count": len(chunks),
    }

@app.get("/api/conversations/{conversation_id}/documents")
def get_conversation_documents(conversation_id: int):
    """List documents attached to a conversation."""
    conv = database.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"documents": database.get_documents(conversation_id)}

@app.delete("/api/documents/{document_id}")
def delete_document(document_id: int):
    """Delete an attached document and its indexed chunks."""
    database.delete_document(document_id)
    return {"status": "deleted"}

@app.get("/api/conversations/{conversation_id}/export")
def export_conversation(conversation_id: int, format: str = Query("md", pattern="^(md|json)$")):
    """Export a conversation as Markdown or JSON."""
    conv = database.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    
    safe_title = "".join(c if c.isalnum() or c in " -_" else "" for c in conv["title"]).strip()
    if not safe_title:
        safe_title = f"conversation_{conversation_id}"
    
    if format == "json":
        content = json.dumps(conv, indent=2, ensure_ascii=False)
        filename = f"{safe_title}.json"
        return Response(
            content=content,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    else:
        # Markdown format
        lines = [f"# {conv['title']}\n"]
        for msg in conv.get("messages", []):
            role_label = "User" if msg["role"] == "user" else "Assistant"
            lines.append(f"### {role_label}\n")
            lines.append(f"{msg['content']}\n")
        content = "\n".join(lines)
        filename = f"{safe_title}.md"
        return Response(
            content=content,
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

@app.post("/api/chat")
async def chat(request: ChatRequest):
    # Check if model is available
    model_error = llm_engine.get_model_error()
    if model_error:
        raise HTTPException(
            status_code=503,
            detail=f"Model is not available: {model_error}"
        )

    conv = database.get_conversation(request.conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    should_auto_title = len(conv.get("messages", [])) == 0 or conv.get("title") == "New Conversation"

    # Persist per-conversation system prompt if provided
    effective_system_prompt = request.system_prompt if request.system_prompt is not None else conv.get("system_prompt")
    if request.system_prompt is not None and request.system_prompt.strip() != (conv.get("system_prompt") or "").strip():
        database.update_conversation_system_prompt(request.conversation_id, request.system_prompt.strip())

    # Add user message to DB
    database.add_message(request.conversation_id, "user", request.message)
    
    # Retrieve updated conversation history (strip extra DB keys like stats)
    conv = database.get_conversation(request.conversation_id)
    messages = [{"role": m["role"], "content": m["content"]} for m in conv["messages"]]

    # Retrieve relevant document chunks if documents are attached
    doc_chunks = database.get_document_chunks(request.conversation_id)
    retrieved_sources = []
    if doc_chunks:
        ctx_size = llm_engine.get_model_info().get("context_size", 4096)
        # Scale RAG character budget to the active context window
        whole_doc_budget = max(6000, int((ctx_size - 768) * 3.0))
        retrieved_sources = rag.retrieve_relevant_chunks(
            request.message,
            doc_chunks,
            top_k=6,
            max_whole_doc_chars=whole_doc_budget,
        )
        if retrieved_sources and messages and messages[-1]["role"] == "user":
            messages[-1]["content"] = rag.build_rag_user_message(
                messages[-1]["content"],
                retrieved_sources,
            )

    # Prepend system prompt if provided
    sys_parts = []
    if effective_system_prompt and effective_system_prompt.strip():
        sys_parts.append(effective_system_prompt.strip())
    if retrieved_sources:
        sys_parts.append(
            "You have access to attached document excerpts provided in the user's message. "
            "Base your answer on those excerpts and cite the source filenames."
        )
    if sys_parts:
        messages = [{"role": "system", "content": "\n\n".join(sys_parts)}] + messages

    settings = {
        "temperature": request.temperature,
        "top_p": request.top_p,
        "top_k": request.top_k,
        "max_tokens": request.max_tokens,
        "repetition_penalty": request.repetition_penalty,
    }

    async def generate():
        full_response = ""
        stats = None
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        sentinel = object()

        def worker():
            try:
                for item in llm_engine.generate_stream(messages, settings):
                    loop.call_soon_threadsafe(queue.put_nowait, ("item", item))
            except Exception as exc:
                loop.call_soon_threadsafe(queue.put_nowait, ("error", str(exc)))
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, ("done", sentinel))

        try:
            if retrieved_sources:
                sources_payload = [
                    {
                        "filename": s["filename"],
                        "chunk_index": s["chunk_index"],
                        "score": round(s.get("score", 0.0), 2),
                        "preview": s["content"][:220],
                    }
                    for s in retrieved_sources
                ]
                yield f"data: {json.dumps({'sources': sources_payload})}\n\n"

            thread = threading.Thread(target=worker, daemon=True)
            thread.start()

            while True:
                kind, payload = await queue.get()
                if kind == "done":
                    break
                if kind == "error":
                    yield f"data: {json.dumps({'error': payload})}\n\n"
                    return
                if isinstance(payload, dict) and "stats" in payload:
                    stats = payload["stats"]
                elif isinstance(payload, str):
                    full_response += payload
                    yield f"data: {json.dumps({'text': payload})}\n\n"

            # Save the complete assistant response + stats to the database after generation is done
            database.add_message(request.conversation_id, "assistant", full_response, stats=stats)

            new_title = None
            if should_auto_title and full_response.strip():
                new_title = await asyncio.to_thread(llm_engine.generate_title, request.message, full_response)
                database.update_conversation_title(request.conversation_id, new_title)

            done_payload = {"done": True}
            if stats:
                done_payload["stats"] = stats
            if new_title:
                done_payload["title"] = new_title
            yield f"data: {json.dumps(done_payload)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

# Serve frontend static files
frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
