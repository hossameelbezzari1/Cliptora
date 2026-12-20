from __future__ import annotations

import json
import re

from html.parser import HTMLParser
from urllib.parse import urlsplit


class TelegraphContent:

    MAX_BYTES = 65536

    MAX_DEPTH = 30

    MAX_NODES = 5000

    TAGS = frozenset({

        "a",
        "aside",
        "b",
        "blockquote",
        "br",
        "code",
        "em",
        "figcaption",
        "figure",
        "h3",
        "h4",
        "hr",
        "i",
        "iframe",
        "img",
        "li",
        "ol",
        "p",
        "pre",
        "s",
        "strong",
        "u",
        "ul",
        "video",

    })

    VOID_TAGS = {
        "br",
        "hr",
        "img",
    }

    @staticmethod
    def safe_url(value):

        value = str(
            value or ""
        ).strip()

        if len(value) > 2048:

            raise ValueError("URL is too long")

        parsed = urlsplit(value)

        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or any(ord(c) < 32 for c in value)
        ):

            raise ValueError(
                "Only public HTTP or HTTPS links are supported"
            )

        hostname = parsed.hostname.lower()

        if (
            hostname == "localhost"
            or hostname.endswith(".local")
            or hostname.endswith(".localhost")
        ):

            raise ValueError(
                "Local URLs are not supported"
            )

        import ipaddress

        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            address = None

        if address is not None and not address.is_global:

            raise ValueError(
                "Private network URLs are not supported"
            )

        return value

    @classmethod
    def sanitize(cls, content):

        if not isinstance(content, list):

            raise ValueError(
                "Telegraph content must be an array"
            )

        counter = [0]

        def visit(node, depth):

            counter[0] += 1

            if counter[0] > cls.MAX_NODES:

                raise ValueError(
                    "Too many content nodes"
                )

            if depth > cls.MAX_DEPTH:

                raise ValueError(
                    "Content nesting is too deep"
                )

            if isinstance(node, str):

                return node

            if not isinstance(node, dict):

                raise ValueError(
                    "Invalid Telegraph content node"
                )

            tag = str(
                node.get("tag") or ""
            ).lower()

            if tag not in cls.TAGS:

                raise ValueError(
                    f"Unsupported Telegraph tag: {tag}"
                )

            result = {
                "tag": tag,
            }

            attrs = node.get("attrs") or {}

            if not isinstance(attrs, dict):

                raise ValueError(
                    "Invalid content attributes"
                )

            clean = {}

            if tag == "a" and attrs.get("href"):

                clean["href"] = cls.safe_url(
                    attrs["href"]
                )

            if tag in (
                "img",
                "video",
                "iframe",
            ) and attrs.get("src"):

                clean["src"] = cls.safe_url(
                    attrs["src"]
                )

            if clean:

                result["attrs"] = clean

            children = node.get(
                "children",
                [],
            )

            if not isinstance(children, list):

                raise ValueError(
                    "Content children must be an array"
                )

            if children and tag not in cls.VOID_TAGS:

                result["children"] = [

                    visit(
                        child,
                        depth + 1,
                    )

                    for child in children

                ]

            return result

        result = [

            visit(node, 0)

            for node in content

        ]

        if not result:

            raise ValueError(
                "Page content cannot be empty"
            )

        encoded = json.dumps(

            result,

            ensure_ascii=False,

            allow_nan=False,

            separators=(",", ":"),

        ).encode("utf-8")

        if len(encoded) > cls.MAX_BYTES:

            raise ValueError(
                "Telegraph content exceeds 64 KB"
            )

        return result

    @classmethod
    def from_text(cls, text):

        text = str(
            text or ""
        ).strip()

        if not text:

            raise ValueError(
                "Page content cannot be empty"
            )

        paragraphs = re.split(
            r"\n\s*\n",
            text,
        )

        nodes = []

        for paragraph in paragraphs:

            lines = paragraph.splitlines()

            children = []

            for index, line in enumerate(lines):

                if index:

                    children.append({
                        "tag": "br",
                    })

                children.append(line)

            nodes.append({

                "tag": "p",

                "children": children,

            })

        return cls.sanitize(nodes)

    @classmethod
    def from_html(cls, html):

        parser = TelegraphHTMLParser()

        parser.feed(
            str(html or "")
        )

        parser.close()

        return cls.sanitize(
            parser.root
        )

    @classmethod
    def build(cls, mode, value):

        if mode == "text":

            return cls.from_text(value)

        if mode == "html":

            return cls.from_html(value)

        if mode == "json":

            if isinstance(value, str):

                value = json.loads(value)

            return cls.sanitize(value)

        raise ValueError(
            "Unsupported Telegraph content format"
        )


class TelegraphHTMLParser(HTMLParser):

    BLOCKED = {
        "script",
        "style",
        "object",
        "embed",
        "form",
        "template",
        "noscript",
    }

    MAPPED = {

        "h1": "h3",

        "h2": "h3",

        "h5": "h4",

        "h6": "h4",

        "div": "p",

    }

    def __init__(self):

        super().__init__(
            convert_charrefs=True
        )

        self.root = []

        self.stack = []

        self.blocked = []

    def target(self):

        if self.stack:

            return self.stack[-1][1]

        return self.root

    def handle_starttag(self, tag, attrs):

        if self.blocked:

            if tag in self.BLOCKED:
                self.blocked.append(tag)

            return

        if tag in self.BLOCKED:

            self.blocked.append(tag)

            return

        mapped = self.MAPPED.get(
            tag,
            tag,
        )

        if mapped not in TelegraphContent.TAGS:

            return

        node = {
            "tag": mapped,
        }

        clean = {}

        for key, value in attrs:

            if key in ("href", "src") and value:

                clean[key] = value

        if clean:

            node["attrs"] = clean

        self.target().append(node)

        if mapped not in TelegraphContent.VOID_TAGS:

            node["children"] = []

            self.stack.append(
                (tag, node["children"])
            )

    def handle_endtag(self, tag):

        if self.blocked:

            if self.blocked[-1] == tag:

                self.blocked.pop()

            return

        for index in range(
            len(self.stack) - 1,
            -1,
            -1,
        ):

            if self.stack[index][0] == tag:

                del self.stack[index:]

                break

    def handle_startendtag(self, tag, attrs):

        self.handle_starttag(tag, attrs)

        self.handle_endtag(tag)

    def handle_data(self, data):

        if self.blocked:

            return

        if data:

            self.target().append(data)