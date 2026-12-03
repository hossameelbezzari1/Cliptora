"""Backend-owned declarative account selectors for the generic Browser Agent."""
from __future__ import annotations

from copy import deepcopy
from typing import Any
from urllib.parse import urlsplit


PROFILES: dict[str, dict[str, Any]] = {
    "youtube": {
        "home_url": "https://www.youtube.com/",
        "switch_url": "https://www.youtube.com/account",
        "current": {
            "signed_out_selector": 'a[href*="accounts.google.com/ServiceLogin"], ytd-button-renderer a[href*="ServiceLogin"]',
            "fields": {
                "account_id": {"selector": 'meta[itemprop="channelId"]', "attribute": "content"},
                "channel_id": {"selector": 'meta[itemprop="channelId"]', "attribute": "content"},
                "account_name": {"selector": "#avatar-btn img, button#avatar-btn img", "attribute": "alt"},
                "avatar_url": {"selector": "#avatar-btn img, button#avatar-btn img", "attribute": "src"},
            },
        },
        "discovery": {
            "item_selector": 'a[href*="/channel/"]', "limit": 100,
            "fields": {
                "account_id": {"attribute": "href"},
                "channel_id": {"attribute": "href"},
                "account_name": {"text": True},
                "channel_name": {"text": True},
                "avatar_url": {"selector": "img", "attribute": "src"},
            },
        },
        "switch": {
            "item_selector": 'a[href*="/channel/"]',
            "identity": {"attribute": "href"},
            "match_mode": "contains",
        },
    },
    "tiktok": {
        "home_url": "https://www.tiktok.com/",
        "switch_url": "https://www.tiktok.com/",
        "current": {
            "signed_out_selector": '[data-e2e="top-login-button"]',
            "fields": {
                "account_id": {"selector": 'a[href^="/@"]', "attribute": "href"},
                "username": {"selector": 'a[href^="/@"]', "attribute": "href"},
                "account_name": {"selector": 'a[href^="/@"]', "text": True},
                "avatar_url": {"selector": 'a[href^="/@"] img', "attribute": "src"},
            },
        },
        "discovery": {"item_selector": 'a[href^="/@"]', "limit": 20,
                      "fields": {"account_id": {"attribute": "href"},
                                 "username": {"attribute": "href"},
                                 "account_name": {"text": True},
                                 "avatar_url": {"selector": "img", "attribute": "src"}}},
        "switch": None,
    },
    "instagram": {
        "home_url": "https://www.instagram.com/",
        "switch_url": "https://www.instagram.com/accounts/login/",
        "current": {
            "signed_out_selector": 'input[name="username"]',
            "fields": {
                "account_id": {"selector": 'a[href^="/"][role="link"]', "attribute": "href"},
                "username": {"selector": 'a[href^="/"][role="link"]', "attribute": "href"},
                "account_name": {"selector": 'a[href^="/"][role="link"]', "text": True},
                "avatar_url": {"selector": 'header img, nav img', "attribute": "src"},
            },
        },
        "discovery": {"item_selector": 'a[href^="/"][role="link"]', "limit": 30,
                      "fields": {"account_id": {"attribute": "href"},
                                 "username": {"attribute": "href"},
                                 "account_name": {"text": True},
                                 "avatar_url": {"selector": "img", "attribute": "src"}}},
        "switch": None,
    },
    "facebook": {
        "home_url": "https://www.facebook.com/",
        "switch_url": "https://www.facebook.com/",
        "current": {
            "signed_out_selector": 'input[name="email"]',
            "fields": {
                "account_id": {"selector": 'a[aria-label][href*="facebook.com"]', "attribute": "href"},
                "account_name": {"selector": 'a[aria-label][href*="facebook.com"]', "attribute": "aria-label"},
                "avatar_url": {"selector": 'a[aria-label][href*="facebook.com"] img', "attribute": "src"},
            },
        },
        "discovery": {"item_selector": 'a[role="link"][href*="facebook.com"]', "limit": 50,
                      "fields": {"account_id": {"attribute": "href"},
                                 "account_name": {"attribute": "aria-label"},
                                 "avatar_url": {"selector": "img", "attribute": "src"}}},
        "switch": None,
    },
}


def account_profile(provider: str) -> dict[str, Any]:
    profile = PROFILES.get(str(provider).casefold())
    if profile is None:
        raise ValueError(f"No Browser Agent account profile is configured for {provider}")
    return deepcopy(profile)


def normalize_identity(provider: str, value: str) -> str:
    text = str(value or "").strip()
    try:
        parsed = urlsplit(text)
        path = parsed.path if parsed.scheme and parsed.netloc else text
    except ValueError:
        path = text
    if provider == "youtube" and "/channel/" in text:
        return path.split("/channel/", 1)[1].split("/", 1)[0]
    if provider == "tiktok" and "/@" in path:
        return path.split("/@", 1)[1].split("/", 1)[0]
    if provider == "instagram" and path.startswith("/"):
        candidate = path.strip("/").split("/", 1)[0]
        if candidate and candidate not in {
            "accounts", "about", "api", "blog", "challenge", "developer", "direct",
            "explore", "forgot_password", "legal", "lite", "oauth", "popular",
            "press", "privacy", "reels", "stories", "terms", "web",
        }:
            return candidate
        return ""
    if provider == "facebook":
        host = parsed.hostname.casefold() if parsed.scheme and parsed.hostname else ""
        if host and not (host == "facebook.com" or host.endswith(".facebook.com")):
            return ""
        if host in {"l.facebook.com", "lm.facebook.com"}:
            return ""
        if path.rstrip("/") == "/profile.php":
            from urllib.parse import parse_qs
            candidate = (parse_qs(parsed.query).get("id") or [""])[0]
            return candidate if candidate.isdigit() else ""
        candidate = path.strip("/").split("/", 1)[0]
        if candidate and candidate not in {
            "ad_campaign", "events", "friends", "gaming", "groups", "help", "marketplace",
            "l.php", "messages", "onthisday", "pages", "reel", "saved", "settings", "watch",
        }:
            return candidate
        return ""
    return text
