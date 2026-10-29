import json
from fastapi import FastAPI, HTTPException, BackgroundTasks, Request, Query
from fastapi.responses import StreamingResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path

from backend.schemas import ConversationCreate, ChatRequest, ModelReloadRequest
from backend import database
from backend import llm_engine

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
    """Reload the model with new GPU layer settings and optional model selection."""
    result = llm_engine.reload_model(gpu_layers=data.gpu_layers, model_filename=data.model_filename)
    if result.get("status") == "error":
        raise HTTPException(status_code=500, detail=result.get("error", "Failed to reload model"))
    return result

@app.get("/api/conversations")
def get_conversations():
    return database.get_conversations()

@app.post("/api/conversations")
def create_conversation(data: ConversationCreate):
    conv_id = database.create_conversation(data.title)
    return {"id": conv_id, "title": data.title}

@app.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: int):
    conv = database.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv

@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: int):
    database.delete_conversation(conversation_id)
    return {"status": "deleted"}

@app.put("/api/conversations/{conversation_id}/title")
def update_conversation_title(conversation_id: int, data: ConversationCreate):
    database.update_conversation_title(conversation_id, data.title)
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
        
    # Add user message to DB
    database.add_message(request.conversation_id, "user", request.message)
    
    # Retrieve updated conversation history
    conv = database.get_conversation(request.conversation_id)
    messages = conv["messages"]
    
    # Prepend system prompt if provided
    if request.system_prompt and request.system_prompt.strip():
        messages = [{"role": "system", "content": request.system_prompt.strip()}] + messages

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
        try:
            for item in llm_engine.generate_stream(messages, settings):
                if isinstance(item, dict) and "stats" in item:
                    stats = item["stats"]
                elif isinstance(item, str):
                    full_response += item
                    # Yield in Server-Sent Events (SSE) format
                    yield f"data: {json.dumps({'text': item})}\n\n"
            
            # Save the complete assistant response to the database after generation is done
            database.add_message(request.conversation_id, "assistant", full_response)
            
            done_payload = {"done": True}
            if stats:
                done_payload["stats"] = stats
            yield f"data: {json.dumps(done_payload)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")

# Serve frontend static files
frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
