import json
import subprocess
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# The installed app has no console, so every console child would open its own window.
NO_WINDOW: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Settings(BaseSettings):
    """Application settings."""

    # Server configuration
    host: str = "127.0.0.1"
    port: int = 10875
    log_level: str = "info"
    api_key: str | None = None

    # MCP Transport configuration
    mcp_transport: str = "stdio"
    mcp_host: str = "127.0.0.1"
    mcp_port: int = 10875

    # HandBrake configuration
    hbb_path: str = "HandBrakeCLI"
    # winget's per-user links dir for the current user (not the author's profile)
    winget_hbb_path: str = str(
        Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / "HandBrakeCLI.exe"
    )
    default_preset: str = "Fast 1080p30"

    # ffmpeg (optional, for ffmpeg_ops). ffprobe is looked up next to it.
    ffmpeg_path: str = "ffmpeg"

    # Watch folder configuration.
    # List fields are NoDecode: pydantic-settings would otherwise JSON-decode the
    # env value before any validator runs, and the .mcpb passes comma strings and
    # "" (empty user_config), which crashed Settings() at import.
    watch_folders: Annotated[list[Path], NoDecode] = Field(default_factory=list)
    processed_folder: Path | None = None
    delete_original_after_processing: bool = False
    file_patterns: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["*.mp4", "*.mkv", "*.avi", "*.mov", "*.m4v"]
    )

    # Notification configuration
    webhook_url: str | None = None
    webhook_events: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["job_started", "job_completed", "job_failed"]
    )
    email_notifications: bool = False
    email_recipients: Annotated[list[str], NoDecode] = Field(default_factory=list)
    email_sender: str | None = None

    # SMTP configuration for email notifications
    smtp_server: str | None = Field(None, description="SMTP server hostname")
    smtp_port: int | None = Field(587, description="SMTP server port")
    smtp_username: str | None = Field(None, description="SMTP username")
    smtp_password: str | None = Field(None, description="SMTP password")
    smtp_use_tls: bool = Field(True, description="Use TLS encryption for SMTP")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        env_prefix="",  # Allow environment variables without prefix
    )

    @field_validator("watch_folders", "file_patterns", "webhook_events", "email_recipients", mode="before")
    @classmethod
    def parse_list(cls, v):
        """Accept a JSON list, a comma-separated string, or "" (empty) from the environment."""
        if isinstance(v, str):
            s = v.strip()
            if s.startswith("["):
                return json.loads(s)
            return [item.strip() for item in s.split(",") if item.strip()]
        return v or []

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v):
        """Validate log level."""
        valid_levels = ["debug", "info", "warning", "error", "critical"]
        if v.lower() not in valid_levels:
            raise ValueError(f"Invalid log level. Must be one of: {', '.join(valid_levels)}")
        return v.lower()


def get_config() -> Settings:
    """Get application settings."""
    return Settings()


# Global settings instance
settings = get_config()
