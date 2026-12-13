"""Logged-in Instagram saved videos, photos, and collections.

Stock yt-dlp downloads individual posts and reels. It does not extract
https://www.instagram.com/<you>/saved/ (open proposal: yt-dlp/yt-dlp#16720).
This plugin reads the same private endpoints the website uses while you are
logged in, and only the account that owns the cookies.

The saved feed ignores the username in the URL. Before listing posts, the
plugin compares that username with the account behind ds_user_id and stops
on a mismatch.
"""

from __future__ import annotations

import itertools
import re
import urllib.parse
from collections.abc import Iterator
from typing import Any

from yt_dlp.extractor.instagram import InstagramBaseIE, _pk_to_id
from yt_dlp.utils import (
    ExtractorError,
    filter_dict,
    int_or_none,
    traverse_obj,
)

_MAX_PAGES = 500
_INCLUDE_MODES = ("reels", "videos", "all")
_IMAGE_EXTS = ("jpeg", "jpg", "png", "webp", "heic")
_SAVED_VIDEOS = "saved videos"
_SAVED_IMAGES = "saved images"


def media_matches(media: Any, mode: str) -> bool:
    """Return whether one saved media object should be downloaded."""
    if not isinstance(media, dict):
        return False
    if mode == "all":
        return True
    media_type = media.get("media_type")
    product = str(media.get("product_type") or "").lower()
    children = [
        child
        for child in (media.get("carousel_media") or [])
        if isinstance(child, dict)
    ]
    if mode == "reels":
        if product == "clips":
            return True
        return any(
            str(child.get("product_type") or "").lower() == "clips"
            for child in children
        )
    if mode != "videos":
        raise ValueError(mode)
    if product == "clips" or media_type == 2:
        return True
    if media_type == 8 and any(
        child.get("media_type") == 2
        or str(child.get("product_type") or "").lower() == "clips"
        for child in children
    ):
        return True
    return False


def _is_video(media):
    if not isinstance(media, dict):
        return False
    if media.get("media_type") == 2:
        return True
    return str(media.get("product_type") or "").lower() == "clips"


def image_formats(media: Any) -> list[dict[str, Any]]:
    """Use the uploaded image when a saved post has no video.

    Leave vcodec and acodec unset. The default yt-dlp selector
    (bestvideo*+bestaudio/best) drops a format when both are 'none',
    which skipped every saved photo.
    """
    formats = []
    versions = media.get("image_versions2") if isinstance(media, dict) else None
    candidates = versions.get("candidates") if isinstance(versions, dict) else None
    if not isinstance(candidates, list):
        return formats
    for index, candidate in enumerate(candidates):
        if not isinstance(candidate, dict):
            continue
        url = candidate.get("url")
        if not isinstance(url, str) or not url:
            continue
        width = candidate.get("width")
        height = candidate.get("height")
        formats.append(
            {
                "url": url,
                "width": width if isinstance(width, int) else None,
                "height": height if isinstance(height, int) else None,
                "ext": _image_ext(url),
                # Width is not unique: Instagram serves several crops at one width.
                "format_id": f"image-{index}",
                "http_headers": {"Referer": "https://www.instagram.com/"},
            }
        )
    return formats


def _direct_video_formats(media):
    """A slide sometimes has video_url and no video_versions list."""
    if not isinstance(media, dict):
        return []
    url = media.get("video_url")
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        return []
    return [
        {
            "url": url,
            "ext": "mp4",
            "format_id": "video-url",
            "http_headers": {"Referer": "https://www.instagram.com/"},
        }
    ]


def _entry_id(media, info):
    """Stable per-slide id. Stock extraction leaves id empty when pk is absent."""
    if isinstance(info, dict) and info.get("id"):
        return info["id"]
    if not isinstance(media, dict):
        return None
    for key in ("pk", "id", "code"):
        raw = media.get(key)
        if raw is None or raw == "":
            continue
        text = str(raw).split("_", 1)[0]
        if text.isdigit():
            try:
                return _pk_to_id(text)
            except (TypeError, ValueError):
                continue
        if key == "code":
            return str(raw)
    return None


def keep_every_slide(downloader: Any) -> None:
    """--playlist-end limits saved posts. It must not limit slides of one post.

    The outer playlist has already copied its end index. Clearing it here
    runs before that post's nested playlist is processed, and it must stay
    cleared: the feed generator is exhausted before those slides are read.
    """
    params = getattr(downloader, "params", None)
    if not isinstance(params, dict):
        return
    params["playlistend"] = None
    params["playliststart"] = 1
    params["playlist_items"] = None


def _slide_is_reel(source, *, assume_reels=False):
    """True when this carousel slide is a reel.

    A saved-feed slide counts only when product_type is clips. The reels tab
    omits product_type on real reels; assume_reels keeps those videos and
    still drops a slide that says it is a feed video.
    """
    if not isinstance(source, dict) or not source:
        return bool(assume_reels)
    product = str(source.get("product_type") or "").lower()
    if product == "clips":
        return True
    if product:
        return False
    return bool(assume_reels and _is_video(source))


def _stamp_channel(info, media):
    """Folder name uses the username (channel), not the display name (uploader)."""
    if not isinstance(info, dict) or info.get("channel"):
        return
    user = media.get("user") if isinstance(media, dict) else None
    if not isinstance(user, dict):
        return
    username = user.get("username")
    if isinstance(username, str) and username.strip():
        info["channel"] = username.strip()


def attach_images(
    info: Any,
    media: dict[str, Any],
    *,
    images: bool = True,
    split_folders: bool = False,
    folder_title: str | None = None,
    playlist_id: str | None = None,
    video_folder: str = _SAVED_VIDEOS,
    image_folder: str = _SAVED_IMAGES,
    list_name: str | None = None,
    extractor: tuple[str, str] | None = None,
    reel_only: bool = False,
    assume_reels: bool = False,
) -> Any:
    """Fill empty formats on photo posts and photo slides.

    split_folders sets playlist_title on each file. Saved posts and a named
    collection both use saved videos and saved images. list_name is the
    collection folder. video_folder and image_folder override those names.
    folder_title sets one playlist title. playlist_id keeps a carousel slide
    under that account instead of the carousel id. extractor is
    (IE_NAME, ie_key) for the nested playlist. reel_only drops feed-video
    slides inside a carousel when INCLUDE=reels.
    """
    if not isinstance(info, dict):
        return info
    info = dict(info)
    _stamp_channel(info, media)
    if list_name:
        info["list_name"] = list_name
    ie_name, ie_key = extractor or (InstagramSavedIE.IE_NAME, InstagramSavedIE.ie_key())
    if info.get("_type") == "playlist":
        sources = [
            item
            for item in (media.get("carousel_media") or [])
            if isinstance(item, dict)
        ]
        entries = list(info.get("entries") or [])
        if len(entries) == len(sources):
            pairs = list(zip(entries, sources))
        else:
            pairs = [(entry, {}) for entry in entries]
        kept = []
        for entry, source in pairs:
            attached = attach_images(
                entry,
                source,
                images=images,
                split_folders=split_folders,
                folder_title=folder_title,
                playlist_id=playlist_id,
                video_folder=video_folder,
                image_folder=image_folder,
                list_name=list_name,
                extractor=extractor,
                reel_only=reel_only,
                assume_reels=assume_reels,
            )
            if reel_only and (
                not isinstance(attached, dict) or attached.get("_type") != "playlist"
            ):
                if not _slide_is_reel(source, assume_reels=assume_reels):
                    continue
            kept.append(attached)
        info["entries"] = kept
        if not images:
            # A clip carousel can include a photo slide. Leave that slide
            # out unless this run asked for photos.
            info["entries"] = [
                entry
                for entry in info["entries"]
                if isinstance(entry, dict) and entry.get("formats")
            ]
        # A nested carousel is its own playlist. yt-dlp reads extractor off
        # that object; without it the slide is skipped.
        info.setdefault("extractor", ie_name)
        info.setdefault("extractor_key", ie_key)
        return info
    had_formats = bool(info.get("formats"))
    is_video = _is_video(media) or had_formats
    if is_video and not had_formats:
        formats = _direct_video_formats(media)
        if formats:
            info["formats"] = formats
    if images and not is_video:
        formats = image_formats(media)
        if formats:
            info["formats"] = formats
    slide_id = _entry_id(media, info)
    if slide_id:
        info["id"] = slide_id
    if split_folders:
        info["playlist_title"] = video_folder if is_video else image_folder
    elif folder_title:
        info["playlist_title"] = folder_title
    if playlist_id:
        info["playlist_id"] = playlist_id
    return info


def iter_media(page: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for item in page.get("items") or []:
        if not isinstance(item, dict):
            continue
        media = item.get("media") if isinstance(item.get("media"), dict) else None
        if media is None and isinstance(item.get("media_or_ad"), dict):
            media = item["media_or_ad"]
        if media is None and item.get("pk"):
            media = item
        if isinstance(media, dict) and media.get("pk"):
            yield media


def safe_label(text: Any) -> str:
    # % is an output-template marker. A collection folder must not contain one.
    cleaned = re.sub(r'[\x00-\x1f<>:"/\\|?*%]+', "-", str(text or "")).strip(" .-")
    return (cleaned or "saved")[:80]


def _fold_label(text):
    return safe_label(urllib.parse.unquote(str(text or ""))).casefold()


def collection_names_match(query: Any, name: Any, collection_id: Any) -> bool:
    """True when a typed name, slug, or collection id is this collection."""
    wanted = urllib.parse.unquote(str(query or "")).strip()
    if not wanted or not collection_id:
        return False
    if wanted.casefold() == str(name).casefold():
        return True
    if wanted.casefold() == str(collection_id).casefold():
        return True
    if _fold_label(wanted) == _fold_label(name):
        return True
    slug = safe_label(name).replace(" ", "-")
    if wanted.casefold() == slug.casefold() or _fold_label(wanted) == _fold_label(slug):
        return True
    return False


def match_collection(items: list[dict[str, Any]] | None, query: Any) -> tuple[str, str]:
    """Return (name, collection_id) for one saved collection.

    Raises LookupError when nothing matches, ValueError when several do.
    """
    matches = []
    seen = set()
    for item in items or []:
        if not isinstance(item, dict):
            continue
        collection_id = str(item.get("collection_id") or "")
        name = str(item.get("collection_name") or "collection")
        if not collection_id or collection_id in seen:
            continue
        if not collection_names_match(query, name, collection_id):
            continue
        seen.add(collection_id)
        matches.append((name, collection_id))
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise LookupError(query)
    raise ValueError(query)


def collection_query_from_url(url: str) -> str | None:
    """The collection= query, or None when the URL does not name one."""
    parsed = urllib.parse.urlparse(url)
    values = (
        urllib.parse.parse_qs(parsed.query, keep_blank_values=False).get("collection")
        or []
    )
    names = []
    for value in values:
        if not isinstance(value, str):
            continue
        text = urllib.parse.unquote(value).strip()
        if text:
            names.append(text)
    if not names:
        return None
    if len({name.casefold() for name in names}) > 1:
        raise ValueError(names)
    return names[0]


def _image_ext(url):
    parsed = urllib.parse.urlparse(url)
    # The CDN path often ends in .heic or .webp while stp=dst-jpg serves JPEG bytes.
    query = parsed.query.lower()
    if "dst-jpg" in query or "dst-jpeg" in query:
        return "jpg"
    path = parsed.path.lower()
    for ext in _IMAGE_EXTS:
        if path.endswith("." + ext):
            return "jpg" if ext == "jpeg" else ext
    return "jpg"


class InstagramFeedMixin:
    """What the saved-feed and the account extractors share.

    The name has no IE suffix and the class is no extractor, so yt-dlp does
    not register it when it loads this module as a plugin.
    """

    def _include_mode_or(self, default):
        mode = (self._configuration_arg("include", [default]) or [default])[0]
        if not mode:
            mode = default
        if mode not in _INCLUDE_MODES:
            raise ExtractorError(
                f"include={mode} is not valid. Use include=reels, include=videos, or include=all "
                f'(--extractor-args "{self.ie_key().lower()}:include=videos").',
                expected=True,
            )
        return mode

    def _csrf_headers(self, referer_path):
        csrf = self._get_cookies(self._BASE_URL).get("csrftoken")
        return {
            **self._api_headers,
            "X-CSRFToken": csrf.value if csrf else "",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": f"{self._BASE_URL}{referer_path}",
        }

    def _fresh_cookies_error(self, problem):
        return ExtractorError(
            f"{problem}. Export a fresh cookies.txt from a browser that is logged in to "
            "https://www.instagram.com, then wait before trying again. Instagram "
            "rate-limits this API and may checkpoint the account.",
            expected=True,
        )

    def _check_page(self, page, unexpected, rejected):
        if not isinstance(page, dict):
            raise ExtractorError(unexpected, expected=True)
        status = page.get("status")
        if status and status != "ok":
            message = page.get("message") or status
            if not isinstance(message, str):
                message = str(message)
            raise ExtractorError(
                f"Instagram rejected {rejected} ({message}). "
                "Open instagram.com, finish any security check, and export cookies again.",
                expected=True,
            )
        return page

    def _next_cursor(self, page):
        paging = (
            page.get("paging_info")
            if isinstance(page.get("paging_info"), dict)
            else None
        )
        if paging is not None:
            if not paging.get("more_available"):
                return None
            return paging.get("max_id") or page.get("next_max_id")
        if not page.get("more_available"):
            return None
        return page.get("next_max_id")

    def _paginate_pages(self, note_prefix, fetch, unexpected, rejected):
        """Yield checked pages. fetch(max_id, page_num) returns one page."""
        max_id = None
        seen = set()
        for page_num in itertools.count(1):
            page = self._check_page(fetch(max_id, page_num), unexpected, rejected)
            yield page
            cursor = self._next_cursor(page)
            if page_num >= _MAX_PAGES:
                if cursor:
                    self.report_warning(
                        f"Stopped after {_MAX_PAGES} pages of {note_prefix}."
                    )
                return
            if not cursor or str(cursor) in seen:
                return
            seen.add(str(cursor))
            max_id = cursor


class InstagramSavedIE(InstagramFeedMixin, InstagramBaseIE):
    IE_NAME = "instagram:saved"
    IE_DESC = "Saved videos and photos of the logged-in Instagram account"
    _VALID_URL = r"""(?x)
        https?://(?:www\.)?instagram\.com/
        (?P<id>[^/?#]+)/saved
        (?:/
            (?:
                (?P<collection_name>[^/?#]+)/(?P<collection_id>[^/?#]+)/?
                |
                (?P<list>all-posts|collections)/?
            )
        )?
        /?
        (?:[?#].*)?
        $
    """

    def _include_mode(self):
        return self._include_mode_or("reels")

    def _download_api(self, url, display_id, note, query=None, fatal=True):
        headers = self._csrf_headers(f"{display_id}/saved/")
        try:
            return self._download_json(
                url,
                display_id,
                note=note,
                headers=headers,
                query=filter_dict(query or {}),
                impersonate=self._can_impersonate and self._is_web_app,
                fatal=fatal,
            )
        except ExtractorError as exc:
            if not fatal:
                self.report_warning(f"{note} failed: {exc}")
                return None
            raise self._fresh_cookies_error(str(exc)) from exc

    def _confirm_account(self, url_username):
        """The saved feed is the cookie's account, never the account named in the URL."""
        ds_user = self._get_cookies(self._BASE_URL).get("ds_user_id")
        user_id = ds_user.value if ds_user else ""
        if not user_id.isdigit():
            self.report_warning(
                "cookies.txt has no numeric ds_user_id cookie. The saved feed belongs to "
                "whichever account owns sessionid, which may not be the username in the URL."
            )
            return url_username
        info = self._download_api(
            f"{self._API_BASE_URL}/users/{user_id}/info/",
            url_username,
            note="Checking which account these cookies belong to",
            fatal=False,
        )
        if not isinstance(info, dict):
            self.report_warning(
                "Could not confirm the Instagram username for these cookies. "
                "Continuing with the logged-in account."
            )
            return url_username
        actual = traverse_obj(info, ("user", "username", {str}))
        if not actual:
            self.report_warning(
                "Could not confirm the Instagram username for these cookies. "
                "Continuing with the logged-in account."
            )
            return url_username
        if actual.lower() != url_username.lower():
            raise ExtractorError(
                f"These cookies belong to @{actual}, but the URL is for @{url_username}. "
                f"Run it again with @{actual}. This feed cannot download someone else's saved posts.",
                expected=True,
            )
        return actual

    def _paginate(self, api_url, display_id, note_prefix):
        def fetch(max_id, page_num):
            return self._download_api(
                api_url,
                display_id,
                note=f"Downloading {note_prefix} page {page_num}",
                query={"max_id": max_id} if max_id else {},
            )

        return self._paginate_pages(
            note_prefix,
            fetch,
            "Instagram returned an unexpected saved-feed response.",
            "the saved feed",
        )

    def _collection_entries(self, username):
        count = 0
        for page in self._paginate(
            f"{self._API_BASE_URL}/collections/list/",
            username,
            "saved collections",
        ):
            for item in page.get("items") or []:
                if not isinstance(item, dict):
                    continue
                collection_id = str(item.get("collection_id") or "")
                name = str(item.get("collection_name") or "collection")
                if not collection_id:
                    continue
                count += 1
                slug = safe_label(name).replace(" ", "-")
                yield {
                    "_type": "url",
                    "url": f"https://www.instagram.com/{username}/saved/{slug}/{collection_id}/",
                    "ie_key": "InstagramSaved",
                    "id": collection_id,
                    "title": name,
                    "playlist_count": int_or_none(item.get("collection_media_count")),
                }
        if count == 0:
            self.report_warning(
                "No named collections. All saved posts are still at "
                f"https://www.instagram.com/{username}/saved/all-posts/"
            )

    def _resolve_collection(self, username, query):
        items = []
        for page in self._paginate(
            f"{self._API_BASE_URL}/collections/list/",
            username,
            "saved collections",
        ):
            for item in page.get("items") or []:
                if isinstance(item, dict):
                    items.append(item)
        try:
            return match_collection(items, query)
        except LookupError:
            raise ExtractorError(
                f"No saved collection named {query!r}. "
                f"List them with: ./reelbox instagram-collections {username}",
                expected=True,
            ) from None
        except ValueError:
            raise ExtractorError(
                f"More than one saved collection matches {query!r}. "
                "Pass the collection URL from ./reelbox instagram-collections.",
                expected=True,
            ) from None

    def _saved_entries(
        self,
        username,
        collection_name,
        collection_id,
        mode,
        *,
        split_folders,
        folder_title,
        video_folder=_SAVED_VIDEOS,
        image_folder=_SAVED_IMAGES,
        list_name=None,
    ):
        if collection_id:
            api_url = f"{self._API_BASE_URL}/feed/collection/{collection_id}/posts/"
            label = collection_name or collection_id
        else:
            api_url = f"{self._API_BASE_URL}/feed/saved/posts/"
            label = "saved posts"
        scanned = 0
        matched = 0
        for page in self._paginate(api_url, username, label):
            for media in iter_media(page):
                scanned += 1
                if not media_matches(media, mode):
                    continue
                matched += 1
                info = attach_images(
                    self._extract_product(media, get_comments=False),
                    media,
                    images=(mode == "all"),
                    split_folders=split_folders,
                    folder_title=folder_title,
                    playlist_id=username,
                    video_folder=video_folder,
                    image_folder=image_folder,
                    list_name=list_name,
                    reel_only=(mode == "reels"),
                )
                if isinstance(info, dict) and info.get("_type") == "playlist":
                    if not info.get("entries"):
                        continue
                    keep_every_slide(self._downloader)
                yield info
            self.to_screen(
                f"{label}: {matched} matched of {scanned} saved posts so far ({mode})"
            )
        if scanned and not matched:
            raise ExtractorError(
                f"Found {scanned} saved posts and none matched include={mode}. "
                'Retry with --extractor-args "instagramsaved:include=videos" or include=all.',
                expected=True,
            )
        if not scanned:
            self.report_warning(f"No saved posts returned for @{username}.")

    def _real_extract(self, url):
        match = self._match_valid_url(url)
        username = match.group("id")
        if not self._is_logged_in:
            raise ExtractorError(
                "Instagram saved posts are private to your account. "
                "Pass a Netscape cookies.txt exported while logged in to instagram.com "
                "(sessionid, csrftoken, and ds_user_id). "
                "--cookies-from-browser does not work inside this container: "
                "there is no browser and no macOS keychain.",
                expected=True,
            )
        if not self._get_cookies(self._BASE_URL).get("csrftoken"):
            self.report_warning(
                "cookies.txt has sessionid but no csrftoken. Export cookies again from an instagram.com tab."
            )
        username = self._confirm_account(username)
        if match.group("list") == "collections":
            return self.playlist_result(
                self._collection_entries(username),
                playlist_id=username,
                playlist_title="collections",
            )
        collection_name = match.group("collection_name")
        collection_id = match.group("collection_id")
        if not collection_id:
            try:
                query_name = collection_query_from_url(url)
            except ValueError:
                raise ExtractorError(
                    "Pass one collection name.", expected=True
                ) from None
            if query_name:
                collection_name, collection_id = self._resolve_collection(
                    username, query_name
                )
        mode = self._include_mode()
        if collection_id:
            # Posts by <account>/<collection>/saved videos (or saved images).
            list_name = safe_label(
                urllib.parse.unquote(collection_name or collection_id)
            )
        else:
            list_name = None
        return self.playlist_result(
            self._saved_entries(
                username,
                collection_name,
                collection_id,
                mode,
                split_folders=True,
                folder_title=None,
                video_folder=_SAVED_VIDEOS,
                image_folder=_SAVED_IMAGES,
                list_name=list_name,
            ),
            playlist_id=username,
            playlist_title=_SAVED_VIDEOS,
        )


_INSTAGRAM_ARCHIVE_KEYS = ("instagram", "instagramsaved", "instagramaccount")


def install_shared_instagram_archive() -> None:
    """Saved, account, and a single post share downloads/instagram/.archive.txt.

    yt-dlp records the extractor key and the id. Those three keys are one
    post. A hit on any of them skips the download.
    """
    from yt_dlp import YoutubeDL

    if getattr(YoutubeDL, "_reelbox_shared_instagram_archive", False):
        return
    original = YoutubeDL.in_download_archive

    def in_download_archive(self: Any, info_dict: Any) -> bool:
        if original(self, info_dict):
            return True
        if not getattr(self, "archive", None) or not isinstance(info_dict, dict):
            return False
        archive_id = self._make_archive_id(info_dict)
        if not archive_id or " " not in archive_id:
            return False
        key, _, video_id = archive_id.partition(" ")
        if key not in _INSTAGRAM_ARCHIVE_KEYS or not video_id:
            return False
        return any(
            f"{prefix} {video_id}" in self.archive for prefix in _INSTAGRAM_ARCHIVE_KEYS
        )

    YoutubeDL.in_download_archive = in_download_archive
    YoutubeDL._reelbox_shared_instagram_archive = True


install_shared_instagram_archive()
