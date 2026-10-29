import os
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_DIR = BASE_DIR / "model"
DATA_DIR = BASE_DIR / "data"

# Ensure data directory exists
os.makedirs(DATA_DIR, exist_ok=True)

# Database
DB_PATH = DATA_DIR / "gptora.db"

def _find_model_dir() -> Path:
    """Finds the model directory regardless of case (Model vs model)."""
    for name in ["Model", "model"]:
        p = BASE_DIR / name
        if p.exists() and p.is_dir():
            return p
    return MODEL_DIR

def list_available_models():
    """Returns a list of all .gguf model files available in the model directory."""
    m_dir = _find_model_dir()
    if not m_dir.exists():
        return []
    
    models = []
    for file in sorted(m_dir.iterdir()):
        if file.is_file() and file.suffix.lower() == ".gguf":
            size_mb = round(file.stat().st_size / (1024 * 1024), 1)
            # Create a user-friendly display name
            display_name = file.stem.replace("-", " ").replace("_", " ").title()
            models.append({
                "filename": file.name,
                "name": display_name,
                "path": str(file),
                "size_mb": size_mb,
            })
    return models

# Discover model dynamically
def get_model_path(filename: str = None) -> str:
    """Finds the specified .gguf file or the first .gguf file in the model directory."""
    m_dir = _find_model_dir()
    if not m_dir.exists():
        raise FileNotFoundError(f"Model directory not found at {m_dir}")
        
    if filename:
        target = m_dir / filename
        if target.exists() and target.is_file() and target.suffix.lower() == ".gguf":
            return str(target)
        raise FileNotFoundError(f"Model '{filename}' not found in {m_dir}")

    for file in sorted(m_dir.iterdir()):
        if file.suffix.lower() == ".gguf":
            return str(file)
            
    raise FileNotFoundError(f"No .gguf model found in {m_dir}")

# Default generation settings
DEFAULT_GEN_SETTINGS = {
    "temperature": 0.7,
    "top_p": 0.9,
    "top_k": 40,
    "max_tokens": 1024,
    "repetition_penalty": 1.1,
}

# Context size
CONTEXT_SIZE = 4096  # Sensible default for a 0.6B Qwen model

# GPU layers (0 = CPU only, -1 = all layers on GPU)
GPU_LAYERS = int(os.environ.get("GPTORA_GPU_LAYERS", "0"))
