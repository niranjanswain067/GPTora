import os
import gc
import time
from typing import List, Dict, Any, Generator, Union
from llama_cpp import Llama
from backend.config import (
    get_model_path,
    list_available_models,
    CONTEXT_SIZE,
    DEFAULT_GEN_SETTINGS,
    GPU_LAYERS,
    DEFAULT_CHAT_TEMPLATE,
    SUPPORTED_CHAT_TEMPLATES,
)

# Global model instance, current model filename and error state
_llm_instance = None
_model_error = None
_current_gpu_layers = GPU_LAYERS
_current_model_filename = None
_current_context_size = CONTEXT_SIZE
_current_chat_template = DEFAULT_CHAT_TEMPLATE

def get_llm() -> Llama:
    global _llm_instance, _model_error, _current_gpu_layers, _current_model_filename
    if _model_error:
        raise RuntimeError(_model_error)
    if _llm_instance is None:
        try:
            model_path = get_model_path(_current_model_filename)
            _current_model_filename = os.path.basename(model_path)
            print(
                f"Loading model {_current_model_filename} from {model_path} "
                f"(GPU layers: {_current_gpu_layers}, n_ctx: {_current_context_size}, template: {_current_chat_template})..."
            )
            llama_kwargs = {
                "model_path": model_path,
                "n_ctx": _current_context_size,
                "n_gpu_layers": _current_gpu_layers,
                "verbose": False,
            }
            if _current_chat_template and _current_chat_template != "auto":
                llama_kwargs["chat_format"] = _current_chat_template

            _llm_instance = Llama(**llama_kwargs)
            print("Model loaded successfully.")
        except Exception as e:
            _model_error = str(e)
            print(f"ERROR: Failed to load model: {_model_error}")
            raise RuntimeError(_model_error)
    return _llm_instance

def reload_model(
    gpu_layers: int = 0,
    model_filename: str = None,
    context_size: int = None,
    chat_template: str = None,
) -> Dict[str, Any]:
    """Unload the current model and reload with new settings or new model file."""
    global _llm_instance, _model_error, _current_gpu_layers, _current_model_filename
    global _current_context_size, _current_chat_template

    valid_templates = {t["id"] for t in SUPPORTED_CHAT_TEMPLATES}
    if chat_template is not None and chat_template not in valid_templates:
        return {
            "error": f"Unsupported chat template '{chat_template}'.",
            "status": "error",
            "available_models": list_available_models(),
        }

    # Unload current model
    if _llm_instance is not None:
        del _llm_instance
        _llm_instance = None
        gc.collect()

    # Reset error state and update settings
    _model_error = None
    _current_gpu_layers = gpu_layers
    if model_filename:
        _current_model_filename = model_filename
    if context_size is not None:
        _current_context_size = context_size
    if chat_template is not None:
        _current_chat_template = chat_template
    
    # Try to load with new settings
    try:
        get_llm()
        return get_model_info()
    except Exception as e:
        return {"error": str(e), "status": "error", "available_models": list_available_models()}

def is_model_available() -> bool:
    """Check if the model is loaded or can be loaded without error."""
    return _model_error is None and (_llm_instance is not None or _can_find_model())

def _can_find_model() -> bool:
    """Check if a model file exists without loading it."""
    try:
        get_model_path(_current_model_filename)
        return True
    except FileNotFoundError:
        return False

def get_model_error() -> str:
    """Return the model error message, or None if no error."""
    return _model_error

def get_current_gpu_layers() -> int:
    """Return the current GPU layers setting."""
    return _current_gpu_layers

def get_current_model_filename() -> str:
    """Return the current model filename."""
    return _current_model_filename

def format_prompt(messages: List[Dict[str, str]]) -> str:
    """
    Format messages into ChatML format for Qwen models.
    """
    prompt = ""
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        prompt += f"<|im_start|>{role}\n{content}<|im_end|>\n"
    
    # Add the prompt for the assistant to start generating
    prompt += "<|im_start|>assistant\n"
    return prompt

def _supports_thinking_toggle(llm: Llama) -> bool:
    """Return True if the loaded model's GGUF template supports Qwen3 thinking toggle."""
    metadata = getattr(llm, "metadata", None)
    if isinstance(metadata, dict):
        tpl = metadata.get("tokenizer.chat_template", "")
        return isinstance(tpl, str) and "enable_thinking" in tpl
    return False


def _prepare_direct_messages(llm: Llama, messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Copy messages and append /no_think for Qwen3-style models to stream answers directly."""
    copied = [dict(m) for m in messages]
    if _supports_thinking_toggle(llm):
        for msg in reversed(copied):
            if msg.get("role") == "user":
                content = msg.get("content", "")
                if "/no_think" not in content and "/think" not in content:
                    msg["content"] = f"{content} /no_think"
                break
    return copied


def _strip_think_stream(chunks: Generator[str, None, None]) -> Generator[str, None, None]:
    """Filter out <think>...</think> blocks from a token stream in real time."""
    in_think = False
    buf = ""
    open_tag = "<think>"
    close_tag = "</think>"
    trim_leading_newlines = False

    for chunk in chunks:
        buf += chunk
        while buf:
            if in_think:
                end_idx = buf.find(close_tag)
                if end_idx != -1:
                    buf = buf[end_idx + len(close_tag):]
                    in_think = False
                    trim_leading_newlines = True
                else:
                    if len(buf) >= len(close_tag):
                        buf = buf[-(len(close_tag) - 1):]
                    break
            else:
                if trim_leading_newlines:
                    stripped = buf.lstrip("\r\n")
                    if not stripped:
                        buf = ""
                        break
                    buf = stripped
                    trim_leading_newlines = False

                start_idx = buf.find(open_tag)
                if start_idx != -1:
                    if start_idx > 0:
                        yield buf[:start_idx]
                    buf = buf[start_idx + len(open_tag):]
                    in_think = True
                else:
                    hold = 0
                    max_check = min(len(buf), len(open_tag) - 1)
                    for k in range(max_check, 0, -1):
                        if open_tag.startswith(buf[-k:]):
                            hold = k
                            break
                    emit = buf[:-hold] if hold else buf
                    if emit:
                        yield emit
                    buf = buf[-hold:] if hold else ""
                    break

    if not in_think and buf:
        if trim_leading_newlines:
            buf = buf.lstrip("\r\n")
        if buf:
            yield buf


def _get_detected_template_label() -> str:
    """Describe the active chat template based on GGUF metadata or explicit override."""
    if _current_chat_template != "auto":
        return _current_chat_template
    if _llm_instance is not None:
        metadata = getattr(_llm_instance, "metadata", None)
        if isinstance(metadata, dict) and metadata.get("tokenizer.chat_template"):
            return "GGUF native"
        return "chatml (fallback)"
    return "auto (GGUF native)"


def _estimate_message_tokens(llm: Llama, msg: Dict[str, str]) -> int:
    """Estimate token count for a single message including chat template overhead."""
    content = msg.get("content", "")
    if llm is not None:
        try:
            return len(llm.tokenize(content.encode("utf-8"), add_bos=False)) + 4
        except Exception:
            pass
    return max(4, len(content) // 4 + 4)


def _estimate_prompt_tokens(llm: Llama, messages: List[Dict[str, str]]) -> int:
    """Estimate prompt token count using the model tokenizer."""
    try:
        return 2 + sum(_estimate_message_tokens(llm, msg) for msg in messages)
    except Exception:
        prompt = format_prompt(messages)
        return max(1, len(prompt.split()))


def trim_messages_to_context(
    llm: Llama,
    messages: List[Dict[str, str]],
    max_tokens: int = None,
    context_size: int = None,
):
    """
    Keep system prompt (if any) and most recent messages within the available
    context window, reserving room for completion tokens.
    Returns (trimmed_messages, trimmed_count, estimated_prompt_tokens).
    """
    if not messages:
        return [], 0, 0

    ctx = context_size or _current_context_size
    if max_tokens is None or max_tokens <= 0:
        reserve = min(512, ctx // 4)
    else:
        reserve = min(max(128, max_tokens), ctx // 2)
    prompt_budget = max(256, ctx - reserve)

    system_msgs = []
    history = list(messages)
    if history and history[0].get("role") == "system":
        system_msgs = [history.pop(0)]

    if not history:
        est = _estimate_prompt_tokens(llm, system_msgs)
        return system_msgs, 0, est

    sys_tokens = 2 + sum(_estimate_message_tokens(llm, m) for m in system_msgs)
    # Always keep the latest message (typically the current user turn)
    latest_msg = history[-1]
    latest_tokens = _estimate_message_tokens(llm, latest_msg)

    kept_reversed = [latest_msg]
    used_tokens = sys_tokens + latest_tokens

    for msg in reversed(history[:-1]):
        msg_tokens = _estimate_message_tokens(llm, msg)
        if used_tokens + msg_tokens > prompt_budget:
            break
        kept_reversed.append(msg)
        used_tokens += msg_tokens

    kept_history = list(reversed(kept_reversed))
    trimmed_count = len(history) - len(kept_history)
    return system_msgs + kept_history, trimmed_count, used_tokens


def estimate_context_usage(messages: List[Dict[str, str]]) -> Dict[str, Any]:
    """Estimate current context window usage for a message list."""
    tokens = _estimate_prompt_tokens(_llm_instance, messages) if messages else 0
    ctx = _current_context_size
    used_pct = round(min(100.0, (tokens / ctx) * 100), 1) if ctx > 0 else 0.0
    return {
        "tokens": tokens,
        "context_size": ctx,
        "used_pct": used_pct,
    }


def generate_stream(messages: List[Dict[str, str]], settings: Dict[str, Any] = None) -> Generator[Union[str, Dict[str, Any]], None, None]:
    """
    Generate text using the model's universal chat template (or selected template)
    and yield tokens as they are generated.
    Yields string token chunks during generation, and a dictionary with stats as the final item.
    """
    llm = get_llm()

    # Merge default settings with user settings
    gen_params = DEFAULT_GEN_SETTINGS.copy()
    if settings:
        for k, v in settings.items():
            if v is not None:
                gen_params[k] = v

    raw_max_tokens = gen_params.get("max_tokens")
    effective_max_tokens = raw_max_tokens if (raw_max_tokens is not None and raw_max_tokens > 0) else None

    messages, trimmed_count, prompt_tokens = trim_messages_to_context(
        llm,
        messages,
        max_tokens=effective_max_tokens,
    )
    direct_messages = _prepare_direct_messages(llm, messages)
    start_time = time.time()
    completion_tokens = 0
    yielded_any = False

    def _raw_chat_chunks():
        nonlocal prompt_tokens, completion_tokens, yielded_any
        stream = llm.create_chat_completion(
            messages=direct_messages,
            stream=True,
            max_tokens=effective_max_tokens,
            temperature=gen_params.get("temperature"),
            top_p=gen_params.get("top_p"),
            top_k=gen_params.get("top_k"),
            repeat_penalty=gen_params.get("repetition_penalty", 1.1),
        )
        for output in stream:
            if isinstance(output, dict) and isinstance(output.get("usage"), dict):
                prompt_tokens = output["usage"].get("prompt_tokens", prompt_tokens)
            choices = output.get("choices", []) if isinstance(output, dict) else []
            if not choices:
                continue
            delta = choices[0].get("delta", {})
            chunk = delta.get("content")
            if chunk:
                yielded_any = True
                completion_tokens += 1
                yield chunk

    try:
        for visible_chunk in _strip_think_stream(_raw_chat_chunks()):
            yield visible_chunk
    except Exception as e:
        if yielded_any or _current_chat_template != "auto":
            raise
        # Fallback to ChatML completion if a model lacks a compatible GGUF chat template
        print(f"WARN: Native chat template failed ({e}); falling back to ChatML.")
        prompt = format_prompt(direct_messages)
        try:
            prompt_tokens = len(llm.tokenize(prompt.encode("utf-8")))
        except Exception:
            pass

        def _raw_completion_chunks():
            nonlocal completion_tokens
            stream = llm(
                prompt,
                stream=True,
                max_tokens=effective_max_tokens,
                temperature=gen_params.get("temperature"),
                top_p=gen_params.get("top_p"),
                top_k=gen_params.get("top_k"),
                repeat_penalty=gen_params.get("repetition_penalty", 1.1),
                stop=["<|im_end|>"],
            )
            for output in stream:
                chunk = output["choices"][0]["text"]
                if chunk:
                    completion_tokens += 1
                    yield chunk

        for visible_chunk in _strip_think_stream(_raw_completion_chunks()):
            yield visible_chunk

    elapsed = time.time() - start_time
    tok_per_sec = round(completion_tokens / elapsed, 1) if elapsed > 0 else 0.0
    total_tokens = prompt_tokens + completion_tokens
    context_used_pct = round(min(100.0, (total_tokens / _current_context_size) * 100), 1) if _current_context_size > 0 else 0.0

    # Yield final generation statistics
    yield {
        "stats": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "elapsed_sec": round(elapsed, 2),
            "tok_per_sec": tok_per_sec,
            "context_size": _current_context_size,
            "context_used_pct": context_used_pct,
            "trimmed_messages": trimmed_count,
        }
    }


def generate_title(user_message: str, assistant_message: str = "") -> str:
    """
    Generate a concise 3-5 word title for a conversation.
    Falls back to a truncated snippet of the user message on error.
    """
    fallback = (user_message or "New Conversation").strip().splitlines()[0]
    fallback = (fallback[:35] + "...") if len(fallback) > 35 else (fallback or "New Conversation")

    try:
        llm = get_llm()
        snippet_user = (user_message or "")[:400]
        snippet_assistant = (assistant_message or "")[:400]
        prompt_messages = [
            {
                "role": "system",
                "content": (
                    "Generate a concise 3 to 5 word title summarizing this conversation. "
                    "Return ONLY the title text without quotes, markdown, or trailing punctuation."
                ),
            },
            {
                "role": "user",
                "content": f"User: {snippet_user}\nAssistant: {snippet_assistant}",
            },
        ]
        res = llm.create_chat_completion(
            messages=prompt_messages,
            stream=False,
            max_tokens=24,
            temperature=0.3,
        )
        raw_title = res["choices"][0]["message"]["content"] or ""
        # Strip <think>...</think> blocks if a reasoning model emits them
        if "<think>" in raw_title:
            if "</think>" in raw_title:
                raw_title = raw_title.split("</think>", 1)[1]
            else:
                raw_title = ""
        cleaned = raw_title.strip().strip('"\'.,:;!?').splitlines()[0].strip()
        if cleaned and len(cleaned) <= 60:
            return cleaned
    except Exception as e:
        print(f"WARN: Auto-title generation failed ({e}); using fallback.")

    return fallback

def get_model_info() -> Dict[str, Any]:
    available = list_available_models()
    if _model_error:
        return {
            "error": _model_error,
            "status": "error",
            "gpu_layers": _current_gpu_layers,
            "context_size": _current_context_size,
            "chat_template": _current_chat_template,
            "detected_template": _get_detected_template_label(),
            "supported_templates": SUPPORTED_CHAT_TEMPLATES,
            "available_models": available,
            "current_model": _current_model_filename
        }
    try:
        path = get_model_path(_current_model_filename)
        filename = os.path.basename(path)
        display_name = os.path.splitext(filename)[0].replace("-", " ").replace("_", " ").title()
        backend_label = f"llama.cpp ({'GPU: ' + str(_current_gpu_layers) + ' layers' if _current_gpu_layers != 0 else 'CPU'})"
        return {
            "name": display_name,
            "filename": filename,
            "path": path,
            "context_size": _current_context_size,
            "chat_template": _current_chat_template,
            "detected_template": _get_detected_template_label(),
            "supported_templates": SUPPORTED_CHAT_TEMPLATES,
            "backend": backend_label,
            "gpu_layers": _current_gpu_layers,
            "available_models": available,
            "current_model": filename,
            "status": "ok"
        }
    except FileNotFoundError as e:
        return {
            "error": str(e),
            "status": "error",
            "gpu_layers": _current_gpu_layers,
            "context_size": _current_context_size,
            "chat_template": _current_chat_template,
            "detected_template": _get_detected_template_label(),
            "supported_templates": SUPPORTED_CHAT_TEMPLATES,
            "available_models": available,
            "current_model": _current_model_filename
        }

