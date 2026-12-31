const API_BASE = '/api';

class ApiService {
    static async getModelInfo() {
        const res = await fetch(`${API_BASE}/model`);
        return res.json();
    }

    static async getModels() {
        const res = await fetch(`${API_BASE}/models`);
        return res.json();
    }

    static async reloadModel(gpuLayers, modelFilename = null, contextSize = null, chatTemplate = null) {
        const payload = { gpu_layers: gpuLayers };
        if (modelFilename) {
            payload.model_filename = modelFilename;
        }
        if (contextSize !== null && !Number.isNaN(contextSize)) {
            payload.context_size = contextSize;
        }
        if (chatTemplate) {
            payload.chat_template = chatTemplate;
        }
        const res = await fetch(`${API_BASE}/model/reload`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || 'Failed to reload model');
        }
        return res.json();
    }

    static async getConversations() {
        const res = await fetch(`${API_BASE}/conversations`);
        return res.json();
    }

    static async getConversation(id) {
        const res = await fetch(`${API_BASE}/conversations/${id}`);
        if (!res.ok) throw new Error('Conversation not found');
        return res.json();
    }

    static async getConversationContext(id, systemPrompt = '') {
        const params = new URLSearchParams();
        if (systemPrompt && systemPrompt.trim()) {
            params.set('system_prompt', systemPrompt.trim());
        }
        const qs = params.toString();
        const res = await fetch(`${API_BASE}/conversations/${id}/context${qs ? '?' + qs : ''}`);
        if (!res.ok) throw new Error('Failed to fetch context usage');
        return res.json();
    }

    static async createConversation(title, systemPrompt = '') {
        const res = await fetch(`${API_BASE}/conversations`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ title, system_prompt: systemPrompt })
        });
        return res.json();
    }

    static async updateConversationSystemPrompt(id, systemPrompt) {
        const res = await fetch(`${API_BASE}/conversations/${id}/system-prompt`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ system_prompt: systemPrompt })
        });
        return res.json();
    }

    static async deleteConversation(id) {
        const res = await fetch(`${API_BASE}/conversations/${id}`, {
            method: 'DELETE'
        });
        return res.json();
    }

    static async renameConversation(id, newTitle) {
        const res = await fetch(`${API_BASE}/conversations/${id}/title`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ title: newTitle })
        });
        return res.json();
    }

    static async deleteLastMessage(conversationId) {
        const res = await fetch(`${API_BASE}/conversations/${conversationId}/last-message`, {
            method: 'DELETE'
        });
        if (!res.ok) throw new Error('Failed to delete last message');
        return res.json();
    }

    static async deleteMessagesAfter(conversationId, messageIndex) {
        const res = await fetch(`${API_BASE}/conversations/${conversationId}/messages-after/${messageIndex}`, {
            method: 'DELETE'
        });
        if (!res.ok) throw new Error('Failed to delete messages');
        return res.json();
    }

    static async exportConversation(conversationId, format = 'md') {
        const res = await fetch(`${API_BASE}/conversations/${conversationId}/export?format=${format}`);
        if (!res.ok) throw new Error('Failed to export conversation');
        
        const blob = await res.blob();
        const disposition = res.headers.get('Content-Disposition') || '';
        const filenameMatch = disposition.match(/filename="(.+)"/);
        const filename = filenameMatch ? filenameMatch[1] : `conversation.${format}`;
        
        // Trigger download
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    }

    static async clearAllConversations() {
        const convs = await this.getConversations();
        for (const c of convs) {
            await this.deleteConversation(c.id);
        }
    }

    static async uploadDocument(conversationId, file) {
        const formData = new FormData();
        formData.append('file', file);
        const res = await fetch(`${API_BASE}/conversations/${conversationId}/documents`, {
            method: 'POST',
            body: formData
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || `Failed to upload ${file.name}`);
        }
        return res.json();
    }

    static async getDocuments(conversationId) {
        const res = await fetch(`${API_BASE}/conversations/${conversationId}/documents`);
        if (!res.ok) throw new Error('Failed to load documents');
        return res.json();
    }

    static async deleteDocument(documentId) {
        const res = await fetch(`${API_BASE}/documents/${documentId}`, {
            method: 'DELETE'
        });
        if (!res.ok) throw new Error('Failed to delete document');
        return res.json();
    }
}
