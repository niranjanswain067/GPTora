// Configure Marked.js with Highlight.js
marked.setOptions({
    highlight: function (code, lang) {
        if (lang && hljs.getLanguage(lang)) {
            try {
                return hljs.highlight(code, { language: lang }).value;
            } catch (__) { }
        }
        return hljs.highlightAuto(code).value;
    },
    breaks: true
});

// State
let currentConversationId = null;
let abortController = null;
let isGenerating = false;
let lastUserMessageText = '';
let messageIndex = 0; // Track message indices for edit feature

// DOM Elements
const sidebar = document.getElementById('sidebar');
const sidebarBackdrop = document.getElementById('sidebar-backdrop');
const openSidebarBtn = document.getElementById('open-sidebar-btn');
const closeSidebarBtn = document.getElementById('close-sidebar-btn');
const newChatBtn = document.getElementById('new-chat-btn');
const chatHistoryList = document.getElementById('chat-history-list');
const welcomeScreen = document.getElementById('welcome-screen');
const chatArea = document.getElementById('chat-area');
const messagesContainer = document.getElementById('messages-container');
const messageInput = document.getElementById('message-input');
const sendBtn = document.getElementById('send-btn');
const stopBtn = document.getElementById('stop-btn');
const themeToggleBtn = document.getElementById('theme-toggle-btn');
const searchInput = document.getElementById('search-input');
const topbarModelInfo = document.getElementById('topbar-model-info');
const topbarModelName = document.getElementById('topbar-model-name');

// Settings Elements
const settingsBtn = document.getElementById('settings-btn');
const settingsModal = document.getElementById('settings-modal');
const closeModalBtns = document.querySelectorAll('.close-modal');
const clearAllBtn = document.getElementById('clear-all-btn');
const systemPromptInput = document.getElementById('system-prompt-input');
const modelSelect = document.getElementById('model-select');
const refreshModelsBtn = document.getElementById('refresh-models-btn');

// Export Elements
const exportWrapper = document.getElementById('export-wrapper');
const exportBtn = document.getElementById('export-btn');
const exportDropdown = document.getElementById('export-dropdown');

// GPU Elements
const gpuLayersInput = document.getElementById('gpu-layers-input');
const reloadModelBtn = document.getElementById('reload-model-btn');
const gpuStatusMsg = document.getElementById('gpu-status-msg');

// Initialization
async function init() {
    loadTheme();
    loadSystemPrompt();
    setupEventListeners();
    await loadModelInfo();
    await loadModelList();
    await loadConversations();
}

function openMobileSidebar() {
    sidebar.classList.add('open');
    if (sidebarBackdrop) sidebarBackdrop.classList.add('active');
}

function closeMobileSidebar() {
    sidebar.classList.remove('open');
    if (sidebarBackdrop) sidebarBackdrop.classList.remove('active');
}

// Event Listeners
function setupEventListeners() {
    // Sidebar toggle
    openSidebarBtn.addEventListener('click', openMobileSidebar);
    closeSidebarBtn.addEventListener('click', closeMobileSidebar);
    if (sidebarBackdrop) {
        sidebarBackdrop.addEventListener('click', closeMobileSidebar);
    }

    // Topbar model badge opens settings
    if (topbarModelInfo) {
        topbarModelInfo.addEventListener('click', () => {
            settingsModal.classList.add('show');
            loadModelList();
        });
    }

    // Refresh model list
    if (refreshModelsBtn) {
        refreshModelsBtn.addEventListener('click', loadModelList);
    }

    // Theme toggle
    themeToggleBtn.addEventListener('click', toggleTheme);

    // Chat actions
    newChatBtn.addEventListener('click', startNewChat);
    sendBtn.addEventListener('click', sendMessage);
    stopBtn.addEventListener('click', stopGeneration);

    // Auto-resize textarea and handle Enter to send
    messageInput.addEventListener('input', function () {
        this.style.height = 'auto';
        this.style.height = (this.scrollHeight) + 'px';
    });
    messageInput.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    // Search conversations
    searchInput.addEventListener('input', filterConversations);

    // Settings
    settingsBtn.addEventListener('click', () => settingsModal.classList.add('show'));
    closeModalBtns.forEach(btn => btn.addEventListener('click', () => {
        document.querySelectorAll('.modal').forEach(m => m.classList.remove('show'));
    }));

    // Settings logic
    document.getElementById('temp-slider').addEventListener('input', (e) => document.getElementById('temp-val').textContent = e.target.value);
    document.getElementById('topp-slider').addEventListener('input', (e) => document.getElementById('topp-val').textContent = e.target.value);

    // System prompt - save on change
    systemPromptInput.addEventListener('input', () => {
        localStorage.setItem('systemPrompt', systemPromptInput.value);
    });

    // Export
    exportBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        exportDropdown.classList.toggle('show');
    });
    document.querySelectorAll('.export-option').forEach(btn => {
        btn.addEventListener('click', async () => {
            const format = btn.dataset.format;
            if (currentConversationId) {
                await ApiService.exportConversation(currentConversationId, format);
            }
            exportDropdown.classList.remove('show');
        });
    });
    // Close export dropdown on outside click
    document.addEventListener('click', () => {
        exportDropdown.classList.remove('show');
    });

    // GPU reload
    reloadModelBtn.addEventListener('click', handleModelReload);

    clearAllBtn.addEventListener('click', async () => {
        if (confirm('Are you sure you want to delete all conversations?')) {
            await ApiService.clearAllConversations();
            currentConversationId = null;
            await loadConversations();
            showWelcomeScreen();
            settingsModal.classList.remove('show');
        }
    });
}

// Expose setInput for suggestion cards
window.setInput = function (text) {
    messageInput.value = text;
    messageInput.focus();
};

// ============ System Prompt ============

function loadSystemPrompt() {
    const saved = localStorage.getItem('systemPrompt');
    if (saved) {
        systemPromptInput.value = saved;
    }
}

function getSystemPrompt() {
    return systemPromptInput.value.trim() || null;
}

// ============ Theme ============

function loadTheme() {
    const savedTheme = localStorage.getItem('theme') || 'dark';
    if (savedTheme === 'light') {
        document.body.classList.replace('dark-theme', 'light-theme');
        themeToggleBtn.innerHTML = '<i class="fa-solid fa-sun"></i>';
    }
}

function toggleTheme() {
    const isDark = document.body.classList.contains('dark-theme');
    if (isDark) {
        document.body.classList.replace('dark-theme', 'light-theme');
        themeToggleBtn.innerHTML = '<i class="fa-solid fa-sun"></i>';
        localStorage.setItem('theme', 'light');
    } else {
        document.body.classList.replace('light-theme', 'dark-theme');
        themeToggleBtn.innerHTML = '<i class="fa-solid fa-moon"></i>';
        localStorage.setItem('theme', 'dark');
    }
}

// ============ Model Info + Error Handling ============

async function loadModelInfo() {
    try {
        const info = await ApiService.getModelInfo();
        if (info.status === 'error' || info.error) {
            if (topbarModelName) topbarModelName.textContent = 'Model Error';
            document.getElementById('setting-model-name').textContent = 'Error';
            document.getElementById('setting-model-backend').textContent = 'N/A';
            showModelErrorBanner(info.error);
        } else {
            if (topbarModelName) topbarModelName.textContent = info.name || info.filename || 'Model Ready';
            document.getElementById('setting-model-name').textContent = `${info.name || 'Model'} (${info.filename || ''})`;
            document.getElementById('setting-model-backend').textContent = info.backend || 'N/A';
            // Set GPU layers input to current value
            if (info.gpu_layers !== undefined) {
                gpuLayersInput.value = info.gpu_layers;
            }
        }
    } catch (e) {
        console.error("Could not load model info", e);
        showModelErrorBanner("Could not connect to backend");
    }
}

async function loadModelList() {
    if (!modelSelect) return;
    try {
        const data = await ApiService.getModels();
        const models = data.models || [];
        const currentModel = data.current_model;

        modelSelect.innerHTML = '';
        if (models.length === 0) {
            const opt = document.createElement('option');
            opt.value = '';
            opt.textContent = 'No .gguf models found in Model/';
            modelSelect.appendChild(opt);
            return;
        }

        models.forEach(m => {
            const opt = document.createElement('option');
            opt.value = m.filename;
            opt.textContent = `${m.name} (${m.size_mb} MB)`;
            if (m.filename === currentModel) {
                opt.selected = true;
            }
            modelSelect.appendChild(opt);
        });
    } catch (e) {
        console.error("Failed to load model list:", e);
    }
}

function showModelErrorBanner(errorMsg) {
    const existing = document.querySelector('.model-error-banner');
    if (existing) existing.remove();

    const banner = document.createElement('div');
    banner.className = 'model-error-banner';
    banner.innerHTML = `<i class="fa-solid fa-triangle-exclamation"></i> <strong>Model Error:</strong> ${escapeHtml(errorMsg)}`;
    document.querySelector('.main-content').appendChild(banner);
}

// ============ Model Reload ============

async function handleModelReload() {
    const layers = parseInt(gpuLayersInput.value);
    if (isNaN(layers)) {
        gpuStatusMsg.textContent = 'Please enter a valid number.';
        gpuStatusMsg.style.color = '#f87171';
        return;
    }

    const selectedModel = modelSelect ? modelSelect.value : null;

    reloadModelBtn.disabled = true;
    reloadModelBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Loading...';
    gpuStatusMsg.textContent = 'Loading model, this may take a moment...';
    gpuStatusMsg.style.color = 'var(--text-secondary)';

    try {
        const info = await ApiService.reloadModel(layers, selectedModel);
        if (info.status === 'error' || info.error) {
            throw new Error(info.error || 'Failed to load model');
        }
        gpuStatusMsg.textContent = `Model loaded successfully. Backend: ${info.backend}`;
        gpuStatusMsg.style.color = '#22c55e';

        // Remove error banner if it was showing
        const banner = document.querySelector('.model-error-banner');
        if (banner) banner.remove();

        // Update topbar & model info
        await loadModelInfo();
        await loadModelList();
    } catch (e) {
        gpuStatusMsg.textContent = `Reload failed: ${e.message}`;
        gpuStatusMsg.style.color = '#f87171';
    } finally {
        reloadModelBtn.disabled = false;
        reloadModelBtn.innerHTML = '<i class="fa-solid fa-rotate"></i> Load & Apply';
    }
}

// ============ Search Conversations ============

function filterConversations() {
    const query = searchInput.value.toLowerCase().trim();
    const items = chatHistoryList.querySelectorAll('.chat-item');
    items.forEach(item => {
        const titleEl = item.querySelector('.chat-title-text');
        const title = titleEl ? titleEl.textContent.toLowerCase() : item.textContent.toLowerCase();
        item.style.display = title.includes(query) ? '' : 'none';
    });
}

// ============ Conversations ============

async function loadConversations() {
    const convs = await ApiService.getConversations();
    chatHistoryList.innerHTML = '';

    convs.forEach(conv => {
        const li = document.createElement('li');
        li.className = `chat-item ${conv.id === currentConversationId ? 'active' : ''}`;
        li.dataset.convId = conv.id;

        // Chat icon
        const icon = document.createElement('i');
        icon.className = 'fa-regular fa-message';
        li.appendChild(icon);

        // Title text (span for inline rename)
        const titleSpan = document.createElement('span');
        titleSpan.className = 'chat-title-text';
        titleSpan.textContent = conv.title;
        li.appendChild(titleSpan);

        // Click to load conversation
        li.addEventListener('click', () => loadConversation(conv.id));

        // Double-click to rename
        titleSpan.addEventListener('dblclick', (e) => {
            e.stopPropagation();
            startInlineRename(li, conv.id, conv.title);
        });

        // Delete button
        const delBtn = document.createElement('i');
        delBtn.className = 'fa-solid fa-trash';
        delBtn.style.marginLeft = 'auto';
        delBtn.style.opacity = '0.5';
        delBtn.style.flexShrink = '0';
        delBtn.onclick = async (e) => {
            e.stopPropagation();
            await ApiService.deleteConversation(conv.id);
            if (currentConversationId === conv.id) {
                currentConversationId = null;
                showWelcomeScreen();
            }
            loadConversations();
        };
        li.appendChild(delBtn);

        chatHistoryList.appendChild(li);
    });

    // Re-apply search filter if active
    if (searchInput.value.trim()) {
        filterConversations();
    }
}

// ============ Inline Rename ============

function startInlineRename(li, convId, currentTitle) {
    // Prevent multiple edits
    if (li.querySelector('.rename-input')) return;

    const titleSpan = li.querySelector('.chat-title-text');
    const originalText = titleSpan.textContent;

    const input = document.createElement('input');
    input.className = 'rename-input';
    input.type = 'text';
    input.value = currentTitle;

    titleSpan.replaceWith(input);
    input.focus();
    input.select();

    const finishRename = async (save) => {
        const newTitle = input.value.trim();
        const span = document.createElement('span');
        span.className = 'chat-title-text';

        if (save && newTitle && newTitle !== originalText) {
            await ApiService.renameConversation(convId, newTitle);
            span.textContent = newTitle;
        } else {
            span.textContent = originalText;
        }

        input.replaceWith(span);
        // Re-attach double-click
        span.addEventListener('dblclick', (e) => {
            e.stopPropagation();
            startInlineRename(li, convId, span.textContent);
        });
    };

    input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            e.preventDefault();
            finishRename(true);
        } else if (e.key === 'Escape') {
            finishRename(false);
        }
    });

    input.addEventListener('blur', () => finishRename(true));
    input.addEventListener('click', (e) => e.stopPropagation());
}

// ============ Export ============

function updateExportVisibility() {
    exportWrapper.style.display = currentConversationId ? '' : 'none';
}

// ============ Screen Management ============

function showWelcomeScreen() {
    welcomeScreen.style.display = 'flex';
    chatArea.style.display = 'none';
    messagesContainer.innerHTML = '';
    updateExportVisibility();
}

function showChatArea() {
    welcomeScreen.style.display = 'none';
    chatArea.style.display = 'block';
    updateExportVisibility();
}

function startNewChat() {
    currentConversationId = null;
    showWelcomeScreen();
    document.querySelectorAll('.chat-item').forEach(el => el.classList.remove('active'));
    messageInput.focus();
    closeMobileSidebar();
}

async function loadConversation(id) {
    if (isGenerating) return;
    try {
        const conv = await ApiService.getConversation(id);
        currentConversationId = id;
        messageIndex = 0;
        showChatArea();

        messagesContainer.innerHTML = '';
        conv.messages.forEach(msg => {
            appendMessage(msg.role, msg.content);
        });

        // Track last user message for potential regeneration
        const userMsgs = conv.messages.filter(m => m.role === 'user');
        if (userMsgs.length > 0) {
            lastUserMessageText = userMsgs[userMsgs.length - 1].content;
        }

        updateRegenerateButtons();
        document.querySelectorAll('.chat-item').forEach(el => el.classList.remove('active'));
        loadConversations();
        scrollToBottom();
        closeMobileSidebar();
    } catch (e) {
        alert("Could not load conversation");
    }
}

// ============ Thinking Tokens Rendering ============

function formatThinkingContent(content, isStreaming = false) {
    const thinkStart = content.indexOf('<think>');
    if (thinkStart !== -1) {
        const thinkEnd = content.indexOf('</think>');
        if (thinkEnd !== -1) {
            // Completed thinking block
            const thought = content.substring(thinkStart + 7, thinkEnd).trim();
            const answer = content.substring(thinkEnd + 8).trimStart();

            let html = `
                <details class="thinking-container" ${isStreaming ? 'open' : ''}>
                    <summary class="thinking-header">
                        <i class="fa-solid fa-brain"></i>
                        <span>Thought Process</span>
                        <i class="fa-solid fa-chevron-down thinking-arrow"></i>
                    </summary>
                    <div class="thinking-body">${escapeHtml(thought)}</div>
                </details>
            `;
            if (answer) {
                html += marked.parse(answer);
            }
            if (isStreaming) {
                html += '<span class="streaming-cursor"></span>';
            }
            return html;
        } else {
            // Live thinking in progress
            const thought = content.substring(thinkStart + 7);
            return `
                <div class="thinking-container thinking-active">
                    <div class="thinking-header">
                        <span class="thinking-spinner"><i class="fa-solid fa-spinner"></i></span>
                        <span>Thinking...</span>
                    </div>
                    <div class="thinking-body">${escapeHtml(thought)}<span class="streaming-cursor"></span></div>
                </div>
            `;
        }
    }
    return marked.parse(content) + (isStreaming ? '<span class="streaming-cursor"></span>' : '');
}

// ============ Message Rendering ============

function appendMessage(role, content) {
    const wrapper = document.createElement('div');
    wrapper.className = 'message-wrapper';
    wrapper.dataset.msgIndex = messageIndex;

    const msgDiv = document.createElement('div');
    msgDiv.className = `message ${role}`;

    const avatar = document.createElement('div');
    avatar.className = 'avatar';
    avatar.innerHTML = role === 'user' ? '<i class="fa-solid fa-user"></i>' : '<i class="fa-solid fa-sparkles"></i>';

    const contentDiv = document.createElement('div');
    contentDiv.className = 'message-content';
    contentDiv.setAttribute('data-raw', content);

    if (role === 'user') {
        contentDiv.innerHTML = `<p>${escapeHtml(content).replace(/\n/g, '<br>')}</p>`;

        // Add edit button for user messages
        const editBtn = document.createElement('button');
        editBtn.className = 'user-edit-btn';
        editBtn.innerHTML = '<i class="fa-solid fa-pen"></i>';
        editBtn.title = 'Edit message';
        const idx = messageIndex;
        editBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            startEditMessage(wrapper, idx, content);
        });
        contentDiv.appendChild(editBtn);
    } else {
        contentDiv.innerHTML = formatThinkingContent(content, false);
    }

    msgDiv.appendChild(avatar);
    msgDiv.appendChild(contentDiv);
    wrapper.appendChild(msgDiv);

    // Add action buttons for assistant messages
    if (role === 'assistant') {
        const actions = createMessageActions(contentDiv);
        wrapper.appendChild(actions);
    }

    messagesContainer.appendChild(wrapper);

    // Apply syntax highlighting and copy buttons
    addCopyButtons(msgDiv);
    msgDiv.querySelectorAll('pre code').forEach((block) => {
        hljs.highlightElement(block);
    });

    messageIndex++;
    scrollToBottom();
    return contentDiv;
}

// ============ Edit User Messages ============

function startEditMessage(wrapper, msgIndex, originalContent) {
    if (isGenerating) return;

    const contentDiv = wrapper.querySelector('.message-content');
    const raw = contentDiv.getAttribute('data-raw') || originalContent;

    // Replace content with editable textarea
    contentDiv.innerHTML = '';

    const textarea = document.createElement('textarea');
    textarea.className = 'edit-textarea';
    textarea.value = raw;
    textarea.rows = Math.max(2, raw.split('\n').length);

    const actionsDiv = document.createElement('div');
    actionsDiv.className = 'edit-actions';

    const saveBtn = document.createElement('button');
    saveBtn.className = 'edit-save-btn';
    saveBtn.textContent = 'Save & Resend';

    const cancelBtn = document.createElement('button');
    cancelBtn.className = 'edit-cancel-btn';
    cancelBtn.textContent = 'Cancel';

    actionsDiv.appendChild(cancelBtn);
    actionsDiv.appendChild(saveBtn);
    contentDiv.appendChild(textarea);
    contentDiv.appendChild(actionsDiv);

    textarea.focus();

    cancelBtn.addEventListener('click', () => {
        // Restore original content
        contentDiv.setAttribute('data-raw', raw);
        contentDiv.innerHTML = `<p>${escapeHtml(raw).replace(/\n/g, '<br>')}</p>`;
        // Re-add edit button
        const editBtn = document.createElement('button');
        editBtn.className = 'user-edit-btn';
        editBtn.innerHTML = '<i class="fa-solid fa-pen"></i>';
        editBtn.title = 'Edit message';
        editBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            startEditMessage(wrapper, msgIndex, raw);
        });
        contentDiv.appendChild(editBtn);
    });

    saveBtn.addEventListener('click', async () => {
        const newText = textarea.value.trim();
        if (!newText) return;
        await executeEditAndResend(msgIndex, newText);
    });

    textarea.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && e.ctrlKey) {
            e.preventDefault();
            saveBtn.click();
        }
    });
}

async function executeEditAndResend(msgIndex, newText) {
    if (isGenerating || !currentConversationId) return;

    try {
        // Delete all messages from this index onward in the DB
        await ApiService.deleteMessagesAfter(currentConversationId, msgIndex);

        // Remove all message wrappers from this index onward in the DOM
        const allWrappers = messagesContainer.querySelectorAll('.message-wrapper');
        for (let i = allWrappers.length - 1; i >= 0; i--) {
            const idx = parseInt(allWrappers[i].dataset.msgIndex);
            if (idx >= msgIndex) {
                allWrappers[i].remove();
            }
        }

        // Reset messageIndex to where we truncated
        messageIndex = msgIndex;

        // Send the edited message through the normal flow
        messageInput.value = newText;
        await sendMessage();
    } catch (e) {
        console.error('Edit and resend failed:', e);
        alert('Failed to edit message. Please try again.');
    }
}

// ============ Copy Code Button ============

function addCopyButtons(container) {
    container.querySelectorAll('pre').forEach(pre => {
        if (pre.querySelector('.copy-code-btn')) return;

        const btn = document.createElement('button');
        btn.className = 'copy-code-btn';
        btn.innerHTML = '<i class="fa-regular fa-copy"></i> Copy';
        btn.addEventListener('click', async () => {
            const codeEl = pre.querySelector('code');
            const text = codeEl ? codeEl.textContent : pre.textContent;
            await copyToClipboard(text);
            btn.innerHTML = '<i class="fa-solid fa-check"></i> Copied!';
            btn.classList.add('copied');
            setTimeout(() => {
                btn.innerHTML = '<i class="fa-regular fa-copy"></i> Copy';
                btn.classList.remove('copied');
            }, 2000);
        });
        pre.appendChild(btn);
    });
}

// ============ Message Actions Toolbar ============

function createMessageActions(contentDiv, stats = null) {
    const actionsDiv = document.createElement('div');
    actionsDiv.className = 'message-actions';

    // Copy message button
    const copyBtn = document.createElement('button');
    copyBtn.className = 'action-btn';
    copyBtn.innerHTML = '<i class="fa-regular fa-copy"></i> Copy';
    copyBtn.addEventListener('click', async () => {
        const rawContent = contentDiv.getAttribute('data-raw') || contentDiv.textContent;
        await copyToClipboard(rawContent);
        copyBtn.innerHTML = '<i class="fa-solid fa-check"></i> Copied!';
        copyBtn.classList.add('copied');
        setTimeout(() => {
            copyBtn.innerHTML = '<i class="fa-regular fa-copy"></i> Copy';
            copyBtn.classList.remove('copied');
        }, 2000);
    });
    actionsDiv.appendChild(copyBtn);

    // Regenerate button
    const regenBtn = document.createElement('button');
    regenBtn.className = 'action-btn regen-btn';
    regenBtn.innerHTML = '<i class="fa-solid fa-rotate"></i> Regenerate';
    regenBtn.style.display = 'none';
    regenBtn.addEventListener('click', () => regenerateResponse());
    actionsDiv.appendChild(regenBtn);

    // Generation Stats badge
    if (stats && stats.completion_tokens !== undefined) {
        const statsPill = document.createElement('span');
        statsPill.className = 'message-stats';
        const pTok = stats.prompt_tokens || 0;
        const cTok = stats.completion_tokens || 0;
        const totalTok = stats.total_tokens || (pTok + cTok);
        const tokPerSec = stats.tok_per_sec || 0;
        const elapsed = stats.elapsed_sec || 0;

        statsPill.title = `Prompt: ${pTok} tokens | Completion: ${cTok} tokens | Total: ${totalTok} tokens | Time: ${elapsed}s`;
        statsPill.innerHTML = `<i class="fa-solid fa-bolt"></i> ${cTok} tokens · ${tokPerSec} tok/s (${elapsed}s)`;
        actionsDiv.appendChild(statsPill);
    }

    return actionsDiv;
}

function updateRegenerateButtons() {
    document.querySelectorAll('.regen-btn').forEach(btn => {
        btn.style.display = 'none';
    });
    const allRegenBtns = document.querySelectorAll('.regen-btn');
    if (allRegenBtns.length > 0) {
        allRegenBtns[allRegenBtns.length - 1].style.display = 'flex';
    }
}

// ============ Regenerate Response ============

async function regenerateResponse() {
    if (isGenerating || !currentConversationId) return;

    try {
        await ApiService.deleteLastMessage(currentConversationId);
        const deletedUserMsg = await ApiService.deleteLastMessage(currentConversationId);

        if (!deletedUserMsg || deletedUserMsg.role !== 'user') {
            alert('Could not regenerate: unexpected message state.');
            return;
        }

        const userText = deletedUserMsg.content;

        // Remove last assistant message wrapper from DOM
        const wrappers = messagesContainer.querySelectorAll('.message-wrapper');
        if (wrappers.length > 0) {
            wrappers[wrappers.length - 1].remove();
        }
        // Remove last user message wrapper from DOM
        const remainingWrappers = messagesContainer.querySelectorAll('.message-wrapper');
        if (remainingWrappers.length > 0) {
            remainingWrappers[remainingWrappers.length - 1].remove();
        }

        // Adjust messageIndex
        messageIndex = Math.max(0, messageIndex - 2);

        messageInput.value = userText;
        await sendMessage();
    } catch (e) {
        console.error('Regeneration failed:', e);
        alert('Failed to regenerate response. Please try again.');
    }
}

// ============ Clipboard Utility ============

async function copyToClipboard(text) {
    try {
        await navigator.clipboard.writeText(text);
    } catch (e) {
        const textarea = document.createElement('textarea');
        textarea.value = text;
        textarea.style.position = 'fixed';
        textarea.style.opacity = '0';
        document.body.appendChild(textarea);
        textarea.select();
        document.execCommand('copy');
        document.body.removeChild(textarea);
    }
}

// ============ Core Chat ============

function scrollToBottom() {
    chatArea.scrollTop = chatArea.scrollHeight;
}

function escapeHtml(unsafe) {
    return unsafe
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

async function sendMessage() {
    if (isGenerating) return;
    const text = messageInput.value.trim();
    if (!text) return;

    lastUserMessageText = text;

    // UI updates
    messageInput.value = '';
    messageInput.style.height = 'auto';
    sendBtn.style.display = 'none';
    stopBtn.style.display = 'flex';

    // Create new conversation if needed
    if (!currentConversationId) {
        const title = text.length > 30 ? text.substring(0, 30) + '...' : text;
        const conv = await ApiService.createConversation(title);
        currentConversationId = conv.id;
        loadConversations();
    }

    showChatArea();
    appendMessage('user', text);

    // Create empty assistant message
    closeMobileSidebar();

    const wrapper = document.createElement('div');
    wrapper.className = 'message-wrapper';
    wrapper.dataset.msgIndex = messageIndex;

    const msgDiv = document.createElement('div');
    msgDiv.className = `message assistant`;
    msgDiv.innerHTML = `
        <div class="avatar"><i class="fa-solid fa-sparkles"></i></div>
        <div class="message-content"><span class="streaming-cursor"></span></div>
    `;
    wrapper.appendChild(msgDiv);
    messagesContainer.appendChild(wrapper);
    scrollToBottom();

    const contentDiv = msgDiv.querySelector('.message-content');

    // Start streaming
    isGenerating = true;
    abortController = new AbortController();

    const requestBody = {
        conversation_id: currentConversationId,
        message: text,
        system_prompt: getSystemPrompt(),
        temperature: parseFloat(document.getElementById('temp-slider').value),
        top_p: parseFloat(document.getElementById('topp-slider').value),
        max_tokens: parseInt(document.getElementById('max-tokens-input').value)
    };

    let fullResponse = "";
    let generationStats = null;

    try {
        const response = await fetch(`${API_BASE}/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(requestBody),
            signal: abortController.signal
        });

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));
            throw new Error(errorData.detail || `Server error (${response.status})`);
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder("utf-8");

        while (true) {
            const { value, done } = await reader.read();
            if (done) break;

            const chunk = decoder.decode(value, { stream: true });
            const lines = chunk.split('\n\n');

            for (const line of lines) {
                if (line.startsWith('data: ')) {
                    const dataStr = line.substring(6);
                    if (dataStr.trim() === '') continue;
                    try {
                        const data = JSON.parse(dataStr);
                        if (data.error) {
                            fullResponse += `\n\n**Error**: ${data.error}`;
                            break;
                        }
                        if (data.done) {
                            if (data.stats) {
                                generationStats = data.stats;
                            }
                            break;
                        }
                        if (data.text) {
                            fullResponse += data.text;
                            contentDiv.innerHTML = formatThinkingContent(fullResponse, true);
                            scrollToBottom();
                        }
                    } catch (e) {
                        console.error("Error parsing stream data:", e, dataStr);
                    }
                }
            }
        }

        // Final render
        contentDiv.innerHTML = formatThinkingContent(fullResponse, false);
        contentDiv.setAttribute('data-raw', fullResponse);
        addCopyButtons(msgDiv);
        contentDiv.querySelectorAll('pre code').forEach((block) => hljs.highlightElement(block));

        // Add actions toolbar with generation stats
        const actions = createMessageActions(contentDiv, generationStats);
        wrapper.appendChild(actions);
        messageIndex++;
        updateRegenerateButtons();

    } catch (e) {
        if (e.name === 'AbortError') {
            contentDiv.innerHTML = formatThinkingContent(fullResponse, false) + '<br><br><em>Generation stopped.</em>';
        } else {
            contentDiv.innerHTML = formatThinkingContent(fullResponse, false) + `<br><br><em>Error: ${escapeHtml(e.message)}</em>`;
        }
        contentDiv.setAttribute('data-raw', fullResponse);
        const actions = createMessageActions(contentDiv, null);
        wrapper.appendChild(actions);
        messageIndex++;
        updateRegenerateButtons();
    } finally {
        isGenerating = false;
        sendBtn.style.display = 'flex';
        stopBtn.style.display = 'none';
        messageInput.focus();
    }
}

function stopGeneration() {
    if (abortController) {
        abortController.abort();
    }
}

// Start
document.addEventListener('DOMContentLoaded', init);
