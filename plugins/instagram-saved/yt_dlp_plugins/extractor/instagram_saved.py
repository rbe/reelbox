"""Logged-in Instagram saved posts, reels, and collections.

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

from yt_dlp.extractor.instagram import InstagramBaseIE
from yt_dlp.utils import (
    ExtractorError,
    filter_dict,
    int_or_none,
    traverse_obj,
)

_MAX_PAGES = 500
_INCLUDE_MODES = ('reels', 'videos', 'all')
_IMAGE_EXTS = ('jpeg', 'jpg', 'png', 'webp', 'heic')


def media_matches(media, mode):
    """Return whether one saved media object should be downloaded."""
    if not isinstance(media, dict):
        return False
    if mode == 'all':
        return True
    media_type = media.get('media_type')
    product = str(media.get('product_type') or '').lower()
    children = [child for child in (media.get('carousel_media') or []) if isinstance(child, dict)]
    if mode == 'reels':
        if product == 'clips':
            return True
        return any(str(child.get('product_type') or '').lower() == 'clips' for child in children)
    if mode != 'videos':
        raise ValueError(mode)
    if product == 'clips' or media_type == 2:
        return True
    if media_type == 8 and any(
        child.get('media_type') == 2 or str(child.get('product_type') or '').lower() == 'clips'
        for child in children
    ):
        return True
    return False


def image_formats(media):
    """Use the largest uploaded image when a saved post has no video."""
    formats = []
    candidates = media.get('image_versions2', {}).get('candidates') if isinstance(media, dict) else None
    if not isinstance(candidates, list):
        return formats
    for index, candidate in enumerate(candidates):
        if not isinstance(candidate, dict):
            continue
        url = candidate.get('url')
        if not isinstance(url, str) or not url:
            continue
        width = candidate.get('width')
        height = candidate.get('height')
        formats.append({
            'url': url,
            'width': width if isinstance(width, int) else None,
            'height': height if isinstance(height, int) else None,
            'ext': _image_ext(url),
            'vcodec': 'none',
            'acodec': 'none',
            'format_id': f'image-{width if isinstance(width, int) else index}',
            'http_headers': {'Referer': 'https://www.instagram.com/'},
        })
    return formats


def attach_images(info, media):
    """Fill empty formats on photo posts and photo slides."""
    if not isinstance(info, dict):
        return info
    info = dict(info)
    if info.get('_type') == 'playlist':
        sources = [item for item in (media.get('carousel_media') or []) if isinstance(item, dict)]
        entries = list(info.get('entries') or [])
        if len(entries) == len(sources):
            info['entries'] = [attach_images(entry, source) for entry, source in zip(entries, sources)]
        return info
    if info.get('formats'):
        return info
    formats = image_formats(media)
    if formats:
        info['formats'] = formats
    return info


def iter_media(page):
    for item in page.get('items') or []:
        if not isinstance(item, dict):
            continue
        media = item.get('media') if isinstance(item.get('media'), dict) else None
        if media is None and isinstance(item.get('media_or_ad'), dict):
            media = item['media_or_ad']
        if media is None and item.get('pk'):
            media = item
        if isinstance(media, dict) and media.get('pk'):
            yield media


def safe_label(text):
    cleaned = re.sub(r'[\x00-\x1f<>:"/\\|?*]+', '-', str(text or '')).strip(' .-')
    return (cleaned or 'saved')[:80]


def _image_ext(url):
    path = urllib.parse.urlparse(url).path.lower()
    for ext in _IMAGE_EXTS:
        if path.endswith('.' + ext):
            return 'jpg' if ext == 'jpeg' else ext
    return 'jpg'


class InstagramSavedIE(InstagramBaseIE):
    IE_NAME = 'instagram:saved'
    IE_DESC = 'Saved posts and reels of the logged-in Instagram account'
    _VALID_URL = r'''(?x)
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
    '''

    def _include_mode(self):
        mode = (self._configuration_arg('include', ['reels']) or ['reels'])[0]
        if mode not in _INCLUDE_MODES:
            raise ExtractorError(
                f'include={mode} is not valid. Use include=reels, include=videos, or include=all '
                '(--extractor-args "instagramsaved:include=videos").',
                expected=True,
            )
        return mode

    def _download_api(self, url, display_id, note, query=None, fatal=True):
        csrf = self._get_cookies(self._BASE_URL).get('csrftoken')
        headers = {
            **self._api_headers,
            'X-CSRFToken': csrf.value if csrf else '',
            'X-Requested-With': 'XMLHttpRequest',
            'Referer': f'{self._BASE_URL}{display_id}/saved/',
        }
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
                self.report_warning(f'{note} failed: {exc}')
                return None
            raise ExtractorError(
                f'{exc}. Export a fresh cookies.txt from a browser that is logged in to '
                'https://www.instagram.com, then wait before trying again. Instagram '
                'rate-limits this API and may checkpoint the account.',
                expected=True,
            ) from exc

    def _confirm_account(self, url_username):
        """The saved feed is the cookie's account, never the account named in the URL."""
        ds_user = self._get_cookies(self._BASE_URL).get('ds_user_id')
        user_id = ds_user.value if ds_user else ''
        if not user_id.isdigit():
            self.report_warning(
                'cookies.txt has no numeric ds_user_id cookie. The saved feed belongs to '
                'whichever account owns sessionid, which may not be the username in the URL.')
            return url_username
        info = self._download_api(
            f'{self._API_BASE_URL}/users/{user_id}/info/',
            url_username,
            note='Checking which account these cookies belong to',
            fatal=False,
        )
        if not isinstance(info, dict):
            self.report_warning(
                'Could not confirm the Instagram username for these cookies. '
                'Continuing with the logged-in account.')
            return url_username
        actual = traverse_obj(info, ('user', 'username', {str}))
        if not actual:
            self.report_warning(
                'Could not confirm the Instagram username for these cookies. '
                'Continuing with the logged-in account.')
            return url_username
        if actual.lower() != url_username.lower():
            raise ExtractorError(
                f'These cookies belong to @{actual}, but the URL is for @{url_username}. '
                f'Run it again with @{actual}. This feed cannot download someone else\'s saved posts.',
                expected=True,
            )
        return actual

    def _paginate(self, api_url, display_id, note_prefix):
        max_id = None
        seen = set()
        for page_num in itertools.count(1):
            page = self._download_api(
                api_url,
                display_id,
                note=f'Downloading {note_prefix} page {page_num}',
                query={'max_id': max_id} if max_id else {},
            )
            if not isinstance(page, dict):
                raise ExtractorError('Instagram returned an unexpected saved-feed response.', expected=True)
            status = page.get('status')
            if status and status != 'ok':
                message = page.get('message') or status
                if not isinstance(message, str):
                    message = str(message)
                raise ExtractorError(
                    f'Instagram rejected the saved feed ({message}). '
                    'Open instagram.com, finish any security check, and export cookies again.',
                    expected=True,
                )
            yield page
            if page_num >= _MAX_PAGES:
                if page.get('more_available'):
                    self.report_warning(f'Stopped after {_MAX_PAGES} pages of {note_prefix}.')
                return
            if not page.get('more_available'):
                return
            max_id = page.get('next_max_id')
            if not max_id or max_id in seen:
                return
            seen.add(str(max_id))

    def _collection_entries(self, username):
        count = 0
        for page in self._paginate(
            f'{self._API_BASE_URL}/collections/list/',
            username,
            'saved collections',
        ):
            for item in page.get('items') or []:
                if not isinstance(item, dict):
                    continue
                collection_id = str(item.get('collection_id') or '')
                name = str(item.get('collection_name') or 'collection')
                if not collection_id:
                    continue
                count += 1
                slug = safe_label(name).replace(' ', '-')
                yield {
                    '_type': 'url',
                    'url': f'https://www.instagram.com/{username}/saved/{slug}/{collection_id}/',
                    'ie_key': 'InstagramSaved',
                    'id': collection_id,
                    'title': name,
                    'playlist_count': int_or_none(item.get('collection_media_count')),
                }
        if count == 0:
            self.report_warning(
                'No named collections. All saved posts are still at '
                f'https://www.instagram.com/{username}/saved/all-posts/')

    def _saved_entries(self, username, collection_name, collection_id, mode):
        if collection_id:
            api_url = f'{self._API_BASE_URL}/feed/collection/{collection_id}/posts/'
            label = collection_name or collection_id
        else:
            api_url = f'{self._API_BASE_URL}/feed/saved/posts/'
            label = 'saved posts'
        scanned = 0
        matched = 0
        for page in self._paginate(api_url, username, label):
            for media in iter_media(page):
                scanned += 1
                if not media_matches(media, mode):
                    continue
                matched += 1
                yield attach_images(self._extract_product(media, get_comments=False), media)
            self.to_screen(f'{label}: {matched} matched of {scanned} saved posts so far ({mode})')
        if scanned and not matched:
            raise ExtractorError(
                f'Found {scanned} saved posts and none matched include={mode}. '
                'Retry with --extractor-args "instagramsaved:include=videos" or include=all.',
                expected=True,
            )
        if not scanned:
            self.report_warning(f'No saved posts returned for @{username}.')

    def _real_extract(self, url):
        match = self._match_valid_url(url)
        username = match.group('id')
        if not self._is_logged_in:
            raise ExtractorError(
                'Instagram saved posts are private to your account. '
                'Pass a Netscape cookies.txt exported while logged in to instagram.com '
                '(sessionid, csrftoken, and ds_user_id). '
                '--cookies-from-browser does not work inside this container: '
                'there is no browser and no macOS keychain.',
                expected=True)
        if not self._get_cookies(self._BASE_URL).get('csrftoken'):
            self.report_warning(
                'cookies.txt has sessionid but no csrftoken. Export cookies again from an instagram.com tab.')
        username = self._confirm_account(username)
        if match.group('list') == 'collections':
            return self.playlist_result(
                self._collection_entries(username),
                playlist_id=username,
                playlist_title='collections',
            )
        collection_name = match.group('collection_name')
        collection_id = match.group('collection_id')
        mode = self._include_mode()
        if collection_id:
            title = safe_label(urllib.parse.unquote(collection_name or collection_id))
        elif mode == 'reels':
            title = 'saved reels'
        elif mode == 'videos':
            title = 'saved videos'
        else:
            title = 'saved posts'
        return self.playlist_result(
            self._saved_entries(username, collection_name, collection_id, mode),
            playlist_id=username,
            playlist_title=title,
        )
