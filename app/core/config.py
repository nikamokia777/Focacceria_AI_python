"""All settings come from environment variables or the `.env` file (never from the code).

The names are the same as the Cloudflare Worker's secrets, so the old values can be copied over 1:1.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ── this app ─────────────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://focacceria:focacceria@localhost:5432/focacceria"
    # The address people and Telegram reach this app at, e.g. https://focacceria.example.ge
    # (fix 3: the Telegram webhook always points here, never at whoever opened the setup link)
    PUBLIC_URL: str = ""
    # True when the site runs on plain http (local tests): the login cookie then has no "Secure" flag
    INSECURE_COOKIES: bool = False
    RUN_JOBS: bool = True  # the 15-minute / hourly timers (off in tests)
    TZ_OFFSET: str = ""  # hours from UTC used for "today" (Tbilisi = 4); empty = 4

    # ── Telegram ─────────────────────────────────────────────────────────────
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_WEBHOOK_SECRET: str = ""
    # fix 5: the CEO is set here; „/start“ no longer makes the first person who writes the CEO
    CEO_CHAT_ID: str = ""
    # the one staff group the bot works in, and where Storage alarms go (/chatid in the group shows its number)
    GROUP_CHAT_ID: str = ""
    # people who may also write to the bot privately: their Telegram IDs, separated by commas (the CEO always may)
    TELEGRAM_STAFF_IDS: str = ""
    BOT_LANG: str = ""

    # ── outside services ─────────────────────────────────────────────────────
    GEMINI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    AI_ENABLED: bool = False  # the management assistant: false = no icon, no routes, nothing else changes
    AI_MODEL_FAST: str = "claude-haiku-5-5"  # chooses who answers, and writes simple answers
    AI_MODEL_SMART: str = "gemini-4-hydrogen"  # money, taxes, law, prices
    AI_MODEL_EMBED: str = "gemini-embedding-2"  # turns texts into vectors for the search by meaning
    AI_MODEL_VOICE: str = "gemini-transcribe-1"  # a voice message → text
    AI_MODEL_VOICE_BACKUP: str = "gemini-3.5-transcribe"  # when the first one doesn't answer
    AI_MODEL_READ: str = "claude-opus-5-5"  # reads an attached photo or PDF: waybills, invoices, receipts, dishes, shelves
    AI_MODEL_READ_BACKUP: str = "claude-sonnet-5-6"  # when the first one doesn't answer
    AI_DAILY_BUDGET_USD: float = 5  # at 80% the CEO sees a note, at 100% the models stop until tomorrow
    AI_MODEL_PHOTO: str = "gemini-3.5-flash-lite"  # reads the waybill number from a photo
    RSGE_SERVICE_USER: str = ""
    RSGE_SERVICE_PASSWORD: str = ""
    # rs.ge refuses addresses outside Georgia: a Georgian proxy (e.g. socks5://172.18.0.1:18080) for rs.ge requests only
    RSGE_PROXY: str = ""
    COMPANY_TIN: str = ""
    SYRVE_URL: str = ""
    SYRVE_LOGIN: str = ""
    SYRVE_PASSWORD: str = ""
    SYRVE_DEPARTMENT_ID: str = ""
    BOG_CLIENT_ID: str = ""
    BOG_CLIENT_SECRET: str = ""
    BOG_API_URL: str = ""
    BOG_TOKEN_URL: str = ""
    TBC_CLIENT_ID: str = ""
    TBC_CLIENT_SECRET: str = ""
    TBC_API_URL: str = ""
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""

    # ── only for the one-time copy of the live data (python -m app.tools.import_kv); remove after ──
    CF_ACCOUNT_ID: str = ""
    CF_KV_NAMESPACE_ID: str = ""
    CF_API_TOKEN: str = ""  # a Cloudflare token with only "Workers KV Storage: Read"


@lru_cache
def get_settings() -> Settings:
    return Settings()
