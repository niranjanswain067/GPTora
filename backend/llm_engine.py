import os
import gc
import time
from typing import List, Dict, Any, Generator, Union
from llama_cpp import Llama
from backend.config import get_model_path, list_available_models, CONTEXT_SIZE, DEFAULT_GEN_SETTINGS, GPU_LAYERS

# Global model instance, current model filename and error state
_llm_instance = None
_model_error = None
_current_gpu_layers = GPU_LAYERS
_current_model_filename = None

def get_llm() -> Llama:
    global _llm_instance, _model_error, _current_gpu_layers, _current_model_filename
    if _model_error:
        raise RuntimeError(_model_error)
    if _llm_instance is None:
        try:
            model_path = get_model_path(_current_model_filename)
            _current_model_filename = os.path.basename(model_path)
            print(f"Loading model {_current_model_filename} from {model_path} (GPU layers: {_current_gpu_layers})...")
            _llm_instance = Llama(
                model_path=model_path,
                n_ctx=CONTEXT_SIZE,
                n_gpu_layers=_current_gpu_layers,
                verbose=False
            )
            print("Model loaded successfully.")
        except Exception as e:
            _model_error = str(e)
            print(f"ERROR: Failed to load model: {_model_error}")
            raise RuntimeError(_model_error)
    return _llm_instance

def reload_model(gpu_layers: int = 0, model_filename: str = None) -> Dict[str, Any]:
    """Unload the current model and reload with new settings or new model file."""
    global _llm_instance, _model_error, _current_gpu_layers, _current_model_filename
    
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

def generate_stream(messages: List[Dict[str, str]], settings: Dict[str, Any] = None) -> Generator[Union[str, Dict[str, Any]], None, None]:
    """
    Generate text using the model and yield tokens as they are generated.
    Yields string token chunks during generation, and a dictionary with stats as the final item.
    """
    llm = get_llm()
    prompt = format_prompt(messages)
    
    # Compute prompt token count safely
    try:
        prompt_tokens = len(llm.tokenize(prompt.encode("utf-8")))
    except Exception:
        prompt_tokens = max(1, len(prompt.split()))

    # Merge default settings with user settings
    gen_params = DEFAULT_GEN_SETTINGS.copy()
    if settings:
        for k, v in settings.items():
            if v is not None:
                gen_params[k] = v

    stream = llm(
        prompt,
        stream=True,
        max_tokens=gen_params.get("max_tokens"),
        temperature=gen_params.get("temperature"),
        top_p=gen_params.get("top_p"),
        top_k=gen_params.get("top_k"),
        repeat_penalty=gen_params.get("repetition_penalty", 1.1),
        stop=["<|im_end|>"]
    )
    
    start_time = time.time()
    completion_tokens = 0

    for output in stream:
        chunk = output["choices"][0]["text"]
        if chunk:
            completion_tokens += 1
            yield chunk

    elapsed = time.time() - start_time
    tok_per_sec = round(completion_tokens / elapsed, 1) if elapsed > 0 else 0.0

    # Yield final generation statistics
    yield {
        "stats": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "elapsed_sec": round(elapsed, 2),
            "tok_per_sec": tok_per_sec
        }
    }

def get_model_info() -> Dict[str, Any]:
    available = list_available_models()
    if _model_error:
        return {
            "error": _model_error,
            "status": "error",
            "gpu_layers": _current_gpu_layers,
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
            "context_size": CONTEXT_SIZE,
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
            "available_models": available,
            "current_model": _current_model_filename
        }

