"""Posts, reels, and photos of one Instagram account.

yt-dlp's instagram:user extractor is marked broken. It only understands the
old profile GraphQL page, skips photos, and does not match
instagram.com/<name>/reels/. Each post is still turned into a file by
InstagramBaseIE._extract_product, the same method instagram:user and the
single-post extractor use. This plugin only lists the posts and reels tabs
and then calls that method.

The saved-feed plugin is a different URL. This one does not read
/<you>/saved/ and does not move old saved folders.
"""

from __future__ import annotations

import itertools
from typing import Any

from yt_dlp.extractor.instagram import InstagramBaseIE
from yt_dlp.utils import (
    ExtractorError,
    urlencode_postdata,
)

from yt_dlp_plugins.extractor.instagram_saved import (
    _is_video,
    attach_images,
    iter_media,
    keep_every_slide,
    media_matches,
)

_MAX_PAGES = 500
_INCLUDE_MODES = ("reels", "videos", "all")
_VIDEO_FOLDER = "videos"
_IMAGE_FOLDER = "images"


def _media_key(media):
    raw = media.get("pk")
    if raw is None or raw == "":
        raw = media.get("id")
    if raw is None or raw == "":
        return ""
    return str(raw).split("_", 1)[0]


def _mark_clip(media):
    """The reels tab is clips, even when product_type was left off the object."""
    if not isinstance(media, dict):
        return media
    video = (
        _is_video(media)
        or bool(media.get("video_versions"))
        or bool(media.get("video_url"))
    )
    carousel = media.get("media_type") == 8 or bool(media.get("carousel_media"))
    if not video and not carousel:
        return media
    if str(media.get("product_type") or "").lower() == "clips":
        return media
    marked = dict(media)
    marked["product_type"] = "clips"
    return marked


def prepare_account_media(
    media: Any, mode: str, *, from_clips: bool = False
) -> dict[str, Any] | None:
    """Return the media to keep, or None when INCLUDE leaves it out."""
    if not isinstance(media, dict):
        return None
    if from_clips:
        media = _mark_clip(media)
    if not media_matches(media, mode):
        return None
    return media


class InstagramAccountIE(InstagramBaseIE):
    IE_NAME = "instagram:account"
    IE_DESC = "Posts, reels, and photos of one Instagram account"
    _VALID_URL = r"""(?x)
        https?://(?:www\.)?instagram\.com/
        (?P<id>
            (?!\.+(?:/|$))
            (?!(?:p|tv|reel|reels|stories|explore|accounts|direct)(?:/|$))
            [A-Za-z0-9._]{1,30}
        )
        /(?P<tab>posts|reels)
        /?
        (?:[?#].*)?
        $
    """
    _TESTS = [
        {
            "url": "https://www.instagram.com/nasa/reels/",
            "only_matching": True,
        },
        {
            "url": "https://www.instagram.com/nasa/posts/",
            "only_matching": True,
        },
    ]

    @classmethod
    def ie_key(cls) -> str:
        return "InstagramAccount"

    def _include_mode(self, tab):
        mode = (self._configuration_arg("include", [None]) or [None])[0]
        if not mode:
            mode = "reels" if tab == "reels" else "all"
        if mode not in _INCLUDE_MODES:
            raise ExtractorError(
                f"include={mode} is not valid. Use include=reels, include=videos, or include=all "
                '(--extractor-args "instagramaccount:include=videos").',
                expected=True,
            )
        return mode

    def _api_headers_for(self, username):
        csrf = self._get_cookies(self._BASE_URL).get("csrftoken")
        return {
            **self._api_headers,
            "X-CSRFToken": csrf.value if csrf else "",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": f"{self._BASE_URL}{username}/",
        }

    def _raise_api(self, note, exc):
        raise ExtractorError(
            f"{note} failed: {exc}. Export a fresh cookies.txt from a browser that is logged in to "
            "https://www.instagram.com, then wait before trying again. Instagram "
            "rate-limits this API and may checkpoint the account.",
            expected=True,
        ) from exc

    def _download_api(self, url, username, note, query=None):
        try:
            return self._download_json(
                url,
                username,
                note=note,
                headers=self._api_headers_for(username),
                query=query or {},
                impersonate=self._can_impersonate and self._is_web_app,
            )
        except ExtractorError as exc:
            self._raise_api(note, exc)

    def _post_api(self, url, username, note, form):
        headers = self._api_headers_for(username)
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            return self._download_json(
                url,
                username,
                note=note,
                headers=headers,
                data=urlencode_postdata(form),
                impersonate=self._can_impersonate and self._is_web_app,
            )
        except ExtractorError as exc:
            self._raise_api(note, exc)

    def _check_page(self, page, note):
        if not isinstance(page, dict):
            raise ExtractorError(
                "Instagram returned an unexpected account response.", expected=True
            )
        status = page.get("status")
        if status and status != "ok":
            message = page.get("message") or status
            if not isinstance(message, str):
                message = str(message)
            raise ExtractorError(
                f"Instagram rejected {note} ({message}). "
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

    def _paginate(self, username, note_prefix, fetch):
        max_id = None
        seen = set()
        for page_num in itertools.count(1):
            page = self._check_page(fetch(max_id), note_prefix)
            yield page
            if page_num >= _MAX_PAGES:
                if self._next_cursor(page):
                    self.report_warning(
                        f"Stopped after {_MAX_PAGES} pages of {note_prefix}."
                    )
                return
            cursor = self._next_cursor(page)
            if not cursor or str(cursor) in seen:
                return
            seen.add(str(cursor))
            max_id = cursor

    def _paginate_feed(self, user_id, username):
        api_url = f"{self._API_BASE_URL}/feed/user/{user_id}/"

        def fetch(max_id: Any) -> Any:
            query = {"count": 12}
            if max_id:
                query["max_id"] = max_id
            return self._download_api(
                api_url,
                username,
                note="Downloading posts",
                query=query,
            )

        return self._paginate(username, "posts", fetch)

    def _paginate_clips(self, user_id, username):
        api_url = f"{self._API_BASE_URL}/clips/user/"

        def fetch(max_id: Any) -> Any:
            form = {
                "target_user_id": user_id,
                "page_size": "12",
                "include_feed_video": "true",
            }
            if max_id:
                form["max_id"] = max_id
            return self._post_api(
                api_url,
                username,
                note="Downloading reels",
                form=form,
            )

        return self._paginate(username, "reels", fetch)

    def _lookup_user(self, username):
        info = self._download_api(
            f"{self._API_BASE_URL}/users/web_profile_info/",
            username,
            note=f"Looking up @{username}",
            query={"username": username},
        )
        user = {}
        if isinstance(info, dict):
            data = info.get("data")
            if isinstance(data, dict) and isinstance(data.get("user"), dict):
                user = data["user"]
            elif isinstance(info.get("user"), dict):
                user = info["user"]
        user_id = str(user.get("id") or user.get("pk") or "")
        actual = user.get("username") if isinstance(user.get("username"), str) else ""
        if not user_id.isdigit() or not actual:
            raise ExtractorError(
                f"Instagram did not return an account named @{username}.",
                expected=True,
            )
        if actual.lower() != username.lower():
            raise ExtractorError(
                f"Instagram resolved @{username} to @{actual}. "
                "Refusing to download a different account.",
                expected=True,
            )
        if user.get("is_private") and not user.get("followed_by_viewer"):
            self.report_warning(
                f"@{actual} is private. Only posts this login can already see will download."
            )
        return user_id, actual

    def _entry(self, media, username, mode, *, from_clips=False):
        info = attach_images(
            self._extract_product(media, get_comments=False),
            media,
            images=(mode == "all"),
            split_folders=True,
            playlist_id=username,
            video_folder=_VIDEO_FOLDER,
            image_folder=_IMAGE_FOLDER,
            extractor=(self.IE_NAME, self.ie_key()),
            reel_only=(mode == "reels"),
            assume_reels=from_clips,
        )
        if isinstance(info, dict) and info.get("_type") == "playlist":
            if not info.get("entries"):
                return None
            keep_every_slide(self._downloader)
        if (
            isinstance(info, dict)
            and info.get("_type") != "playlist"
            and not info.get("formats")
        ):
            return None
        return info

    def _account_entries(self, user_id, username, mode):
        seen = set()
        scanned = 0
        matched = 0
        sources = []
        if mode != "reels":
            sources.append((False, "posts", self._paginate_feed(user_id, username)))
        sources.append((True, "reels", self._paginate_clips(user_id, username)))
        for from_clips, label, pages in sources:
            for page in pages:
                for media in iter_media(page):
                    scanned += 1
                    chosen = prepare_account_media(media, mode, from_clips=from_clips)
                    if chosen is None:
                        continue
                    key = _media_key(chosen)
                    if not key or key in seen:
                        continue
                    seen.add(key)
                    info = self._entry(chosen, username, mode, from_clips=from_clips)
                    if info is None:
                        continue
                    matched += 1
                    yield info
                self.to_screen(
                    f"@{username} {label}: {matched} matched of {scanned} posts so far ({mode})"
                )
        if scanned and not matched:
            raise ExtractorError(
                f"Found {scanned} posts from @{username} and none matched include={mode}. "
                "Retry with INCLUDE=videos or INCLUDE=all.",
                expected=True,
            )
        if not scanned:
            self.report_warning(f"No posts returned for @{username}.")

    def _real_extract(self, url):
        match = self._match_valid_url(url)
        requested = match.group("id")
        tab = match.group("tab")
        mode = self._include_mode(tab)
        if not self._is_logged_in:
            raise ExtractorError(
                "Instagram account posts need a Netscape cookies.txt exported while logged in "
                "to instagram.com (sessionid, csrftoken, and ds_user_id). "
                "--cookies-from-browser does not work inside this container: "
                "there is no browser and no macOS keychain.",
                expected=True,
            )
        if not self._get_cookies(self._BASE_URL).get("csrftoken"):
            self.report_warning(
                "cookies.txt has sessionid but no csrftoken. Export cookies again from an instagram.com tab."
            )
        user_id, username = self._lookup_user(requested)
        return self.playlist_result(
            self._account_entries(user_id, username, mode),
            playlist_id=username,
            playlist_title=_VIDEO_FOLDER,
        )
