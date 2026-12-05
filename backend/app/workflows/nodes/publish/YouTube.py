"""CLIPTORA YouTube workflow nodes using an encrypted browser credential.

No Google API key or OAuth refresh token is required. This module uses the
existing BrowserSessionService (Selenium) and CredentialService.

Each node performs ONE explicitly selected operation; it never loops over
accounts or auto-generates engagement. YouTube can change its UI, so action
selectors are intentionally checked and failures are reported rather than
silently claiming success.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote_plus, urlparse

from sqlalchemy import select

from app.core.Database import SessionLocal
from app.models import Credential, MediaAsset
from app.services.BrowserSessionService import browser_sessions
from app.services.CredentialService import CredentialService
from app.workflows.engine.InputResolver import resolve_input_path
from app.workflows.engine.Node import Node
from app.workflows.nodes.browser.BrowserBridgeNodeBase import (
    ACCOUNT_FIELD,
    CONNECTION_METHOD,
    clean_parameters,
    dispatch_bridge_operation,
)


_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_COMMENT_SELECTORS = (
    "#comments ytd-comment-thread-renderer",
    "#comments ytd-comment-view-model",
    "#comments ytd-comment-renderer",
)


def _report(callback, stage: str, percent: int, message: str) -> None:
    if callable(callback):
        callback({"state": "running", "stage": stage, "progress": percent,
                  "message": message})


def _owner_project(workdir: Path) -> tuple[int, int]:
    try:
        parts = workdir.resolve().parts
        at = max(i for i, part in enumerate(parts) if part.lower() == "runs")
        owner_id, project_id = int(parts[at - 2]), int(parts[at - 1])
        if owner_id > 0 and project_id > 0:
            return owner_id, project_id
    except (ValueError, TypeError, IndexError):
        pass
    raise ValueError("YouTube requires a CLIPTORA project workflow run")


def _video_id(value: Any) -> str:
    """Accept a YouTube video ID or YouTube watch/shorts/live URL only."""
    raw = str(value or "").strip()
    if _VIDEO_ID.fullmatch(raw):
        return raw
    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    if host not in {"youtu.be", "www.youtu.be", "youtube.com",
                    "www.youtube.com", "m.youtube.com", "music.youtube.com"}:
        raise ValueError("Supply a YouTube video ID or youtube.com/youtu.be URL")
    if host.endswith("youtu.be"):
        video_id = parsed.path.strip("/").split("/")[0]
    elif parsed.path.rstrip("/") == "/watch":
        video_id = parse_qs(parsed.query).get("v", [""])[0]
    else:
        match = re.fullmatch(r"/(?:shorts|live|embed)/([A-Za-z0-9_-]{11})/?", parsed.path)
        video_id = match.group(1) if match else ""
    if not _VIDEO_ID.fullmatch(video_id):
        raise ValueError("Invalid YouTube video ID")
    return video_id


def _required_text(settings: dict, key: str, maximum: int = 10000) -> str:
    value = str(settings.get(key) or "").strip()
    if not value:
        raise ValueError(f"YouTube setting '{key}' is required")
    if len(value) > maximum:
        raise ValueError(f"YouTube setting '{key}' must be <= {maximum} characters")
    return value


def _upstream_string(outputs, raw: str) -> str:
    """Resolve an explicit upstream field path; plain text remains plain text."""
    raw = raw.strip()
    if not raw:
        return raw
    try:
        selected = resolve_input_path(outputs, raw)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return raw
    return selected.strip() if isinstance(selected, str) and selected.strip() else raw


def _integer(settings: dict, key: str, default: int, low: int, high: int) -> int:
    value = settings.get(key, default)
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"YouTube setting '{key}' must be an integer {low}..{high}")
    return value


def _first(driver, candidates, *, timeout: int = 20, clickable: bool = False,
           root=None, required: bool = True):
    """Try multiple selectors with a SHARED deadline, not timeout per selector."""
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait

    scope = root or driver

    def check(_driver):
        for selector in candidates:
            for item in scope.find_elements(By.CSS_SELECTOR, selector):
                try:
                    if not item.is_displayed():
                        continue
                    if clickable and not item.is_enabled():
                        continue
                    return item
                except Exception:
                    continue
        return False

    try:
        return WebDriverWait(driver, timeout, poll_frequency=0.35).until(check)
    except Exception as exc:
        if not required:
            return None
        raise RuntimeError("YouTube control not found: " + ", ".join(candidates)) from exc


def _click(driver, element) -> None:
    try:
        element.click()
    except Exception:
        driver.execute_script("arguments[0].click()", element)


def _fill(driver, element, text: str) -> None:
    from selenium.webdriver.common.keys import Keys
    _click(driver, element)
    element.send_keys(Keys.CONTROL, "a")
    element.send_keys(text)


def _open_watch(driver, video_id: str) -> None:
    driver.get(f"https://www.youtube.com/watch?v={video_id}&hl=en")
    _first(driver, ["ytd-watch-flexy", "#movie_player"], timeout=30)


def _load_comments(driver, *, timeout: int = 25) -> None:
    """Trigger lazy comments and distinguish inaccessible comments from empty pages."""
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait

    driver.execute_script("window.scrollTo(0, Math.max(600, document.body.scrollHeight * .35))")
    comments = _first(driver, ["#comments"], timeout=timeout)
    driver.execute_script("arguments[0].scrollIntoView({block:'center'})", comments)

    def loaded(_driver):
        return any(driver.find_elements(By.CSS_SELECTOR, css) for css in _COMMENT_SELECTORS) or bool(
            driver.find_elements(By.CSS_SELECTOR,
                                 "#comments ytd-message-renderer, #comments #message"))

    try:
        WebDriverWait(driver, timeout, poll_frequency=0.5).until(loaded)
    except Exception as exc:
        raise RuntimeError(
            "YouTube comments did not load (comments may be disabled, hidden or consent/login is required)"
        ) from exc


# A single DOM read is substantially faster than one Selenium command per field.
# Prefer original DOM comment IDs where YouTube exposes them; never fabricate IDs.
_COMMENTS_JS = r"""
const limit = arguments[0];
const nodes = [...document.querySelectorAll(
  '#comments ytd-comment-thread-renderer, #comments ytd-comment-view-model, #comments ytd-comment-renderer'
)];
const result = [];
for (const node of nodes) {
  if (node.matches('ytd-comment-renderer') && node.closest('ytd-comment-thread-renderer')) continue;
  if (node.matches('ytd-comment-view-model') && node.closest('ytd-comment-thread-renderer')) continue;
  const element = node.matches('ytd-comment-thread-renderer')
    ? (node.querySelector('ytd-comment-view-model, ytd-comment-renderer') || node) : node;
  const one = (css) => element.querySelector(css);
  const value = (css) => one(css)?.textContent?.trim() || '';
  const link = element.querySelector('a[href*="lc="],a[href*="lc%3D"]');
  let commentId = element.getAttribute('data-comment-id') || element.getAttribute('comment-id') || '';
  if (!commentId && link) {
    try { commentId = new URL(link.href, location.href).searchParams.get('lc') || ''; }
    catch (_) {}
  }
  const author = value('#author-text, #author-text span, a#author-text, #author-text yt-formatted-string');
  const content = value('#content-text, yt-attributed-string#content-text, #content');
  if (!content) continue;
  const likes = value('#vote-count-middle, #vote-count-left, #like-count');
  const replyText = value('#replies #more-replies, #replies #expander, #reply-button-end');
  result.push({index: result.length + 1, comment_id: commentId, author, text: content,
               likes_text: likes, replies_text: replyText,
               url: commentId ? 'https://www.youtube.com/watch?v=' +
                   new URLSearchParams(location.search).get('v') + '&lc=' + encodeURIComponent(commentId) : ''});
  if (result.length >= limit) break;
}
return result;
"""


def _comments(driver, count: int) -> list[dict[str, Any]]:
    return driver.execute_script(_COMMENTS_JS, count) or []


def _load_more(driver, root_selector: str) -> bool:
    """Bounded scrolling. Caller controls number of attempts."""
    from selenium.webdriver.common.by import By
    nodes = driver.find_elements(By.CSS_SELECTOR, root_selector)
    if nodes:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'})", nodes[-1])
    else:
        driver.execute_script("window.scrollBy(0, 900)")
    # One WebDriver round trip allows the page to schedule observer callbacks.
    driver.execute_script("return document.readyState")
    return bool(nodes)


def get_comments(driver, *, video_id: str, limit: int, progress=None) -> dict[str, Any]:
    _report(progress, "youtube_comments", 10, "Opening video")
    _open_watch(driver, video_id)
    _load_comments(driver)
    _report(progress, "youtube_comments", 50, "Reading comments")
    found: list[dict[str, Any]] = []
    stagnant = 0
    for _ in range(min(12, max(2, (limit + 9) // 10))):
        current = _comments(driver, limit)
        if len(current) >= limit:
            found = current
            break
        stagnant = stagnant + 1 if len(current) == len(found) else 0
        found = current
        if stagnant >= 3:
            break
        _load_more(driver, "#comments ytd-comment-thread-renderer")
        # Wait briefly for comments to append, without a fixed sleep.
        from selenium.webdriver.support.ui import WebDriverWait
        try:
            WebDriverWait(driver, 3, poll_frequency=0.3).until(
                lambda d: len(_comments(d, limit)) > len(found))
        except Exception:
            pass
    found = _comments(driver, limit) or found
    _report(progress, "youtube_comments", 100, "Comments collected")
    return {"status": "ok", "video_id": video_id, "count": len(found), "comments": found}


def _target_comment(driver, *, comment_id: str, comment_index: int, timeout: int):
    """Find a particular comment; index is explicit 1-based fallback when IDs are hidden."""
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait

    if not comment_id and comment_index < 1:
        raise ValueError("Set comment_id (recommended) or comment_index (1-based)")

    def select(_driver):
        nodes = driver.find_elements(By.CSS_SELECTOR, ", ".join(_COMMENT_SELECTORS))
        roots = []
        for node in nodes:
            if node.tag_name == "ytd-comment-renderer" and driver.execute_script(
                "return !!arguments[0].closest('ytd-comment-thread-renderer')", node
            ):
                continue
            if node.tag_name == "ytd-comment-view-model" and driver.execute_script(
                "return !!arguments[0].closest('ytd-comment-thread-renderer')", node
            ):
                continue
            roots.append(node)
        if comment_id:
            for root in roots:
                matches = driver.execute_script("""
                  const root=arguments[0], id=arguments[1];
                  if (root.getAttribute('data-comment-id') === id || root.getAttribute('comment-id') === id) return true;
                  const nested = root.querySelector('[data-comment-id],[comment-id]');
                  if (nested && (nested.getAttribute('data-comment-id') === id ||
                                 nested.getAttribute('comment-id') === id)) return true;
                  return [...root.querySelectorAll('a[href*="lc="]')].some(a => {
                    try { return new URL(a.href, location.href).searchParams.get('lc') === id }
                    catch (_) { return false }
                  });
                """, root, comment_id)
                if matches:
                    return root
        elif len(roots) >= comment_index:
            return roots[comment_index - 1]
        _load_more(driver, "#comments ytd-comment-thread-renderer")
        return False

    try:
        return WebDriverWait(driver, timeout, poll_frequency=0.6).until(select)
    except Exception as exc:
        raise RuntimeError("Target YouTube comment was not found in loaded comments") from exc


def _comment_entry(driver, root=None, *, timeout: int = 15):
    """Resolve YouTube's old/new contenteditable comment editor."""
    return _first(driver, [
        "#contenteditable-root[contenteditable='true']",
        "[contenteditable='true'][role='textbox']",
        "div[contenteditable='true']",
    ], root=root, timeout=timeout, clickable=True)


def _submit_comment(driver, root, *, timeout: int = 15) -> None:
    button = _first(driver, [
        "#submit-button button", "#submit-button yt-button-shape button",
        "button[aria-label='Comment']", "button[aria-label='Reply']",
    ], root=root, timeout=timeout, clickable=True)
    _click(driver, button)


def create_comment(driver, *, video_id: str, text: str, progress=None) -> dict[str, Any]:
    _report(progress, "youtube_create_comment", 10, "Opening video comments")
    _open_watch(driver, video_id)
    _load_comments(driver)
    parent = _first(driver, ["ytd-comment-simplebox-renderer", "#simple-box"], timeout=15)
    placeholder = _first(driver, [
        "#placeholder-area", "#simplebox-placeholder", "#placeholder",
        "[contenteditable='true']",
    ], root=parent, timeout=15, clickable=True)
    _click(driver, placeholder)
    editor = _comment_entry(driver, root=parent)
    editor.send_keys(text)
    _report(progress, "youtube_create_comment", 75, "Submitting comment")
    _submit_comment(driver, parent)
    # A submitted comment may be pending review; do not claim it was published.
    _report(progress, "youtube_create_comment", 100, "Comment submitted")
    return {"status": "submitted", "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}", "text": text}


def reply_comment(driver, *, video_id: str, text: str,
                  comment_id: str, comment_index: int, progress=None) -> dict[str, Any]:
    _report(progress, "youtube_reply_comment", 10, "Opening video comments")
    _open_watch(driver, video_id)
    _load_comments(driver)
    root = _target_comment(driver, comment_id=comment_id,
                           comment_index=comment_index, timeout=35)
    reply = _first(driver, [
        "#reply-button button", "#reply-button yt-button-shape button",
        "button[aria-label='Reply']", "button[aria-label='Reply to comment']",
    ], root=root, timeout=15, clickable=True)
    _click(driver, reply)
    editor = _comment_entry(driver, root=root)
    editor.send_keys(text)
    _report(progress, "youtube_reply_comment", 75, "Submitting reply")
    _submit_comment(driver, root)
    _report(progress, "youtube_reply_comment", 100, "Reply submitted")
    return {"status": "submitted", "video_id": video_id, "comment_id": comment_id,
            "comment_index": comment_index, "text": text}


def react_comment(driver, *, video_id: str, comment_id: str,
                  comment_index: int, reaction: str, progress=None) -> dict[str, Any]:
    _report(progress, "youtube_react_comment", 10, "Opening video comments")
    _open_watch(driver, video_id)
    _load_comments(driver)
    root = _target_comment(driver, comment_id=comment_id,
                           comment_index=comment_index, timeout=35)
    positive = reaction in {"like", "unlike"}
    button = _first(driver, [
        "#like-button button" if positive else "#dislike-button button",
        "#like-button yt-button-shape button" if positive else "#dislike-button yt-button-shape button",
        "button[aria-label='Like']" if positive else "button[aria-label='Dislike']",
        "button[aria-label*='Like this comment']" if positive else "button[aria-label*='Dislike this comment']",
    ], root=root, timeout=15, clickable=True)
    current = driver.execute_script("""
      const btn=arguments[0];
      const wrapper=btn.closest('[aria-pressed]');
      const pressed=btn.getAttribute('aria-pressed') ?? wrapper?.getAttribute('aria-pressed');
      return pressed === 'true' ? true : pressed === 'false' ? false : null;
    """, button)
    should_be_pressed = reaction in {"like", "dislike"}
    # If state is observable, make it idempotent. Otherwise click once.
    if current is None and not should_be_pressed:
        raise RuntimeError("Cannot safely remove a reaction: YouTube did not expose its current state")
    clicked = current is None or current != should_be_pressed
    if clicked:
        _click(driver, button)
    _report(progress, "youtube_react_comment", 100, "Comment reaction applied")
    return {"status": "applied", "video_id": video_id, "comment_id": comment_id,
            "comment_index": comment_index, "reaction": reaction,
            "clicked": clicked, "previous_pressed": current}


def like_video(driver, *, video_id: str, reaction: str, progress=None) -> dict[str, Any]:
    _report(progress, "youtube_like_video", 10, "Opening video")
    _open_watch(driver, video_id)
    like = reaction == "like"
    button = _first(driver, [
        "#segmented-like-button button", "like-button-view-model button",
        "button[aria-label='like this video']", "button[aria-label='Like this video']",
    ], timeout=20, clickable=True)
    current = driver.execute_script("""
      const b=arguments[0], w=b.closest('[aria-pressed]');
      return b.getAttribute('aria-pressed') ?? w?.getAttribute('aria-pressed') ?? null;
    """, button)
    desired = "true" if like else "false"
    if current is None and not like:
        raise RuntimeError("Cannot safely remove video like: current state is not observable")
    clicked = current != desired
    if clicked:
        _click(driver, button)
    _report(progress, "youtube_like_video", 100, "Video reaction applied")
    return {"status": "applied", "video_id": video_id,
            "reaction": reaction, "clicked": clicked}


def get_video(driver, *, video_id: str, progress=None) -> dict[str, Any]:
    _report(progress, "youtube_get_video", 15, "Opening video")
    _open_watch(driver, video_id)
    from selenium.webdriver.support.ui import WebDriverWait
    try:
        WebDriverWait(driver, 15, poll_frequency=0.5).until(
            lambda d: d.execute_script(
                "return !!(window.ytInitialPlayerResponse?.videoDetails?.title || document.querySelector('meta[property=\"og:title\"]'))"))
    except Exception:
        pass
    data = driver.execute_script("""
      const d=window.ytInitialPlayerResponse?.videoDetails || {};
      const meta=(key)=>document.querySelector(`meta[property="${key}"]`)?.content || '';
      return {title:d.title || meta('og:title') || document.title,
              description:d.shortDescription || document.querySelector('meta[name="description"]')?.content || '',
              channel_id:d.channelId || '', channel_name:d.author || '',
              duration_seconds:Number(d.lengthSeconds || 0),
              view_count:Number(d.viewCount || 0),
              thumbnail_url:d.thumbnail?.thumbnails?.at(-1)?.url || meta('og:image') || ''};
    """) or {}
    _report(progress, "youtube_get_video", 100, "Video details collected")
    return {"status": "ok", "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}", **data}


def search_videos(driver, *, query: str, limit: int, progress=None) -> dict[str, Any]:
    _report(progress, "youtube_search", 10, "Searching YouTube")
    driver.get("https://www.youtube.com/results?search_query=" + quote_plus(query) + "&hl=en")
    _first(driver, ["ytd-search", "ytd-video-renderer", "#contents"], timeout=25)
    js = r"""
    const limit=arguments[0], seen=new Set(), videos=[];
    const nodes=[...document.querySelectorAll('ytd-video-renderer,ytd-grid-video-renderer,ytd-rich-item-renderer')];
    for (const el of nodes) {
      const a=el.querySelector('a#video-title[href*="watch"],a#video-title-link[href*="watch"],a[href*="/watch?v="]');
      if (!a) continue;
      let id='';
      try { id=new URL(a.href,location.href).searchParams.get('v') || ''; } catch (_) {}
      if (!/^[\w-]{11}$/.test(id) || seen.has(id)) continue;
      seen.add(id);
      const title=a.getAttribute('title') || a.textContent?.trim() ||
        el.querySelector('#video-title')?.textContent?.trim() || '';
      const channel=el.querySelector('ytd-channel-name,#channel-name')?.textContent?.trim() || '';
      const metadata=[...el.querySelectorAll('#metadata-line span')].map(n=>n.textContent.trim());
      videos.push({video_id:id, title, channel, url:'https://www.youtube.com/watch?v='+id,
                   metadata});
      if (videos.length>=limit) break;
    }
    return videos;
    """
    videos = []
    stagnant = 0
    for _ in range(min(12, max(2, (limit + 9) // 10))):
        current = driver.execute_script(js, limit) or []
        if len(current) >= limit:
            videos = current
            break
        stagnant = stagnant + 1 if len(videos) == len(current) else 0
        videos = current
        if stagnant >= 3:
            break
        _load_more(driver, "ytd-search ytd-video-renderer")
        from selenium.webdriver.support.ui import WebDriverWait
        try:
            WebDriverWait(driver, 3, poll_frequency=0.3).until(
                lambda d: len(d.execute_script(js, limit) or []) > len(videos))
        except Exception:
            pass
    videos = driver.execute_script(js, limit) or videos
    _report(progress, "youtube_search", 100, "Video search completed")
    return {"status": "ok", "query": query, "count": len(videos), "videos": videos}


def get_my_videos(driver, *, limit: int, progress=None) -> dict[str, Any]:
    _report(progress, "youtube_my_videos", 10, "Opening YouTube Studio")
    driver.get("https://studio.youtube.com/")
    _first(driver, ["ytcp-app", "ytcp-homepage", "ytcp-channel-dashboard"], timeout=35)
    content_link = _first(driver, [
        'a[href*="/videos"]',
        'a[href*="/content"]',
        'ytcp-ve[ve="CONTENT"] a',
        'a[aria-label="Content"]',
        '#menu-item-1',
    ], timeout=20, clickable=True)
    _click(driver, content_link)
    _first(driver, ["ytcp-video-row", "ytcp-video-list", "ytcp-videos-list"], timeout=30)
    _report(progress, "youtube_my_videos", 55, "Reading channel videos")
    js = r"""
    const limit=arguments[0], seen=new Set(), videos=[];
    const rows=[...document.querySelectorAll('ytcp-video-row')];
    for (const el of rows) {
      const anchors=[...el.querySelectorAll('a[href]')];
      let id='', url='';
      for (const a of anchors) {
        const href=a.href || '';
        const edit=href.match(/\/video\/([A-Za-z0-9_-]{11})(?:\/|$|\?)/);
        const watch=href.match(/[?&]v=([A-Za-z0-9_-]{11})/);
        if (edit || watch) {id=(edit || watch)[1];url='https://www.youtube.com/watch?v='+id;break;}
      }
      if (!id || seen.has(id)) continue;
      seen.add(id);
      const title=el.querySelector('#video-title,ytcp-video-list-cell-video #video-title')?.textContent?.trim() || '';
      const visibility=el.querySelector('ytcp-video-list-cell-visibility')?.textContent?.trim() || '';
      videos.push({video_id:id,title,url,visibility});
      if(videos.length>=limit) break;
    }
    return videos;
    """
    videos = []
    stagnant = 0
    for _ in range(min(12, max(2, (limit + 9) // 10))):
        current = driver.execute_script(js, limit) or []
        if len(current) >= limit:
            videos = current
            break
        stagnant = stagnant + 1 if len(current) == len(videos) else 0
        videos = current
        if stagnant >= 3:
            break
        _load_more(driver, "ytcp-video-row")
        from selenium.webdriver.support.ui import WebDriverWait
        try:
            WebDriverWait(driver, 2, poll_frequency=0.4).until(
                lambda d: len(d.execute_script(js, limit) or []) > len(videos))
        except Exception:
            pass
    videos = driver.execute_script(js, limit) or videos
    _report(progress, "youtube_my_videos", 100, "Channel videos collected")
    return {"status": "ok", "count": len(videos), "videos": videos}


def upload_video(driver, *, video: Path, title: str, description: str,
                 visibility: str, made_for_kids: bool, timeout: int,
                 tags: list[str] | None = None, upload_mode: str = "publish",
                 progress=None) -> dict[str, Any]:
    """Upload a CLIPTORA-owned file through YouTube Studio."""
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as expected

    _report(progress, "youtube_upload", 5, "Opening YouTube Studio")
    driver.get("https://studio.youtube.com/")
    create = _first(driver, [
        "ytcp-button#create-icon", "#create-icon", "[aria-label='Create']",
    ], timeout=45, clickable=True)
    _click(driver, create)
    upload = _first(driver, [
        "tp-yt-paper-item[test-id='upload-beta']",
        "ytcp-ve[ve='UPLOAD']",
        "[role='menuitem'][test-id='upload-beta']",
    ], timeout=25, clickable=True)
    _click(driver, upload)
    # File inputs are often hidden; presence, not visibility, matters here.
    from selenium.webdriver.support.ui import WebDriverWait
    file_input = WebDriverWait(driver, 25).until(
        lambda d: next(iter(d.find_elements(By.CSS_SELECTOR, "input[type='file']")), None))
    file_input.send_keys(str(video))
    _report(progress, "youtube_upload", 25, "Video selected")

    title_box = _first(driver, [
        "#title-textarea #textbox", "ytcp-social-suggestion-input #textbox",
    ], timeout=35, clickable=True)
    _fill(driver, title_box, title)
    if description:
        description_box = _first(driver, ["#description-textarea #textbox"], timeout=10, clickable=True)
        _fill(driver, description_box, description)
    audience = "VIDEO_MADE_FOR_KIDS_MFK" if made_for_kids else "VIDEO_MADE_FOR_KIDS_NOT_MFK"
    audience_button = _first(driver, [
        f"tp-yt-paper-radio-button[name='{audience}']",
        f"[name='{audience}']",
    ], timeout=20, clickable=True)
    _click(driver, audience_button)
    if tags:
        more = _first(driver, ["#toggle-button", "#show-more-button"], timeout=8, clickable=True, required=False)
        if more is not None:
            _click(driver, more)
        tag_input = _first(driver, ["ytcp-form-input-container#tags-container input", "#tags-container input", "ytcp-chip-bar input"], timeout=20, clickable=True)
        from selenium.webdriver.common.keys import Keys
        for tag in tags:
            tag_input.send_keys(tag)
            tag_input.send_keys(Keys.ENTER)
    if upload_mode == "draft":
        links = driver.find_elements(By.CSS_SELECTOR, "a[href*='youtu.be/'], a[href*='youtube.com/watch']")
        url = next((x.get_attribute("href") for x in links if x.get_attribute("href")), "")
        close = _first(driver, ["ytcp-uploads-dialog #close-button", "ytcp-uploads-dialog [aria-label='Close']"], timeout=30, clickable=True)
        _click(driver, close)
        WebDriverWait(driver, timeout).until(expected.invisibility_of_element_located((By.CSS_SELECTOR, "ytcp-uploads-dialog")))
        try:
            video_id = _video_id(url)
        except ValueError:
            video_id = ""
        _report(progress, "youtube_upload", 100, "Draft dialog closed; verify draft in Studio")
        return {"status": "draft_requested", "url": url, "youtube_video_id": video_id}
    _report(progress, "youtube_upload", 50, "Saving video details")
    for step in range(3):
        next_button = _first(driver, ["#next-button"], timeout=timeout, clickable=True)
        _click(driver, next_button)
    visibility_button = _first(driver, [
        f"tp-yt-paper-radio-button[name='{visibility.upper()}']",
        f"[name='{visibility.upper()}']",
    ], timeout=20, clickable=True)
    _click(driver, visibility_button)
    _report(progress, "youtube_upload", 75, "Waiting for YouTube processing")

    links = driver.find_elements(By.CSS_SELECTOR,
        "a[href*='youtu.be/'], a[href*='youtube.com/watch']")
    url = next((x.get_attribute("href") for x in links if x.get_attribute("href")), "")
    done = _first(driver, ["#done-button"], timeout=timeout, clickable=True)
    _click(driver, done)
    WebDriverWait(driver, timeout).until(
        expected.invisibility_of_element_located((By.CSS_SELECTOR, "ytcp-uploads-dialog")))
    try:
        video_id = _video_id(url)
    except ValueError:
        video_id = ""
    _report(progress, "youtube_upload", 100, "YouTube upload finished")
    return {"status": "uploaded", "url": url, "youtube_video_id": video_id}


# ---------------------------------------------------------------------------
# CLIPTORA node metadata and Inspector settings
# ---------------------------------------------------------------------------
_CREDENTIAL = {"type": "integer", "widget": "credential", "provider": "youtube",
               "title": "YouTube account"}
_TIMEOUT = {"type": "integer", "title": "Timeout (seconds)", "minimum": 60,
            "maximum": 7200, "default": 900, "group": "Advanced"}
_VISIBLE = {"type": "boolean", "title": "Show browser", "default": False,
            "group": "Advanced"}
_VIDEO = {"type": "string", "title": "Video ID, URL or upstream output path"}
_LIMIT = {"type": "integer", "title": "Maximum results", "minimum": 1,
          "maximum": 100, "default": 20}
_COMMENT_ID = {"type": "string", "title": "Comment ID or upstream output path",
               "optional": True}
_COMMENT_INDEX = {"type": "integer", "title": "Comment index (1-based fallback)",
                  "minimum": 0, "maximum": 1000, "default": 0, "optional": True}
_COMMENT_TEXT = {"type": "string", "title": "Comment text", "widget": "textarea",
                 "maxLength": 10000}


def _op(label: str, description: str, defaults: dict[str, Any],
        properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "label": label, "icon": "brand:youtube", "description": description,
        "credentials": ["youtube"],
        "settings": {"connection_method": "browser_bridge", "credential_id": None,
                     "account_id": "", "channel_id": "", **defaults,
                     "browser_visible": False, "timeout_seconds": 900},
        "input_types": ["json", "media"], "output_types": ["json"],
        "output_contract": {
            "type": "object", "required": ["status"],
            "properties": {"status": {"type": "string"}, **properties},
        },
    }


def _fields(specific: dict[str, Any]) -> dict[str, Any]:
    return {"connection_method": CONNECTION_METHOD, "credential_id": _CREDENTIAL,
            "account_id": ACCOUNT_FIELD,
            "channel_id": {"type": "string", "title": "YouTube Channel",
                           "widget": "browser_channel", "optional": True,
                           "group": "Connection"}, **specific,
            "browser_visible": _VISIBLE, "timeout_seconds": _TIMEOUT}


class YouTubeNode(Node):
    family = "youtube"
    group = "YouTube"
    icon = "brand:youtube"

    operations = {
        "publish.youtube_upload": _op(
            "YouTube · Upload Video", "Upload a project video through YouTube Studio.",
            {"video_path": "", "title": "CLIPTORA video", "description": "",
             "tags": "", "thumbnail_path": "", "category": "", "video_language": "",
             "made_for_kids": False, "age_restriction": False, "playlist": "",
             "visibility": "private", "upload_mode": "publish", "scheduled_date": "",
             "scheduled_time": "", "timezone": "UTC", "notify_subscribers": True,
             "comments_settings": "allow_all"},
            {"url": {"type": "string"}, "youtube_video_id": {"type": "string"},
             "media_id": {"type": "integer"}, "visibility": {"type": "string"},
              "upload_mode": {"type": "string"}, "tags": {"type": "array"}}),
        "publish.youtube_get_videos": _op(
            "YouTube · Get My Videos", "List videos on the connected channel.",
            {"limit": 20}, {"count": {"type": "integer"}, "videos": {"type": "array"}}),
        "publish.youtube_search": _op(
            "YouTube · Search Videos", "Search YouTube videos by keywords.",
            {"query": "", "limit": 20},
            {"query": {"type": "string"}, "count": {"type": "integer"},
             "videos": {"type": "array"}}),
        "publish.youtube_get_video": _op(
            "YouTube · Get Video", "Read video metadata by ID or URL.",
            {"video_id": ""}, {"video_id": {"type": "string"},
                                "url": {"type": "string"}, "title": {"type": "string"}}),
        "publish.youtube_update_video": _op(
            "YouTube · Update Video", "Update metadata for an owned video through Browser Bridge.",
            {"video_id": "", "title": "", "description": "", "tags": "", "category": "", "video_language": ""},
            {"video_id": {"type": "string"}, "updated": {"type": "boolean"}}),
        "publish.youtube_delete_video": _op(
            "YouTube · Delete Video", "Delete an owned video after explicit platform confirmation.",
            {"video_id": ""}, {"video_id": {"type": "string"}, "deleted": {"type": "boolean"}}),
        "publish.youtube_update_thumbnail": _op(
            "YouTube · Update Thumbnail", "Upload a project-owned thumbnail for an owned video.",
            {"video_id": "", "thumbnail_path": ""},
            {"video_id": {"type": "string"}, "updated": {"type": "boolean"}}),
        "publish.youtube_set_visibility": _op(
            "YouTube · Set Visibility", "Change video visibility through Browser Bridge.",
            {"video_id": "", "visibility": "private", "scheduled_date": "", "scheduled_time": "", "timezone": "UTC"},
            {"video_id": {"type": "string"}, "visibility": {"type": "string"}}),
        "publish.youtube_get_comments": _op(
            "YouTube · Get Comments", "List top-level video comments.",
            {"video_id": "", "limit": 20},
            {"video_id": {"type": "string"}, "count": {"type": "integer"},
             "comments": {"type": "array"}}),
        "publish.youtube_create_comment": _op(
            "YouTube · Create Comment", "Post a single comment to a video.",
            {"video_id": "", "text": ""},
            {"video_id": {"type": "string"}, "text": {"type": "string"}}),
        "publish.youtube_reply_comment": _op(
            "YouTube · Reply to Comment", "Reply once to a selected comment.",
            {"video_id": "", "comment_id": "", "comment_index": 0, "text": ""},
            {"video_id": {"type": "string"}, "comment_id": {"type": "string"},
             "text": {"type": "string"}}),
        "publish.youtube_update_comment": _op(
            "YouTube · Update Comment", "Update one comment owned by the connected account.",
            {"video_id": "", "comment_id": "", "comment_index": 0, "text": ""},
            {"video_id": {"type": "string"}, "comment_id": {"type": "string"}, "updated": {"type": "boolean"}}),
        "publish.youtube_delete_comment": _op(
            "YouTube · Delete Comment", "Delete one comment owned by the connected account.",
            {"video_id": "", "comment_id": "", "comment_index": 0},
            {"video_id": {"type": "string"}, "comment_id": {"type": "string"}, "deleted": {"type": "boolean"}}),
        "publish.youtube_moderate_comment": _op(
            "YouTube · Moderate Comment", "Apply a supported moderation action to one comment.",
            {"video_id": "", "comment_id": "", "comment_index": 0, "moderation_status": "hold"},
            {"video_id": {"type": "string"}, "comment_id": {"type": "string"}, "moderated": {"type": "boolean"}}),
        "publish.youtube_react_comment": _op(
            "YouTube · React to Comment", "Like, unlike, dislike or remove dislike.",
            {"video_id": "", "comment_id": "", "comment_index": 0, "reaction": "like"},
            {"video_id": {"type": "string"}, "reaction": {"type": "string"},
             "clicked": {"type": "boolean"}}),
        "publish.youtube_like_video": _op(
            "YouTube · Like Video", "Like or remove your like from a video.",
            {"video_id": "", "reaction": "like"},
            {"video_id": {"type": "string"}, "reaction": {"type": "string"},
             "clicked": {"type": "boolean"}}),
    }

    parameter_fields = {
        "publish.youtube_upload": _fields({
            "video_path": {"type": "string", "widget": "upstream", "accepts": ["media", "json"],
                           "title": "Video (project media)"},
            "title": {"type": "string", "title": "Title", "minLength": 1, "maxLength": 100},
            "description": {"type": "string", "widget": "textarea", "title": "Description",
                            "maxLength": 5000, "optional": True},
            "tags": {"type": "string", "title": "Tags (comma separated)", "widget": "textarea", "optional": True, "maxLength": 500},
            "thumbnail_path": {"type": "string", "title": "Thumbnail", "widget": "upstream", "accepts": ["media", "image"], "optional": True},
            "category": {"type": "string", "title": "Category", "optional": True},
            "video_language": {"type": "string", "title": "Video language", "optional": True},
            "age_restriction": {"type": "boolean", "title": "Age restriction", "default": False},
            "playlist": {"type": "string", "title": "Playlist", "optional": True},
            "upload_mode": {"type": "string", "title": "Upload mode", "enum": ["draft", "publish", "schedule"], "default": "publish"},
            "visibility": {"type": "string", "title": "Privacy",
                           "enum": ["private", "unlisted", "public"], "default": "private"},
            "made_for_kids": {"type": "boolean", "title": "Made for kids", "default": False},
            "scheduled_date": {"type": "string", "title": "Scheduled publication date", "optional": True},
            "scheduled_time": {"type": "string", "title": "Scheduled publication time", "optional": True},
            "timezone": {"type": "string", "title": "Timezone", "default": "UTC"},
            "notify_subscribers": {"type": "boolean", "title": "Notify subscribers", "default": True},
            "comments_settings": {"type": "string", "title": "Comments", "enum": ["allow_all", "hold_potentially_inappropriate", "hold_all", "disable"], "default": "allow_all"},
        }),
        "publish.youtube_get_videos": _fields({"limit": _LIMIT}),
        "publish.youtube_search": _fields({
            "query": {"type": "string", "title": "Search query", "minLength": 1},
            "limit": _LIMIT,
        }),
        "publish.youtube_get_video": _fields({"video_id": _VIDEO}),
        "publish.youtube_update_video": _fields({
            "video_id": _VIDEO, "title": {"type": "string", "maxLength": 100},
            "description": {"type": "string", "widget": "textarea", "maxLength": 5000},
            "tags": {"type": "string", "maxLength": 500}, "category": {"type": "string"},
            "video_language": {"type": "string"},
        }),
        "publish.youtube_delete_video": _fields({"video_id": _VIDEO}),
        "publish.youtube_update_thumbnail": _fields({
            "video_id": _VIDEO,
            "thumbnail_path": {"type": "string", "title": "Thumbnail", "widget": "upstream", "accepts": ["media", "image"]},
        }),
        "publish.youtube_set_visibility": _fields({
            "video_id": _VIDEO,
            "visibility": {"type": "string", "enum": ["private", "unlisted", "public"]},
            "scheduled_date": {"type": "string", "optional": True},
            "scheduled_time": {"type": "string", "optional": True},
            "timezone": {"type": "string", "default": "UTC"},
        }),
        "publish.youtube_get_comments": _fields({"video_id": _VIDEO, "limit": _LIMIT}),
        "publish.youtube_create_comment": _fields({"video_id": _VIDEO, "text": _COMMENT_TEXT}),
        "publish.youtube_reply_comment": _fields({
            "video_id": _VIDEO, "comment_id": _COMMENT_ID,
            "comment_index": _COMMENT_INDEX, "text": _COMMENT_TEXT,
        }),
        "publish.youtube_update_comment": _fields({
            "video_id": _VIDEO, "comment_id": _COMMENT_ID,
            "comment_index": _COMMENT_INDEX, "text": _COMMENT_TEXT,
        }),
        "publish.youtube_delete_comment": _fields({
            "video_id": _VIDEO, "comment_id": _COMMENT_ID,
            "comment_index": _COMMENT_INDEX,
        }),
        "publish.youtube_moderate_comment": _fields({
            "video_id": _VIDEO, "comment_id": _COMMENT_ID,
            "comment_index": _COMMENT_INDEX,
            "moderation_status": {"type": "string", "enum": ["publish", "hold", "reject"]},
        }),
        "publish.youtube_react_comment": _fields({
            "video_id": _VIDEO, "comment_id": _COMMENT_ID,
            "comment_index": _COMMENT_INDEX,
            "reaction": {"type": "string", "title": "Reaction",
                         "enum": ["like", "unlike", "dislike", "undislike"],
                         "default": "like"},
        }),
        "publish.youtube_like_video": _fields({
            "video_id": _VIDEO,
            "reaction": {"type": "string", "title": "Reaction",
                         "enum": ["like", "unlike"], "default": "like"},
        }),
    }

    def execute_operation(self, operation, node, outputs, source, workdir):
        if operation not in self.operations:
            raise ValueError(f"Unsupported YouTube operation: {operation}")
        settings = node.get("settings") or {}
        connection_method = settings.get("connection_method")
        if connection_method not in {"browser_bridge", "browser_session"}:
            credential_id = settings.get("credential_id")
            if type(credential_id) is int and credential_id > 0:
                with SessionLocal() as db:
                    credential = db.scalar(select(Credential).where(
                        Credential.id == credential_id,
                    ))
                if getattr(credential, "auth_type", None) in {
                    "browser_bridge", "browser_session",
                }:
                    connection_method = credential.auth_type
            if connection_method not in {"browser_bridge", "browser_session"}:
                connection_method = "browser_session"
        if connection_method == "browser_bridge":
            allowed = {
                "title", "description", "tags", "visibility", "made_for_kids",
                "upload_mode", "category", "video_language", "age_restriction",
                "playlist", "scheduled_date", "scheduled_time", "timezone",
                "notify_subscribers", "comments_settings", "limit", "query",
                "video_id", "comment_id", "comment_index", "text", "reaction",
                "channel_id", "moderation_status",
            }
            params = clean_parameters(settings, outputs, allowed)
            bridge_operation = {
                "publish.youtube_upload": "upload_video",
                "publish.youtube_get_videos": "get_my_videos",
                "publish.youtube_search": "search_videos",
                "publish.youtube_get_video": "get_video",
                "publish.youtube_update_video": "update_video",
                "publish.youtube_delete_video": "delete_video",
                "publish.youtube_update_thumbnail": "update_thumbnail",
                "publish.youtube_set_visibility": "set_visibility",
                "publish.youtube_get_comments": "get_comments",
                "publish.youtube_create_comment": "create_comment",
                "publish.youtube_reply_comment": "reply_comment",
                "publish.youtube_update_comment": "update_comment",
                "publish.youtube_delete_comment": "delete_comment",
                "publish.youtube_moderate_comment": "moderate_comment",
                "publish.youtube_react_comment": "react_comment",
                "publish.youtube_like_video": "like_video",
            }[operation]
            media = None
            if operation == "publish.youtube_upload":
                media = str(settings.get("video_path") or "")
            elif operation == "publish.youtube_update_thumbnail":
                media = str(settings.get("thumbnail_path") or "")
            return dispatch_bridge_operation(
                provider="youtube", operation=bridge_operation, node=node,
                outputs=outputs, workdir=workdir, parameters=params, media_input=media,
            )
        legacy_operations = {
            "publish.youtube_upload", "publish.youtube_get_videos", "publish.youtube_search",
            "publish.youtube_get_video", "publish.youtube_get_comments",
            "publish.youtube_create_comment", "publish.youtube_reply_comment",
            "publish.youtube_react_comment", "publish.youtube_like_video",
        }
        if operation not in legacy_operations:
            raise ValueError("This YouTube operation requires CLIPTORA Browser Bridge")
        owner_id, project_id = _owner_project(Path(workdir))
        timeout = _integer(settings, "timeout_seconds", 900, 60, 7200)
        callback = node.get("_progress_callback")
        credential_id = settings.get("credential_id")
        video: Path | None = None
        media = None
        # Load only the credential belonging to this project's owner.
        with SessionLocal() as db:
            if type(credential_id) is not int or credential_id < 1:
                available = db.scalars(select(Credential).where(
                    Credential.user_id == owner_id,
                    Credential.provider == "youtube",
                    Credential.auth_type == "browser_session",
                )).all()
                if not available:
                    raise ValueError("Connect a YouTube browser account in Settings first")
                if len(available) > 1:
                    raise ValueError("Select a YouTube credential in this node")
                credential_id = available[0].id
            credential, snapshot = CredentialService().load_browser(db, owner_id, credential_id)
            if credential.provider != "youtube" or credential.auth_type != "browser_session":
                raise ValueError("A YouTube browser_session credential is required")

            if operation == "publish.youtube_upload":
                input_path = _required_text(settings, "video_path")
                selected = resolve_input_path(outputs, input_path)
                if not isinstance(selected, str) or not selected.strip():
                    raise ValueError("Select a valid video path from an upstream CLIPTORA node")
                video = Path(selected).resolve()
                media = db.scalar(select(MediaAsset).where(
                    MediaAsset.project_id == project_id,
                    MediaAsset.disk_path == str(video),
                ))
                if media is None or media.kind != "video":
                    raise ValueError("YouTube can only upload a video owned by this CLIPTORA project")
                media_details = {"media_id": media.id, "filename": media.name}
            else:
                media_details = {}

        params: dict[str, Any] = {}
        if operation == "publish.youtube_upload":
            assert video is not None
            if not video.is_file() or video.stat().st_size < 1:
                raise ValueError("Project video file does not exist or is empty")
            if video.suffix.casefold() not in {".mp4", ".mov", ".mkv", ".webm", ".m4v"}:
                raise ValueError("Video must be MP4, MOV, MKV, WEBM or M4V")
            title = _upstream_string(outputs, _required_text(settings, "title", 10000))
            if not 1 <= len(title) <= 100:
                raise ValueError("Video title must contain 1 to 100 characters")
            description = _upstream_string(outputs, str(settings.get("description") or ""))
            raw_tags = settings.get("tags") or ""
            if isinstance(raw_tags, str):
                raw_tags = _upstream_string(outputs, raw_tags).split(",")
            if not isinstance(raw_tags, list) or not all(isinstance(t, str) for t in raw_tags):
                raise ValueError("Tags must be comma-separated text or a list of strings")
            tags = list(dict.fromkeys(t.strip() for t in raw_tags if t.strip()))
            if sum(len(t) + (2 if " " in t else 0) for t in tags) + max(0, len(tags)-1) > 500:
                raise ValueError("Video tags exceed 500 characters")
            upload_mode = str(settings.get("upload_mode") or "publish").lower()
            if upload_mode not in {"draft", "publish"}:
                raise ValueError("Invalid upload mode")
            if len(description) > 5000:
                raise ValueError("Video description cannot exceed 5000 characters")
            visibility = str(settings.get("visibility") or "private").lower()
            if visibility not in {"private", "unlisted", "public"}:
                raise ValueError("Invalid video visibility")
            params = {"video": video, "title": title, "description": description,
                      "visibility": visibility, "made_for_kids": settings.get("made_for_kids") is True,
                      "timeout": timeout, "progress": callback, "tags": tags, "upload_mode": upload_mode}
        elif operation == "publish.youtube_get_videos":
            params = {"limit": _integer(settings, "limit", 20, 1, 100), "progress": callback}
        elif operation == "publish.youtube_search":
            params = {"query": _required_text(settings, "query", 500),
                      "limit": _integer(settings, "limit", 20, 1, 100), "progress": callback}
        else:
            params = {"video_id": _video_id(_upstream_string(
                          outputs, _required_text(settings, "video_id"))),
                      "progress": callback}
            if operation == "publish.youtube_get_comments":
                params["limit"] = _integer(settings, "limit", 20, 1, 100)
            elif operation in {"publish.youtube_create_comment", "publish.youtube_reply_comment"}:
                params["text"] = _required_text(settings, "text", 10000)
            if operation in {"publish.youtube_reply_comment", "publish.youtube_react_comment"}:
                params["comment_id"] = _upstream_string(
                    outputs, str(settings.get("comment_id") or ""))
                params["comment_index"] = _integer(settings, "comment_index", 0, 0, 1000)
                if not params["comment_id"] and params["comment_index"] == 0:
                    raise ValueError("Set a comment_id or comment_index")
            if operation == "publish.youtube_react_comment":
                reaction = str(settings.get("reaction") or "like").lower()
                if reaction not in {"like", "unlike", "dislike", "undislike"}:
                    raise ValueError("Unsupported comment reaction")
                params["reaction"] = reaction
            if operation == "publish.youtube_like_video":
                reaction = str(settings.get("reaction") or "like").lower()
                if reaction not in {"like", "unlike"}:
                    raise ValueError("Unsupported video reaction")
                params["reaction"] = reaction

        functions = {
            "publish.youtube_upload": upload_video,
            "publish.youtube_get_videos": get_my_videos,
            "publish.youtube_search": search_videos,
            "publish.youtube_get_video": get_video,
            "publish.youtube_get_comments": get_comments,
            "publish.youtube_create_comment": create_comment,
            "publish.youtube_reply_comment": reply_comment,
            "publish.youtube_react_comment": react_comment,
            "publish.youtube_like_video": like_video,
        }
        with browser_sessions.restored_driver(
            "youtube", snapshot, visible=settings.get("browser_visible") is True
        ) as driver:
            result = functions[operation](driver, **params)
        if operation == "publish.youtube_upload":
            return {**result, **media_details, "visibility": params["visibility"] if params["upload_mode"] == "publish" else "draft", "upload_mode": params["upload_mode"], "tags": params["tags"]}
        return result
