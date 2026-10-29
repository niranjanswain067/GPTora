# ⚡ GPTora — Private Local AI Chatbot

<p align="center">
  <img src="https://img.shields.io/badge/Local_AI-100%25_Offline-6366f1?style=for-the-badge&logo=cpu" alt="Offline">
  <img src="https://img.shields.io/badge/Privacy-Zero_Cloud-22c55e?style=for-the-badge&logo=shield" alt="Privacy">
  <img src="https://img.shields.io/badge/Engine-llama.cpp_Python-f59e0b?style=for-the-badge&logo=python" alt="Engine">
  <img src="https://img.shields.io/badge/Format-GGUF_/_ChatML-ec4899?style=for-the-badge" alt="GGUF">
  <img src="https://img.shields.io/badge/License-MIT-3b82f6?style=for-the-badge" alt="License">
</p>

**GPTora** is a sleek, modern, 100% private, and offline AI chat application powered by quantized GGUF models via `llama-cpp-python`, a FastAPI backend, SQLite local database, and a vanilla responsive glassmorphic frontend. No telemetry, no API keys, and zero cloud dependency.

---

## ✨ Features

### 🧠 Advanced Inference & Reasoning
- **Live Thinking Tokens**: Automatically parses and renders `<think>...</think>` internal reasoning blocks (supported by Qwen 2.5 / Qwen 3 / DeepSeek R1) in an interactive, collapsible glassmorphic accordion with live thinking animations.
- **Multiple Model Hot-Swapping**: Drops any `.gguf` file into `Model/` and switches between models instantly on the fly directly from the UI without restarting the server.
- **Real-Time Token & Performance Stats**: Measures prompt tokens, completion tokens, latency, and tokens/sec (`⚡ 32.5 tok/s`), displayed in message toolbars.
- **GPU Acceleration Toggle**: Configurable GPU layer offloading (`n_gpu_layers`) with instant reload support for CUDA/ROCm and CPU fallback.

### 💬 Conversation & Interaction
- **Full Chat History**: Local SQLite storage preserving conversations, timestamps, and message threads.
- **Inline Renaming**: Double-click any conversation title in the sidebar to rename it inline.
- **Edit & Resend**: Edit earlier user prompts directly in place; the conversation truncates and regenerates from that turn forward.
- **One-Click Regenerate**: Easily resend the last prompt to get an alternative model completion.
- **Client-Side Search**: Instant fuzzy filtering of past conversations in the sidebar.
- **Conversation Export**: One-click download of conversations in either clean Markdown (`.md`) or structured JSON (`.json`).
- **Markdown & Syntax Highlighting**: Full Markdown formatting with Highlight.js code blocks and one-click copy buttons on code snippets.

### 🎨 Design & Accessibility
- **Modern Glassmorphic UI**: Thoughtfully designed with HSL color palettes, dark and light themes, smooth micro-interactions, and Inter typography.
- **Mobile Responsive**: Off-canvas sliding drawer with dark backdrop overlay for smooth mobile phone and tablet usability.
- **Custom System Prompts**: Set custom assistant personas and instructions that persist across sessions.
- **Sampling Controls**: Live sliders for Temperature, Top-P, Top-K, and Max Tokens.

---

## 🏗️ Architecture

```
GPTora/
├── Model/                      # Local GGUF models directory
│   └── qwen3-0.6b-q4_k_m.gguf  # Default lightweight model (~484 MB)
├── backend/
│   ├── config.py               # Path discovery, model scanning & defaults
│   ├── database.py             # SQLite persistence (conversations & messages)
│   ├── llm_engine.py           # llama.cpp wrapper, ChatML prompt formatting & token tracking
│   ├── main.py                 # FastAPI REST & SSE streaming endpoints
│   └── schemas.py              # Pydantic request & response models
├── data/
│   └── gptora.db               # SQLite database
├── frontend/
│   ├── css/
│   │   └── style.css           # Glassmorphism design system & responsive styling
│   ├── js/
│   │   ├── api.js              # Fetch client for backend endpoints
│   │   └── chat.js             # SSE stream consumer, markdown & thinking parser
│   └── index.html              # Single-page interface
├── requirements.txt            # Python dependencies
└── run.bat                     # Windows 1-click startup script
```

---

## 🚀 Quick Start

### Windows (1-Click Launch)
Double-click `run.bat` or run:
```cmd
run.bat
```
`run.bat` automatically:
1. Creates a Python virtual environment (`venv/`).
2. Installs dependencies from `requirements.txt`.
3. Starts the Uvicorn server on `http://127.0.0.1:8000`.
4. Opens your default web browser to the chat interface.

### Manual Setup (Linux / macOS / Windows)

1. **Clone or navigate to the repository:**
   ```bash
   git clone https://github.com/niranjanswain067/GPTora.git
   cd GPTora
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # Linux/macOS:
   source venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Launch the server:**
   ```bash
   uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```
   Open `http://127.0.0.1:8000` in your web browser.

---

## 🤖 Model Setup & Recommendations

Place any `.gguf` file into the `Model/` directory. GPTora will automatically discover it on startup or when clicking **Rescan** in Settings.

| Model | Recommended Quant | Size | Use Case |
|---|---|---|---|
| **Qwen 2.5 / 3 0.6B** *(Default)* | `Q4_K_M` | ~484 MB | Ultra-fast CPU inference, instant testing |
| **Qwen 2.5 1.5B / 3B** | `Q4_K_M` / `Q5_K_M` | 1.1 GB – 2.2 GB | Great reasoning & chat balance for laptops |
| **DeepSeek-R1-Distill-Qwen-1.5B** | `Q4_K_M` | ~1.1 GB | Deep reasoning with `<think>` blocks |
| **Llama-3.2-1B / 3B** | `Q4_K_M` | ~1.2 GB – 2.4 GB | General instruction following |
| **Phi-3.5-mini 3.8B** | `Q4_K_M` | ~2.3 GB | High-accuracy technical tasks |

> [!TIP]
> Download GGUF models directly from [Hugging Face](https://huggingface.co/models?search=gguf) (e.g., from `Qwen`, `bartowski`, or `TheBloke`).

---

## ⚡ GPU Acceleration (CUDA / Metal / ROCm)

By default, GPTora runs on the CPU. To offload layers to an NVIDIA GPU:
1. Re-install `llama-cpp-python` with CUDA support:
   ```bash
   pip uninstall llama-cpp-python -y
   set CMAKE_ARGS=-DGGML_CUDA=on
   pip install llama-cpp-python --no-cache-dir
   ```
2. In the GPTora **Settings Modal** (gear icon), set **GPU Layers** to:
   - `-1`: Offload all model layers to VRAM.
   - `16`, `24`, `32`: Offload partial layers to fit available VRAM.
3. Click **Load & Apply**.

---

## 📡 API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/model` | Information on current model, backend, and GPU layers |
| `GET` | `/api/models` | List all available `.gguf` files in `Model/` |
| `POST` | `/api/model/reload` | Hot-swap model or change GPU offload layers |
| `POST` | `/api/chat` | Server-Sent Events (SSE) streaming chat completion |
| `GET` | `/api/conversations` | List all saved conversations |
| `POST` | `/api/conversations` | Create a new conversation |
| `GET` | `/api/conversations/{id}` | Fetch conversation messages |
| `DELETE`| `/api/conversations/{id}` | Delete a conversation |
| `PUT` | `/api/conversations/{id}/title` | Rename conversation |
| `GET` | `/api/conversations/{id}/export?format=md\|json` | Export conversation |

---

## 🛡️ Privacy & Security

- **100% Offline**: No network requests leave your computer.
- **No Analytics / Telemetry**: No tracking cookies or usage reports.
- **Local Storage Only**: Messages and metadata are kept in `data/gptora.db`.

---

## 📄 License

This project is licensed under the MIT License.
