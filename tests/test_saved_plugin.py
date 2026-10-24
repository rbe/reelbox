import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'plugins' / 'instagram-saved'))

from yt_dlp_plugins.extractor.instagram_saved import (  # noqa: E402
    InstagramSavedIE,
    attach_images,
    image_formats,
    iter_media,
    media_matches,
    safe_label,
)


class UrlTests(unittest.TestCase):
    def assert_saved(self, url):
        self.assertTrue(InstagramSavedIE.suitable(url), url)

    def assert_not_saved(self, url):
        self.assertFalse(InstagramSavedIE.suitable(url), url)

    def test_saved_urls(self):
        for url in (
            'https://www.instagram.com/ada/saved/',
            'https://www.instagram.com/ada/saved',
            'https://instagram.com/ada/saved/all-posts/',
            'https://www.instagram.com/ada/saved/all-posts',
            'https://www.instagram.com/ada/saved/collections',
            'https://www.instagram.com/ada/saved/collections/',
            'https://www.instagram.com/ada/saved/My-Reels/18193180909365478/',
            'https://www.instagram.com/ada/saved/My-Reels/18193180909365478?hl=en',
            'https://www.instagram.com/ada.lovelace/saved/My%20Reels/1819/',
        ):
            self.assert_saved(url)

    def test_other_instagram_urls_are_left_alone(self):
        for url in (
            'https://www.instagram.com/ada/',
            'https://www.instagram.com/reel/Cabc123/',
            'https://www.instagram.com/p/Cabc123/',
            'https://www.instagram.com/ada/reels/',
            'https://www.instagram.com/stories/ada/',
            'https://www.instagram.com/ada/saved/not-a-collection',
            'https://example.com/ada/saved/',
        ):
            self.assert_not_saved(url)

    def test_groups(self):
        match = InstagramSavedIE._match_valid_url(
            'https://www.instagram.com/ada/saved/My-Reels/1819/?hl=en')
        self.assertEqual(match.group('id'), 'ada')
        self.assertEqual(match.group('collection_name'), 'My-Reels')
        self.assertEqual(match.group('collection_id'), '1819')
        self.assertIsNone(match.group('list'))

        listed = InstagramSavedIE._match_valid_url(
            'https://www.instagram.com/ada/saved/collections/')
        self.assertEqual(listed.group('list'), 'collections')
        self.assertIsNone(listed.group('collection_id'))


class FilterTests(unittest.TestCase):
    def test_reels_are_clips_only(self):
        reel = {'media_type': 2, 'product_type': 'clips', 'pk': 1}
        feed_video = {'media_type': 2, 'product_type': 'feed', 'pk': 2}
        photo = {'media_type': 1, 'product_type': 'feed', 'pk': 3}
        self.assertTrue(media_matches(reel, 'reels'))
        self.assertFalse(media_matches(feed_video, 'reels'))
        self.assertFalse(media_matches(photo, 'reels'))
        self.assertTrue(media_matches(feed_video, 'videos'))
        self.assertFalse(media_matches(photo, 'videos'))
        self.assertTrue(media_matches(photo, 'all'))

    def test_carousel_with_a_reel_counts_as_reels(self):
        carousel = {
            'media_type': 8,
            'product_type': 'carousel_container',
            'carousel_media': [
                {'media_type': 1, 'product_type': 'feed'},
                {'media_type': 2, 'product_type': 'clips'},
            ],
        }
        self.assertTrue(media_matches(carousel, 'reels'))

    def test_photo_carousel_is_not_a_video(self):
        carousel = {
            'media_type': 8,
            'carousel_media': [
                {'media_type': 1},
                {'media_type': 1},
            ],
        }
        self.assertFalse(media_matches(carousel, 'videos'))
        self.assertTrue(media_matches(carousel, 'all'))

    def test_iter_media_unwraps_the_saved_feed_shape(self):
        page = {'items': [
            {'media': {'pk': 10, 'code': 'AAA'}},
            {'media_or_ad': {'pk': 11}},
            {'pk': 12},
            {'media': {'code': 'no-pk'}},
            'skip',
        ]}
        self.assertEqual([item['pk'] for item in iter_media(page)], [10, 11, 12])


class ImageTests(unittest.TestCase):
    def test_photo_becomes_a_format(self):
        media = {'image_versions2': {'candidates': [
            {'url': 'https://cdn.example/small.jpg', 'width': 150, 'height': 150},
            {'url': 'https://cdn.example/large.webp?stp=1', 'width': 1080, 'height': 1080},
        ]}}
        formats = image_formats(media)
        self.assertEqual(formats[0]['ext'], 'jpg')
        self.assertEqual(formats[1]['ext'], 'webp')
        self.assertEqual(formats[0]['http_headers']['Referer'], 'https://www.instagram.com/')
        attached = attach_images({'id': 'abc', 'formats': []}, media)
        self.assertEqual(len(attached['formats']), 2)

    def test_existing_video_formats_are_kept(self):
        info = {'formats': [{'url': 'https://cdn.example/video.mp4'}]}
        media = {'image_versions2': {'candidates': [{'url': 'https://cdn.example/a.jpg', 'width': 10}]}}
        self.assertEqual(attach_images(info, media)['formats'], info['formats'])

    def test_safe_label_strips_path_separators(self):
        self.assertEqual(safe_label('a/b:c'), 'a-b-c')
        self.assertEqual(safe_label('   '), 'saved')


class RegistrationTests(unittest.TestCase):
    def test_stock_instagram_extractor_does_not_claim_saved(self):
        from yt_dlp.extractor.instagram import InstagramIE

        self.assertFalse(InstagramIE.suitable('https://www.instagram.com/ada/saved/'))
        self.assertTrue(InstagramIE.suitable('https://www.instagram.com/reel/Cabc123/'))

    def test_plugin_is_discovered_and_does_not_steal_reels(self):
        from yt_dlp import YoutubeDL

        def matches(ie, url):
            try:
                return ie.suitable(url)
            except Exception:
                return False

        with YoutubeDL({'quiet': True, 'no_warnings': True}) as ydl:
            saved = [ie for ie in ydl._ies.values() if matches(ie, 'https://www.instagram.com/ada/saved/')]
            reel = [ie for ie in ydl._ies.values() if matches(ie, 'https://www.instagram.com/reel/Cabc123/')]
        self.assertTrue(any(ie.IE_NAME == 'instagram:saved' for ie in saved))
        self.assertFalse(any(ie.IE_NAME == 'instagram:saved' for ie in reel))
        self.assertTrue(any(ie.IE_NAME == 'Instagram' for ie in reel))


if __name__ == '__main__':
    unittest.main()
