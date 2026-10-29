from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime

class MessageSchema(BaseModel):
    role: str # 'user' or 'assistant'
    content: str

class ConversationCreate(BaseModel):
    title: str = "New Conversation"

class ConversationResponse(BaseModel):
    id: int
    title: str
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

