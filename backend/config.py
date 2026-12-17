import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings
from typing import Optional

# Explicitly load .env from backend directory or project root
backend_env = Path(__file__).resolve().parent / ".env"
root_env = Path(__file__).resolve().parent.parent / ".env"

if backend_env.exists():
    load_dotenv(dotenv_path=backend_env, override=True)
elif root_env.exists():
    load_dotenv(dotenv_path=root_env, override=True)

class Settings(BaseSettings):
    APP_NAME: str = "AetherTrade AI Backend"
    APP_VERSION: str = "2.5.0"
    DEBUG: bool = True
    PORT: int = 8000
    HOST: str = "0.0.0.0"
    
    # AI API Keys
    GEMINI_API_KEY: Optional[str] = os.getenv("GEMINI_API_KEY", "")
    NVIDIA_API_KEY: Optional[str] = os.getenv("NVIDIA_API_KEY", "")
    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY", "")
    DEEPSEEK_API_KEY: Optional[str] = os.getenv("DEEPSEEK_API_KEY", os.getenv("NVIDIA_API_KEY", ""))

    # Aliases & Model Settings
    NVIDIA_NIM_API_KEY: Optional[str] = os.getenv("NVIDIA_API_KEY", "")
    NVIDIA_MODEL: str = os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")
    NVIDIA_ENDPOINT: str = os.getenv("NVIDIA_ENDPOINT", "https://integrate.api.nvidia.com/v1")
    NVIDIA_DEEPSEEK_MODEL: str = os.getenv("NVIDIA_DEEPSEEK_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b")
    NVIDIA_KIMI_MODEL: str = os.getenv("NVIDIA_KIMI_MODEL", "nvidia/nemotron-3.5-bolt-e4b")
    NVIDIA_REASONING_MODEL: str = os.getenv("NVIDIA_REASONING_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b")
    NVIDIA_FLAGSHIP_MODEL: str = os.getenv("NVIDIA_FLAGSHIP_MODEL", "nvidia/nemotron-3-ultra-550b-a55b")
    NVIDIA_RISK_MODEL: str = os.getenv("NVIDIA_RISK_MODEL", "nvidia/nemotron-3-ultra-550b-a55b")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite-preview")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o")

    # Model Defaults
    DEFAULT_GEMINI_MODEL: str = "gemini-3.1-flash-lite-preview"
    DEFAULT_NVIDIA_MODEL: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
    DEFAULT_NVIDIA_FLAGSHIP_MODEL: str = "nvidia/nemotron-3-ultra-550b-a55b"
    DEFAULT_NVIDIA_RISK_MODEL: str = "nvidia/nemotron-3-ultra-550b-a55b"
    DEFAULT_NVIDIA_ENDPOINT: str = "https://integrate.api.nvidia.com/v1"
    DEFAULT_OPENAI_MODEL: str = "gpt-4o"
    DEFAULT_DEEPSEEK_MODEL: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    DEFAULT_KIMI_MODEL: str = "nvidia/nemotron-3.5-bolt-e4b"
    
    # Paper Trading Defaults
    DEFAULT_STARTING_BALANCE: float = 10000.0
    DEFAULT_QUOTE_CURRENCY: str = "USDT"
    DEFAULT_RISK_PER_TRADE_PERCENT: float = 5.0
    DEFAULT_MAX_LEVERAGE: int = 20
    
    # Consensus Threshold for Auto-Execution
    AUTO_EXECUTE_CONFIDENCE_THRESHOLD: float = 65.0

    # Offline ML Training Gate (True on local dev/training workstation, False on hosting-only VM)
    ENABLE_LOCAL_ML_TRAINING: bool = os.getenv("ENABLE_LOCAL_ML_TRAINING", "true").lower() in ("1", "true", "yes")

    # Firebase Authentication & RBAC Settings
    FIREBASE_API_KEY: str = os.getenv("FIREBASE_API_KEY", os.getenv("VITE_FIREBASE_API_KEY", ""))
    FIREBASE_AUTH_DOMAIN: str = os.getenv("FIREBASE_AUTH_DOMAIN", os.getenv("VITE_FIREBASE_AUTH_DOMAIN", ""))
    FIREBASE_PROJECT_ID: str = os.getenv("FIREBASE_PROJECT_ID", os.getenv("VITE_FIREBASE_PROJECT_ID", ""))
    FIREBASE_STORAGE_BUCKET: str = os.getenv("FIREBASE_STORAGE_BUCKET", os.getenv("VITE_FIREBASE_STORAGE_BUCKET", ""))
    FIREBASE_MESSAGING_SENDER_ID: str = os.getenv("FIREBASE_MESSAGING_SENDER_ID", os.getenv("VITE_FIREBASE_MESSAGING_SENDER_ID", ""))
    FIREBASE_APP_ID: str = os.getenv("FIREBASE_APP_ID", os.getenv("VITE_FIREBASE_APP_ID", ""))
    ADMIN_EMAILS: str = os.getenv("ADMIN_EMAILS", "swastikjuneja2012@gmail.com")
    AUTH_SECRET_KEY: str = os.getenv("AUTH_SECRET_KEY", "")
    ALLOWED_ORIGINS: str = os.getenv(
        "ALLOWED_ORIGINS",
        "https://aether-trade.duckdns.org,http://localhost:5173,http://127.0.0.1:5173",
    )

    class Config:
        env_file = str(backend_env) if backend_env.exists() else None
        extra = "allow"

settings = Settings()
