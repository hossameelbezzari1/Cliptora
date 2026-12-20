"""Stable typed-port identifiers shared by validation and the editor."""

AGENT_PORTS = frozenset({"chat_model", "memory", "tool"})
BROWSER_PORTS = frozenset({
    "browser-session",
    "browser-tabs",
    "browser-commands",
    "browser-recovery",
})
BROWSER_PROVIDERS = frozenset({"browser.playwright", "browser.extension"})
