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

    static async reloadModel(gpuLayers, modelFilename = null) {
        const payload = { gpu_layers: gpuLayers };
        if (modelFilename) {
            payload.model_filename = modelFilename;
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

    static async createConversation(title) {
        const res = await fetch(`${API_BASE}/conversations`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ title })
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
}
