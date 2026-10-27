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


def _video_entry(entry_id, url):
    return {
        'id': entry_id,
        'uploader': 'someone',
        'formats': [{
            'url': url,
            'ext': 'mp4',
            'vcodec': 'avc1',
            'acodec': 'aac',
            'format_id': '0',
        }],
    }


def _photo_entry(entry_id, candidates):
    return attach_images(
        {'id': entry_id, 'uploader': 'someone', 'formats': []},
        {'media_type': 1, 'image_versions2': {'candidates': candidates}},
        images=True,
        split_folders=True,
        playlist_id='ada',
    )


def _carousel_entry():
    return attach_images(
        {
            '_type': 'playlist',
            'id': 'CAR',
            'title': 'Post by someone',
            'entries': [
                _video_entry('SLIDEV', 'https://cdn.example/s.mp4'),
                {'id': 'SLIDEP', 'uploader': 'someone', 'formats': []},
            ],
        },
        {
            'media_type': 8,
            'carousel_media': [
                {'media_type': 2, 'product_type': 'feed'},
                {'media_type': 1, 'image_versions2': {'candidates': [
                    {'url': 'https://cdn.example/slide.jpg', 'width': 640, 'height': 640},
                ]}},
            ],
        },
        images=True,
        split_folders=True,
        playlist_id='ada',
    )


def _download_paths(entries, playlist_title='saved videos'):
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import make_archive_id

    playlist = {
        '_type': 'playlist',
        'id': 'ada',
        'title': playlist_title,
        'extractor': 'instagram:saved',
        'extractor_key': 'InstagramSaved',
        'entries': entries,
    }
    ydl = YoutubeDL({
        'quiet': True,
        'no_warnings': True,
        'outtmpl': {
            'default': '/downloads/instagram/%(playlist_id)s/%(playlist_title,saved)s/%(uploader|unknown)s - %(id)s.%(ext)s',
        },
    })
    result = ydl.process_ie_result(playlist, download=False)
    paths = []

    def walk(items):
        for item in items or []:
            if not item:
                continue
            if item.get('_type') == 'playlist':
                walk(item.get('entries'))
                continue
            paths.append(ydl.prepare_filename(item))
            archive_id = make_archive_id(item.get('extractor_key'), item.get('id'))
            if archive_id != f'instagramsaved {item.get("id")}':
                raise AssertionError(archive_id)

    walk(result.get('entries'))
    return paths


def _saved_paths(entries):
    return _download_paths(entries, playlist_title='saved videos')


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

    def test_missing_candidates_do_not_raise(self):
        self.assertEqual(image_formats({'image_versions2': None}), [])
        self.assertEqual(image_formats({}), [])

    def test_default_selector_keeps_the_largest_photo(self):
        from yt_dlp import YoutubeDL

        # Largest candidate is first. A selector that only reverses the list
        # would keep the small file; the real default selector must not.
        media = {'media_type': 1, 'image_versions2': {'candidates': [
            {'url': 'https://cdn.example/large.webp?stp=1', 'width': 1080, 'height': 1350},
            {'url': 'https://cdn.example/small.jpg', 'width': 150, 'height': 150},
        ]}}
        info = attach_images({'id': 'abc', 'formats': []}, media)
        info['extractor'] = 'instagram:saved'
        info['extractor_key'] = 'InstagramSaved'
        self.assertNotIn('vcodec', info['formats'][0])
        self.assertNotIn('acodec', info['formats'][0])
        ydl = YoutubeDL({'quiet': True, 'no_warnings': True})
        selected = ydl.process_ie_result(info, download=False)
        self.assertEqual(selected['url'], 'https://cdn.example/large.webp?stp=1')
        self.assertEqual(selected['ext'], 'webp')

    def test_video_only_carousel_drops_photo_slides(self):
        carousel = attach_images(
            {
                '_type': 'playlist',
                'id': 'CAR',
                'title': 'Post by someone',
                'entries': [
                    _video_entry('SLIDEV', 'https://cdn.example/s.mp4'),
                    {'id': 'SLIDEP', 'uploader': 'someone', 'formats': []},
                ],
            },
            {
                'media_type': 8,
                'carousel_media': [
                    {'media_type': 2, 'product_type': 'clips'},
                    {'media_type': 1, 'image_versions2': {'candidates': [
                        {'url': 'https://cdn.example/slide.jpg', 'width': 640, 'height': 640},
                    ]}},
                ],
            },
            images=False,
            split_folders=True,
            playlist_id='ada',
        )
        self.assertEqual([entry['id'] for entry in carousel['entries']], ['SLIDEV'])
        self.assertEqual(carousel['entries'][0]['playlist_title'], 'saved videos')

    def test_video_only_include_does_not_attach_a_photo(self):
        media = {'media_type': 1, 'image_versions2': {'candidates': [
            {'url': 'https://cdn.example/a.jpg', 'width': 10, 'height': 10},
        ]}}
        info = attach_images(
            {'id': 'p', 'formats': []},
            media,
            images=False,
            split_folders=True,
            playlist_id='ada',
        )
        self.assertFalse(info['formats'])
        self.assertEqual(info['playlist_title'], 'saved images')

    def test_one_saved_run_splits_videos_and_images(self):
        video = attach_images(
            _video_entry('VID', 'https://cdn.example/v.mp4'),
            {'media_type': 2, 'product_type': 'clips'},
            images=True,
            split_folders=True,
            playlist_id='ada',
        )
        self.assertEqual(video['playlist_title'], 'saved videos')
        self.assertEqual(video['formats'][0]['url'], 'https://cdn.example/v.mp4')
        paths = _saved_paths([
            video,
            _photo_entry('PIC', [
                {'url': 'https://cdn.example/small.jpg', 'width': 150, 'height': 150},
                {'url': 'https://cdn.example/large.webp?stp=1', 'width': 1080, 'height': 1080},
            ]),
            _carousel_entry(),
        ])
        self.assertEqual(paths, [
            '/downloads/instagram/ada/saved videos/someone - VID.mp4',
            '/downloads/instagram/ada/saved images/someone - PIC.webp',
            '/downloads/instagram/ada/saved videos/someone - SLIDEV.mp4',
            '/downloads/instagram/ada/saved images/someone - SLIDEP.jpg',
        ])

    def test_collection_keeps_its_own_folder(self):
        photo = attach_images(
            {'id': 'PIC', 'uploader': 'someone', 'formats': []},
            {'media_type': 1, 'image_versions2': {'candidates': [
                {'url': 'https://cdn.example/trip.jpg', 'width': 800, 'height': 800},
            ]}},
            images=True,
            folder_title='Trips',
            playlist_id='ada',
        )
        video = attach_images(
            _video_entry('VID', 'https://cdn.example/v.mp4'),
            {'media_type': 2, 'product_type': 'feed'},
            images=True,
            folder_title='Trips',
            playlist_id='ada',
        )
        paths = _download_paths([video, photo], playlist_title='Trips')
        self.assertEqual(paths, [
            '/downloads/instagram/ada/Trips/someone - VID.mp4',
            '/downloads/instagram/ada/Trips/someone - PIC.jpg',
        ])

    def test_archived_video_stays_put_and_a_new_photo_downloads(self):
        import tempfile

        from yt_dlp import YoutubeDL

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video_src = root / 'clip.mp4'
            photo_src = root / 'shot.webp'
            video_src.write_bytes(b'already-saved-video')
            photo_src.write_bytes(b'RIFFxxxxWEBPFAKE')
            archive = root / 'archive.txt'
            archive.write_text('instagramsaved VID\n', encoding='utf-8')
            video = attach_images(
                {
                    'id': 'VID',
                    'uploader': 'someone',
                    'formats': [{
                        'url': video_src.as_uri(),
                        'ext': 'mp4',
                        'vcodec': 'avc1',
                        'acodec': 'aac',
                        'format_id': '0',
                    }],
                },
                {'media_type': 2, 'product_type': 'clips'},
                images=True,
                split_folders=True,
                playlist_id='ada',
            )
            photo = attach_images(
                {'id': 'PIC', 'uploader': 'someone', 'formats': []},
                {'media_type': 1, 'image_versions2': {'candidates': [
                    {'url': photo_src.as_uri(), 'width': 800, 'height': 800},
                ]}},
                images=True,
                split_folders=True,
                playlist_id='ada',
            )
            out = root / 'downloads'
            YoutubeDL({
                'quiet': True,
                'no_warnings': True,
                'noprogress': True,
                'enable_file_urls': True,
                'download_archive': str(archive),
                'outtmpl': {
                    'default': str(out / '%(playlist_id)s/%(playlist_title)s/%(uploader)s - %(id)s.%(ext)s'),
                },
            }).process_ie_result({
                '_type': 'playlist',
                'id': 'ada',
                'title': 'saved videos',
                'extractor': 'instagram:saved',
                'extractor_key': 'InstagramSaved',
                'entries': [video, photo],
            }, download=True)
            self.assertFalse((out / 'ada/saved videos/someone - VID.mp4').exists())
            written = out / 'ada/saved images/someone - PIC.webp'
            self.assertEqual(written.read_bytes(), photo_src.read_bytes())
            recorded = archive.read_text(encoding='utf-8').splitlines()
            self.assertIn('instagramsaved VID', recorded)
            self.assertIn('instagramsaved PIC', recorded)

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
