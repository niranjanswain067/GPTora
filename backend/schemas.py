from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime

class MessageSchema(BaseModel):
    role: str # 'user' or 'assistant'
    content: str
    stats: Optional[Dict[str, Any]] = None

class ConversationCreate(BaseModel):
    title: str = "New Conversation"
    system_prompt: Optional[str] = None

class ConversationSystemPromptUpdate(BaseModel):
    system_prompt: str = ""

class ConversationResponse(BaseModel):
    id: int
    title: str
    system_prompt: Optional[str] = ""
    created_at: str
    updated_at: str

class ConversationDetailResponse(ConversationResponse):
    messages: List[MessageSchema] = []

class ChatRequest(BaseModel):
    conversation_id: int
    message: str
    system_prompt: Optional[str] = None
    temperature: Optional[float] = None
    top_p: Optional[float] = None
    top_k: Optional[int] = None
    max_tokens: Optional[int] = None
    repetition_penalty: Optional[float] = None

class ModelReloadRequest(BaseModel):
    gpu_layers: int = 0
    model_filename: Optional[str] = None
    context_size: Optional[int] = Field(default=None, ge=512, le=131072)
    chat_template: Optional[str] = None

