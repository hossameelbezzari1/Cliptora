"""Browser provider adapters."""

from .Extension import ExtensionProvider
from .Playwright import PlaywrightProvider
from .Selenium import SeleniumProvider

__all__ = ["ExtensionProvider", "PlaywrightProvider", "SeleniumProvider"]
