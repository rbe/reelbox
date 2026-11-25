import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server" / "plugins" / "instagram-saved"))

from yt_dlp.extractor.instagram import InstagramIE, InstagramUserIE  # noqa: E402
from yt_dlp.utils import ExtractorError  # noqa: E402
from yt_dlp_plugins.extractor.instagram_account import (  # noqa: E402
    InstagramAccountIE,
    _mark_clip,
    prepare_account_media,
)
from yt_dlp_plugins.extractor.instagram_saved import attach_images  # noqa: E402


def _api_photo(pk, url):
    return {
        "pk": pk,
        "media_type": 1,
        "image_versions2": {
            "candidates": [
                {"url": url, "width": 1080, "height": 1080},
            ]
        },
        "user": {"username": "nasa", "pk": 9, "full_name": "NASA"},
    }


def _api_video(pk, url, product_type="feed"):
    return {
        "pk": pk,
        "media_type": 2,
        "product_type": product_type,
        "video_versions": [
            {
                "url": url,
                "width": 720,
                "height": 1280,
                "type": 101,
            }
        ],
        "user": {"username": "nasa", "pk": 9, "full_name": "NASA"},
    }


class LoggedIn(InstagramAccountIE):
    @property
    def _is_logged_in(self):
        return True


def _ydl(include=None):
    from yt_dlp import YoutubeDL

    params = {"quiet": True, "no_warnings": True}
    if include:
        params["extractor_args"] = {"instagramaccount": {"include": [include]}}
    return YoutubeDL(params)


def _ie(include=None):
    return LoggedIn(_ydl(include))


class RegistrationTests(unittest.TestCase):
    def test_plugin_is_discovered_for_the_reels_tab(self):
        """id: ADR-0006"""
        from yt_dlp import YoutubeDL

        with YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
            reels = [
                ie
                for ie in ydl._ies.values()
                if ie.suitable("https://www.instagram.com/nasa/reels/")
                and ie.IE_NAME != "generic"
            ]
            profile = [
                ie
                for ie in ydl._ies.values()
                if ie.suitable("https://www.instagram.com/nasa/")
                and ie.IE_NAME != "generic"
            ]
            single = [
                ie
                for ie in ydl._ies.values()
                if ie.suitable("https://www.instagram.com/reel/Cabc123/")
                and ie.IE_NAME != "generic"
            ]
        self.assertTrue(any(ie.IE_NAME == "instagram:account" for ie in reels))
        self.assertFalse(any(ie.IE_NAME == "instagram:account" for ie in profile))
        self.assertFalse(any(ie.IE_NAME == "instagram:account" for ie in single))
        self.assertTrue(any(ie.IE_NAME == "instagram:user" for ie in profile))
        self.assertTrue(any(ie.IE_NAME == "Instagram" for ie in single))


class UrlTests(unittest.TestCase):
    def test_posts_and_reels_tabs_match(self):
        """id: ADR-0003"""
        for url in (
            "https://www.instagram.com/nasa/reels/",
            "https://www.instagram.com/nasa/reels",
            "https://www.instagram.com/nasa/posts/",
            "https://instagram.com/ada.lovelace/posts/?hl=en",
            "https://www.instagram.com/nasa/reels/#grid",
        ):
            self.assertTrue(InstagramAccountIE.suitable(url), url)
            self.assertFalse(InstagramUserIE.suitable(url), url)

    def test_other_instagram_urls_are_left_alone(self):
        """id: ADR-0003"""
        for url in (
            "https://www.instagram.com/nasa/",
            "https://www.instagram.com/nasa/saved/",
            "https://www.instagram.com/nasa/saved/all-posts/",
            "https://www.instagram.com/reel/Cabc123/",
            "https://www.instagram.com/p/Cabc123/",
            "https://www.instagram.com/nasa/reel/Cabc123/",
            "https://www.instagram.com/reels/Cabc123/",
            "https://www.instagram.com/p/posts/",
            "https://www.instagram.com/stories/nasa/",
            "https://www.instagram.com/../reels/",
            "https://example.com/nasa/reels/",
        ):
            self.assertFalse(InstagramAccountIE.suitable(url), url)

    def test_a_single_reel_stays_on_the_post_extractor(self):
        """id: ADR-0003"""
        url = "https://www.instagram.com/reel/Cabc123/"
        self.assertTrue(InstagramIE.suitable(url))
        self.assertFalse(InstagramAccountIE.suitable(url))

    def test_groups(self):
        """id: ADR-0003"""
        match = InstagramAccountIE._match_valid_url(
            "https://www.instagram.com/nasa/reels/?hl=en"
        )
        self.assertEqual(match.group("id"), "nasa")
        self.assertEqual(match.group("tab"), "reels")


class FilterTests(unittest.TestCase):
    def test_reels_keep_clips_only(self):
        """id: ADR-0003"""
        reel = _api_video(1, "https://cdn.example/r.mp4", "clips")
        feed = _api_video(2, "https://cdn.example/f.mp4", "feed")
        photo = _api_photo(3, "https://cdn.example/p.jpg")
        self.assertEqual(prepare_account_media(reel, "reels")["pk"], 1)
        self.assertIsNone(prepare_account_media(feed, "reels"))
        self.assertIsNone(prepare_account_media(photo, "reels"))
        self.assertIsNone(prepare_account_media(photo, "reels", from_clips=True))

    def test_clips_tab_without_product_type_counts_as_a_reel(self):
        """id: ADR-0003"""
        bare = _api_video(4, "https://cdn.example/b.mp4", product_type="")
        bare["product_type"] = ""
        self.assertIsNone(prepare_account_media(bare, "reels"))
        kept = prepare_account_media(bare, "reels", from_clips=True)
        self.assertEqual(kept["product_type"], "clips")
        self.assertIs(prepare_account_media(bare, "videos", from_clips=True)["pk"], 4)

    def test_mark_clip_does_not_turn_a_photo_into_a_reel(self):
        """id: ADR-0003"""
        photo = _mark_clip(_api_photo(5, "https://cdn.example/p.jpg"))
        self.assertNotEqual(photo.get("product_type"), "clips")

    def test_videos_skip_photos_and_all_keeps_them(self):
        """id: ADR-0003"""
        photo = _api_photo(6, "https://cdn.example/p.jpg")
        video = _api_video(7, "https://cdn.example/v.mp4")
        self.assertIsNone(prepare_account_media(photo, "videos"))
        self.assertEqual(prepare_account_media(video, "videos")["pk"], 7)
        self.assertEqual(prepare_account_media(photo, "all")["pk"], 6)


class ExtractTests(unittest.TestCase):
    def test_reels_reads_the_reels_tab_only(self):
        """id: ADR-0003"""
        ie = _ie("reels")
        calls = []

        def feed(*_args, **_kwargs):
            calls.append("feed")
            return iter([])

        def clips(*_args, **_kwargs):
            calls.append("clips")
            return iter(
                [
                    {
                        "items": [
                            {
                                "media": _api_video(
                                    11, "https://cdn.example/r.mp4", "clips"
                                )
                            }
                        ]
                    }
                ]
            )

        ie._lookup_user = lambda username: ("42", username)
        ie._paginate_feed = feed
        ie._paginate_clips = clips
        result = ie._real_extract("https://www.instagram.com/nasa/reels/")
        entries = list(result["entries"])
        self.assertEqual(calls, ["clips"])
        self.assertEqual(result["id"], "nasa")
        self.assertEqual(entries[0]["playlist_title"], "videos")
        self.assertEqual(entries[0]["playlist_id"], "nasa")
        self.assertTrue(entries[0]["formats"][0]["url"].endswith(".mp4"))

    def test_videos_skip_photos_and_duplicate_reels(self):
        """id: ADR-0003"""
        ie = _ie("videos")
        reel = _api_video(21, "https://cdn.example/r.mp4", "clips")
        ie._lookup_user = lambda username: ("42", "nasa")
        ie._paginate_feed = lambda *_a, **_k: iter(
            [
                {
                    "items": [
                        {"media": _api_photo(20, "https://cdn.example/p.jpg")},
                        {"media": _api_video(22, "https://cdn.example/f.mp4")},
                        {"media": reel},
                    ]
                }
            ]
        )
        ie._paginate_clips = lambda *_a, **_k: iter([{"items": [{"media": reel}]}])
        result = ie._real_extract("https://www.instagram.com/nasa/posts/")
        entries = [item for item in result["entries"] if item]
        self.assertEqual(len(entries), 2)
        self.assertEqual({item["playlist_title"] for item in entries}, {"videos"})
        self.assertTrue(
            all(item["formats"][0]["url"].endswith(".mp4") for item in entries)
        )

    def test_all_splits_videos_and_images(self):
        """id: ADR-0003"""
        ie = _ie("all")
        ie._lookup_user = lambda username: ("42", "NASA")
        ie._paginate_feed = lambda *_a, **_k: iter(
            [
                {
                    "items": [
                        {"media": _api_video(31, "https://cdn.example/v.mp4", "clips")},
                        {"media": _api_photo(32, "https://cdn.example/p.jpg")},
                    ]
                }
            ]
        )
        ie._paginate_clips = lambda *_a, **_k: iter([{"items": []}])
        result = ie._real_extract("https://www.instagram.com/NASA/posts/")
        entries = list(result["entries"])
        self.assertEqual(result["id"], "NASA")
        self.assertEqual(
            [item["playlist_title"] for item in entries],
            ["videos", "images"],
        )
        self.assertTrue(all(item["playlist_id"] == "NASA" for item in entries))

    def test_none_matched_is_an_error(self):
        """id: ADR-0003"""
        ie = _ie("reels")
        ie._lookup_user = lambda username: ("42", username)
        ie._paginate_clips = lambda *_a, **_k: iter(
            [
                {
                    "items": [
                        {"media": _api_photo(41, "https://cdn.example/p.jpg")},
                    ]
                }
            ]
        )
        with self.assertRaises(ExtractorError) as caught:
            list(ie._real_extract("https://www.instagram.com/nasa/reels/")["entries"])
        self.assertIn("include=reels", str(caught.exception))

    def test_carousel_slides_go_to_videos_and_images(self):
        """id: ADR-0003"""
        ydl = _ydl("all")
        ie = LoggedIn(ydl)
        carousel = {
            "pk": 9100000,
            "media_type": 8,
            "product_type": "carousel_container",
            "user": {"username": "nasa", "pk": 9, "full_name": "NASA"},
            "carousel_media": [
                _api_photo(9100001, "https://cdn.example/1.jpg"),
                _api_video(9100002, "https://cdn.example/2.mp4"),
            ],
        }
        ydl.params["playlistend"] = 2
        info = ie._entry(carousel, "nasa", "all")
        self.assertIsNone(ydl.params.get("playlistend"))
        self.assertEqual(
            [entry["playlist_title"] for entry in info["entries"]],
            ["images", "videos"],
        )
        self.assertTrue(
            all(entry["playlist_id"] == "nasa" for entry in info["entries"])
        )
        self.assertEqual(info["extractor"], "instagram:account")
        self.assertEqual(info["extractor_key"], "InstagramAccount")

    def test_reels_mode_drops_feed_video_slides(self):
        """id: ADR-0003"""
        ie = _ie("reels")
        bare = {
            "pk": 9300003,
            "media_type": 2,
            "video_versions": [
                {
                    "url": "https://cdn.example/bare.mp4",
                    "width": 720,
                    "height": 1280,
                    "type": 101,
                }
            ],
        }
        carousel = {
            "pk": 9300000,
            "media_type": 8,
            "product_type": "carousel_container",
            "user": {"username": "nasa", "pk": 9, "full_name": "NASA"},
            "carousel_media": [
                _api_video(9300001, "https://cdn.example/reel.mp4", "clips"),
                _api_video(9300002, "https://cdn.example/feed.mp4", "feed"),
                bare,
            ],
        }
        info = ie._entry(carousel, "nasa", "reels", from_clips=True)
        urls = [entry["formats"][0]["url"] for entry in info["entries"]]
        self.assertTrue(any(url.endswith("reel.mp4") for url in urls), urls)
        self.assertTrue(any(url.endswith("bare.mp4") for url in urls), urls)
        self.assertFalse(any(url.endswith("feed.mp4") for url in urls), urls)
        strict = ie._entry(carousel, "nasa", "reels")
        strict_urls = [entry["formats"][0]["url"] for entry in strict["entries"]]
        self.assertEqual(strict_urls, ["https://cdn.example/reel.mp4"])

    def test_video_mode_drops_photo_slides(self):
        """id: ADR-0003"""
        ie = _ie("videos")
        carousel = {
            "pk": 9200000,
            "media_type": 8,
            "product_type": "carousel_container",
            "user": {"username": "nasa", "pk": 9, "full_name": "NASA"},
            "carousel_media": [
                _api_photo(9200001, "https://cdn.example/p.jpg"),
                _api_video(9200002, "https://cdn.example/a.mp4"),
            ],
        }
        info = ie._entry(carousel, "nasa", "videos")
        self.assertEqual(
            [entry["playlist_title"] for entry in info["entries"]], ["videos"]
        )
        self.assertTrue(info["entries"][0]["formats"][0]["url"].endswith(".mp4"))

    def test_saved_folder_names_stay_the_default(self):
        """id: ADR-0003"""
        info = attach_images(
            {
                "id": "VID",
                "formats": [{"url": "https://cdn.example/v.mp4", "ext": "mp4"}],
            },
            {"media_type": 2, "product_type": "clips"},
            split_folders=True,
        )
        self.assertEqual(info["playlist_title"], "saved videos")

    def test_lookup_refuses_a_different_account(self):
        """id: ADR-0003"""
        ie = _ie()

        def fake(_url, _video_id, **_kwargs):
            return {"data": {"user": {"id": "5", "username": "other"}}}

        ie._download_json = fake
        with self.assertRaises(ExtractorError) as caught:
            ie._lookup_user("nasa")
        self.assertIn("@other", str(caught.exception))

    def test_lookup_requires_a_numeric_id(self):
        """id: ADR-0003"""
        ie = _ie()
        ie._download_json = lambda *_a, **_k: {"data": {"user": {"username": "nasa"}}}
        with self.assertRaises(ExtractorError):
            ie._lookup_user("nasa")

    def test_reels_request_posts_to_the_clips_endpoint(self):
        """id: ADR-0003"""
        ie = _ie()
        seen = {}

        def fake(url, _video_id, **kwargs):
            seen["url"] = url
            seen["data"] = kwargs.get("data")
            return {"items": [], "paging_info": {"more_available": False}}

        ie._download_json = fake
        self.assertEqual(
            list(ie._paginate_clips("42", "nasa")),
            [
                {"items": [], "paging_info": {"more_available": False}},
            ],
        )
        self.assertIn("/clips/user/", seen["url"])
        self.assertIn(b"target_user_id=42", seen["data"])
        self.assertNotIn(b"max_id=", seen["data"])

    def test_clips_pagination_sends_the_next_cursor(self):
        """id: ADR-0003"""
        ie = _ie()
        bodies = []

        def fake(_url, _video_id, **kwargs):
            bodies.append(kwargs.get("data"))
            if len(bodies) == 1:
                return {
                    "items": [],
                    "paging_info": {"more_available": True, "max_id": "cursor-2"},
                }
            return {"items": [], "paging_info": {"more_available": False}}

        ie._download_json = fake
        self.assertEqual(len(list(ie._paginate_clips("42", "nasa"))), 2)
        self.assertIn(b"max_id=cursor-2", bodies[1])

    def test_posts_request_reads_that_users_feed(self):
        """id: ADR-0003"""
        ie = _ie()
        seen = {}

        def fake(url, _video_id, **kwargs):
            seen["url"] = url
            seen["query"] = kwargs.get("query")
            return {"items": [], "more_available": False}

        ie._download_json = fake
        list(ie._paginate_feed("42", "nasa"))
        self.assertIn("/feed/user/42/", seen["url"])
        self.assertEqual(seen["query"].get("count"), 12)

    def test_bad_include_is_rejected(self):
        """id: ADR-0003"""
        ie = _ie("memes")
        with self.assertRaises(ExtractorError):
            ie._include_mode("posts")

    def test_paths_and_archive_ids(self):
        """id: ADR-0003"""
        from yt_dlp import YoutubeDL
        from yt_dlp.utils import make_archive_id

        ie = _ie("all")
        video = ie._entry(
            _api_video(51, "https://cdn.example/v.mp4", "clips"), "nasa", "all"
        )
        photo = ie._entry(_api_photo(52, "https://cdn.example/p.jpg"), "nasa", "all")
        playlist = {
            "_type": "playlist",
            "id": "nasa",
            "title": "videos",
            "extractor": InstagramAccountIE.IE_NAME,
            "extractor_key": InstagramAccountIE.ie_key(),
            "entries": [video, photo],
        }
        ydl = YoutubeDL(
            {
                "quiet": True,
                "no_warnings": True,
                "outtmpl": {
                    "default": "/downloads/instagram/%(playlist_id)s/%(playlist_title|videos)s/%(uploader|unknown)s - %(id)s.%(ext)s",
                },
            }
        )
        result = ydl.process_ie_result(playlist, download=False)

        def walk(items):
            for item in items or []:
                if not item:
                    continue
                if item.get("_type") == "playlist":
                    yield from walk(item.get("entries"))
                    continue
                yield item

        saved = list(walk(result.get("entries")))
        paths = [ydl.prepare_filename(item) for item in saved]
        self.assertEqual(
            paths,
            [
                f"/downloads/instagram/nasa/videos/NASA - {saved[0]['id']}.mp4",
                f"/downloads/instagram/nasa/images/NASA - {saved[1]['id']}.jpg",
            ],
        )
        self.assertEqual(
            [
                make_archive_id(item.get("extractor_key"), item.get("id"))
                for item in saved
            ],
            [f"instagramaccount {item['id']}" for item in saved],
        )
        self.assertNotIn("saved videos", "\n".join(paths))
        self.assertNotIn("saved images", "\n".join(paths))

    def test_archive_skips_a_repeated_id(self):
        """id: ADR-0003"""
        import tempfile

        from yt_dlp import YoutubeDL

        ie = _ie("reels")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "clip.mp4"
            source.write_bytes(b"already-there")
            video = ie._entry(
                _api_video(61, "https://cdn.example/v.mp4", "clips"), "nasa", "reels"
            )
            video["formats"][0]["url"] = source.as_uri()
            video["formats"][0]["ext"] = "mp4"
            archive = root / "archive.txt"
            archive.write_text(f"instagramaccount {video['id']}\n", encoding="utf-8")
            out = root / "downloads"
            YoutubeDL(
                {
                    "quiet": True,
                    "no_warnings": True,
                    "noprogress": True,
                    "enable_file_urls": True,
                    "download_archive": str(archive),
                    "outtmpl": {
                        "default": str(
                            out
                            / "%(playlist_id)s/%(playlist_title|videos)s/%(uploader|unknown)s - %(id)s.%(ext)s"
                        ),
                    },
                }
            ).process_ie_result(
                {
                    "_type": "playlist",
                    "id": "nasa",
                    "title": "videos",
                    "extractor": InstagramAccountIE.IE_NAME,
                    "extractor_key": InstagramAccountIE.ie_key(),
                    "entries": [video],
                },
                download=True,
            )
            self.assertFalse((out / "nasa" / "videos").exists())
            self.assertIn(
                f"instagramaccount {video['id']}", archive.read_text(encoding="utf-8")
            )

    def test_video_match_filter_drops_a_photo(self):
        """id: ADR-0003"""
        import tempfile

        from yt_dlp import YoutubeDL
        from yt_dlp.utils import match_filter_func

        ie = _ie("all")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video_src = root / "clip.mp4"
            photo_src = root / "shot.jpg"
            video_src.write_bytes(b"video-bytes")
            photo_src.write_bytes(b"photo-bytes")
            video = ie._entry(
                _api_video(71, "https://cdn.example/v.mp4"), "nasa", "all"
            )
            photo = ie._entry(
                _api_photo(72, "https://cdn.example/p.jpg"), "nasa", "all"
            )
            video["formats"][0]["url"] = video_src.as_uri()
            video["formats"][0]["ext"] = "mp4"
            photo["formats"][0]["url"] = photo_src.as_uri()
            photo["formats"][0]["ext"] = "jpg"
            out = root / "downloads"
            archive = root / "archive.txt"
            YoutubeDL(
                {
                    "quiet": True,
                    "no_warnings": True,
                    "noprogress": True,
                    "enable_file_urls": True,
                    "download_archive": str(archive),
                    "match_filter": match_filter_func(
                        "ext ~= (?i)^(mp4|m4v|mov|mkv|webm|avi|mpeg|mpg)$"
                    ),
                    "outtmpl": {
                        "default": str(
                            out / "%(playlist_title|videos)s/%(id)s.%(ext)s"
                        ),
                    },
                }
            ).process_ie_result(
                {
                    "_type": "playlist",
                    "id": "nasa",
                    "title": "videos",
                    "extractor": "instagram:account",
                    "extractor_key": "InstagramAccount",
                    "entries": [video, photo],
                },
                download=True,
            )
            self.assertTrue((out / "videos" / f"{video['id']}.mp4").is_file())
            self.assertFalse((out / "images" / f"{photo['id']}.jpg").exists())
            self.assertFalse(any(path.suffix == ".jpg" for path in out.rglob("*")))
            recorded = archive.read_text(encoding="utf-8")
            self.assertIn(f"instagramaccount {video['id']}", recorded)
            self.assertNotIn(f"instagramaccount {photo['id']}", recorded)


if __name__ == "__main__":
    unittest.main()
