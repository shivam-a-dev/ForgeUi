# models.py
import os
from langchain_mistralai import ChatMistralAI
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_openai import ChatOpenAI
from config import get_settings

settings = get_settings()


def build_chat_model(model_name: str, temperature: float = 0.0, timeout: int = 120):
    """
    Universal factory that instantiates any LLM provider by model name or prefix.
    Allows seamlessly replacing models later via environment variables (e.g. CODER_MODEL, CRITIC_MODEL)
    without touching graph or node orchestration code.

    Supported formats:
    - 'claude-3-7-sonnet', 'claude-3-5-sonnet', 'claude-*':
        Uses ChatAnthropic if anthropic API key is available, or OpenRouter fallback.
    - 'gpt-4o', 'gpt-4o-mini', 'o1', 'o3-*':
        Uses ChatOpenAI with OpenAI direct API key.
    - 'openrouter/<provider>/<model>' or '<provider>/<model>':
        Uses ChatOpenAI with OpenRouter endpoint.
    - 'gemini-*':
        Uses ChatGoogleGenerativeAI with Google Gemini API key.
    - 'mistral-*', 'codestral-*':
        Uses ChatMistralAI with Mistral API key.
    """
    clean_name = model_name.strip()
    clean_lower = clean_name.lower()

    # 1. Anthropic Claude (Direct or OpenRouter)
    if "claude" in clean_lower:
        anthropic_key = (
            getattr(settings, "anthropic_api_key", None)
            and settings.anthropic_api_key.get_secret_value()
        ) or os.getenv("ANTHROPIC_API_KEY")

        if anthropic_key:
            try:
                from langchain_anthropic import ChatAnthropic
                return ChatAnthropic(
                    model=clean_name,
                    api_key=anthropic_key,
                    temperature=temperature,
                    timeout=timeout,
                    max_retries=2,
                )
            except ImportError:
                print("[models] langchain-anthropic not installed; falling back to OpenRouter for Claude.")

        # Fallback to OpenRouter for Claude if OpenRouter key exists
        openrouter_key = (
            settings.openrouter_api_key.get_secret_value()
            if settings.openrouter_api_key else os.getenv("OPENROUTER_API_KEY")
        )
        if openrouter_key:
            openrouter_model = clean_name if "/" in clean_name else f"anthropic/{clean_name}"
            return ChatOpenAI(
                model=openrouter_model,
                api_key=openrouter_key,
                base_url="https://openrouter.ai/api/v1",
                temperature=temperature,
                timeout=timeout,
                max_retries=2,
            )

    # 2. OpenAI Direct (GPT-4o, o3, etc.)
    if any(clean_lower.startswith(prefix) for prefix in ("gpt-", "o1", "o3", "chatgpt")):
        openai_key = (
            settings.openai_api_key.get_secret_value()
            if settings.openai_api_key else os.getenv("OPENAI_API_KEY")
        )
        return ChatOpenAI(
            model=clean_name,
            api_key=openai_key,
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    # 3. OpenRouter explicitly prefixed
    if clean_lower.startswith("openrouter/") or ("/" in clean_name and not clean_lower.startswith("groq/")):
        target_model = clean_name.replace("openrouter/", "")
        openrouter_key = (
            settings.openrouter_api_key.get_secret_value()
            if settings.openrouter_api_key else os.getenv("OPENROUTER_API_KEY")
        )
        return ChatOpenAI(
            model=target_model,
            api_key=openrouter_key,
            base_url="https://openrouter.ai/api/v1",
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    # 4. Google Gemini
    if "gemini" in clean_lower:
        return ChatGoogleGenerativeAI(
            model=clean_name,
            api_key=settings.gemini_api_key.get_secret_value(),
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    # 5. Mistral / Codestral
    if "mistral" in clean_lower or "codestral" in clean_lower:
        return ChatMistralAI(
            model=clean_name,
            api_key=settings.mistral_api_key.get_secret_value(),
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    # 6. Groq
    if clean_lower.startswith("groq/"):
        target_model = clean_name.replace("groq/", "")
        from langchain_groq import ChatGroq
        return ChatGroq(
            model=target_model,
            api_key=settings.groq_api_key.get_secret_value(),
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    # Default fallback
    return ChatGoogleGenerativeAI(
        model=clean_name,
        api_key=settings.gemini_api_key.get_secret_value(),
        temperature=temperature,
        timeout=timeout,
        max_retries=1,
    )


# 1. Fast & Cheap (For Guardrail & Summary) - Mistral Tiny with Gemini Lite Fallback
fast_gemini = ChatGoogleGenerativeAI(
    model="gemini-flash-lite-latest",
    api_key=settings.gemini_api_key.get_secret_value(),
    timeout=20,
    max_retries=1,
)

fast_mistral = ChatMistralAI(
    model="mistral-tiny",
    api_key=settings.mistral_api_key.get_secret_value(),
    temperature=0,
    timeout=15,
    max_retries=2,
)

fast_override = getattr(settings, "fast_model_name", None) or os.getenv("FAST_MODEL")
if fast_override:
    try:
        fast_model = build_chat_model(fast_override, timeout=20).with_fallbacks([fast_mistral, fast_gemini])
        print(f"[models] Custom fast model configured: {fast_override}")
    except Exception as e:
        print(f"[models] Error configuring custom fast model {fast_override}: {e}. Using default.")
        fast_model = fast_mistral.with_fallbacks([fast_gemini])
else:
    fast_model = fast_mistral.with_fallbacks([fast_gemini])

# 2. High Reasoning with Top-to-Bottom Cascading Fallback:
# Primary is the reliable, high-quota free-tier model (gemini-flash-lite-latest).
# Followed by budget and stronger models, plus Codestral as cross-provider safety net.
GEMINI_MODELS = [
    "gemini-flash-lite-latest",  # Fast, highly reliable on free tier
    "gemini-3.5-flash-lite",     # Budget fallback
    "gemini-3.1-flash-lite",     # Stable fallback
    "gemini-3.5-flash",          # Higher reasoning fallback
    "gemini-3.8-flash",          # Highest reasoning fallback
    "gemini-flash-latest",       # General flash fallback
]

gemini_instances = [
    ChatGoogleGenerativeAI(
        model=m_name,
        api_key=settings.gemini_api_key.get_secret_value(),
        timeout=120,
        max_retries=1,
    )
    for m_name in GEMINI_MODELS
]

# Codestral as final cross-provider fallback
mistral_fallback = ChatMistralAI(
    model="codestral-latest",
    api_key=settings.mistral_api_key.get_secret_value(),
    temperature=0,
    timeout=90,
    max_retries=1,
)

# Primary model backed by full cascade including cross-provider Codestral
gemini_primary = gemini_instances[0]   # gemini-flash-lite-latest
gemini_lite = gemini_instances[1]      # gemini-3.5-flash-lite (for workers)

default_coder_fallbacks = gemini_instances[1:] + [mistral_fallback]

# Check for custom coder model override (e.g. CODER_MODEL=claude-3-7-sonnet or gpt-4o)
coder_override = getattr(settings, "coder_model", None) or os.getenv("CODER_MODEL")
if coder_override:
    try:
        custom_coder = build_chat_model(coder_override, timeout=120)
        reasoning_model = custom_coder.with_fallbacks([gemini_primary] + default_coder_fallbacks)
        print(f"[models] Custom primary coder model active: {coder_override}")
    except Exception as e:
        print(f"[models] Failed to load custom coder {coder_override}: {e}. Falling back to default cascade.")
        reasoning_model = gemini_primary.with_fallbacks(default_coder_fallbacks)
else:
    reasoning_model = gemini_primary.with_fallbacks(default_coder_fallbacks)

# Vision review: checks for custom override (e.g. CRITIC_MODEL=claude-3-5-sonnet or gpt-4o)
critic_override = getattr(settings, "critic_model", None) or os.getenv("CRITIC_MODEL")
if critic_override:
    try:
        custom_critic = build_chat_model(critic_override, timeout=90)
        critic_vision_model = custom_critic.with_fallbacks(gemini_instances[3:] + gemini_instances[:3])
        print(f"[models] Custom critic vision model active: {critic_override}")
    except Exception as e:
        print(f"[models] Failed to load custom critic {critic_override}: {e}. Falling back to default cascade.")
        critic_vision_model = gemini_instances[3].with_fallbacks(gemini_instances[4:] + gemini_instances[:3])
else:
    critic_vision_model = gemini_instances[3].with_fallbacks(gemini_instances[4:] + gemini_instances[:3])

# 3. Tool-Calling Workers (Document Analysis & Specialist Tasks)
worker_mistral = ChatMistralAI(
    model="codestral-latest",
    api_key=settings.mistral_api_key.get_secret_value(),
    temperature=0,
    timeout=25,
    max_retries=1,
)
worker_model = gemini_lite.with_fallbacks(gemini_instances[2:] + [worker_mistral])

from openai import AsyncOpenAI
from groq import AsyncGroq

embedding_model = GoogleGenerativeAIEmbeddings(
    model="gemini-embedding-001",
    api_key=settings.gemini_api_key.get_secret_value(),
    output_dimensionality=768
)

# 4. Audio Transcription Models (OpenAI Whisper with Groq Fallback)
openai_client = AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value())
groq_client = AsyncGroq(api_key=settings.groq_api_key.get_secret_value())

async def transcribe_audio_whisper(filename: str, audio_bytes: bytes, content_type: str = "audio/webm") -> str:
    """
    Transcribes audio using OpenAI Whisper (whisper-1), with fallback to Groq Whisper (whisper-large-v3).
    """
    try:
        transcription = await openai_client.audio.transcriptions.create(
            model="whisper-1",
            file=(filename, audio_bytes, content_type),
        )
        return transcription.text.strip()
    except Exception as openai_err:
        print(f"[Whisper] OpenAI transcription error: {openai_err}. Attempting Groq fallback...")
        try:
            transcription = await groq_client.audio.transcriptions.create(
                model="whisper-large-v3",
                file=(filename, audio_bytes),
            )
            return transcription.text.strip()
        except Exception as groq_err:
            print(f"[Whisper] Groq fallback error: {groq_err}")
            raise openai_err
