import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server" / "plugins" / "instagram-saved"))

from yt_dlp_plugins.extractor.instagram_saved import (  # noqa: E402
    InstagramSavedIE,
    attach_images,
    collection_names_match,
    collection_query_from_url,
    image_formats,
    iter_media,
    match_collection,
    media_matches,
    safe_label,
)


def _video_entry(entry_id, url):
    return {
        "id": entry_id,
        "uploader": "someone",
        "channel": "someone",
        "formats": [
            {
                "url": url,
                "ext": "mp4",
                "vcodec": "avc1",
                "acodec": "aac",
                "format_id": "0",
            }
        ],
    }


def _photo_entry(entry_id, candidates):
    return attach_images(
        {"id": entry_id, "uploader": "someone", "channel": "someone", "formats": []},
        {"media_type": 1, "image_versions2": {"candidates": candidates}},
        images=True,
        split_folders=True,
        playlist_id="ada",
    )


def _carousel_entry():
    return attach_images(
        {
            "_type": "playlist",
            "id": "CAR",
            "title": "Post by someone",
            "entries": [
                _video_entry("SLIDEV", "https://cdn.example/s.mp4"),
                {
                    "id": "SLIDEP",
                    "uploader": "someone",
                    "channel": "someone",
                    "formats": [],
                },
            ],
        },
        {
            "media_type": 8,
            "carousel_media": [
                {"media_type": 2, "product_type": "feed"},
                {
                    "media_type": 1,
                    "image_versions2": {
                        "candidates": [
                            {
                                "url": "https://cdn.example/slide.jpg",
                                "width": 640,
                                "height": 640,
                            },
                        ]
                    },
                },
            ],
        },
        images=True,
        split_folders=True,
        playlist_id="ada",
    )


def _download_paths(entries, playlist_title="saved videos", outtmpl=None):
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import make_archive_id

    playlist = {
        "_type": "playlist",
        "id": "ada",
        "title": playlist_title,
        "extractor": "instagram:saved",
        "extractor_key": "InstagramSaved",
        "entries": entries,
    }
    if outtmpl is None:
        outtmpl = (
            "/downloads/instagram/%(playlist_id)s/Posts by %(channel|unknown)s/"
            "%(playlist_title,saved)s/%(uploader|unknown)s - %(id)s.%(ext)s"
        )
    ydl = YoutubeDL(
        {
            "quiet": True,
            "no_warnings": True,
            "outtmpl": {
                "default": outtmpl,
            },
        }
    )
    result = ydl.process_ie_result(playlist, download=False)
    paths = []

    def walk(items):
        for item in items or []:
            if not item:
                continue
            if item.get("_type") == "playlist":
                walk(item.get("entries"))
                continue
            paths.append(ydl.prepare_filename(item))
            archive_id = make_archive_id(item.get("extractor_key"), item.get("id"))
            if archive_id != f"instagramsaved {item.get('id')}":
                raise AssertionError(archive_id)

    walk(result.get("entries"))
    return paths


def _saved_paths(entries):
    return _download_paths(entries, playlist_title="saved videos")


def _api_photo(pk, url):
    return {
        "pk": pk,
        "media_type": 1,
        "image_versions2": {
            "candidates": [
                {"url": url, "width": 1080, "height": 1080},
            ]
        },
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
    }


def _flat_entries(entries):
    flat = []
    for item in entries or []:
        if not item:
            continue
        if item.get("_type") == "playlist":
            flat.extend(_flat_entries(item.get("entries")))
            continue
        flat.append(item)
    return flat


class UrlTests(unittest.TestCase):
    def assert_saved(self, url):
        self.assertTrue(InstagramSavedIE.suitable(url), url)

    def assert_not_saved(self, url):
        self.assertFalse(InstagramSavedIE.suitable(url), url)

    def test_saved_urls(self):
        """id: ADR-0003"""
        for url in (
            "https://www.instagram.com/ada/saved/",
            "https://www.instagram.com/ada/saved",
            "https://instagram.com/ada/saved/all-posts/",
            "https://www.instagram.com/ada/saved/all-posts",
            "https://www.instagram.com/ada/saved/collections",
            "https://www.instagram.com/ada/saved/collections/",
            "https://www.instagram.com/ada/saved/My-Reels/18193180909365478/",
            "https://www.instagram.com/ada/saved/My-Reels/18193180909365478?hl=en",
            "https://www.instagram.com/ada.lovelace/saved/My%20Reels/1819/",
            "https://www.instagram.com/ada/saved/?collection=Trips",
            "https://www.instagram.com/ada/saved/?collection=My%20Reels",
        ):
            self.assert_saved(url)

    def test_other_instagram_urls_are_left_alone(self):
        """id: ADR-0003"""
        for url in (
            "https://www.instagram.com/ada/",
            "https://www.instagram.com/reel/Cabc123/",
            "https://www.instagram.com/p/Cabc123/",
            "https://www.instagram.com/ada/reels/",
            "https://www.instagram.com/stories/ada/",
            "https://www.instagram.com/ada/saved/not-a-collection",
            "https://example.com/ada/saved/",
        ):
            self.assert_not_saved(url)

    def test_groups(self):
        """id: ADR-0003"""
        match = InstagramSavedIE._match_valid_url(
            "https://www.instagram.com/ada/saved/My-Reels/1819/?hl=en"
        )
        self.assertEqual(match.group("id"), "ada")
        self.assertEqual(match.group("collection_name"), "My-Reels")
        self.assertEqual(match.group("collection_id"), "1819")
        self.assertIsNone(match.group("list"))

        listed = InstagramSavedIE._match_valid_url(
            "https://www.instagram.com/ada/saved/collections/"
        )
        self.assertEqual(listed.group("list"), "collections")
        self.assertIsNone(listed.group("collection_id"))


class FilterTests(unittest.TestCase):
    def test_reels_are_clips_only(self):
        """id: ADR-0003"""
        reel = {"media_type": 2, "product_type": "clips", "pk": 1}
        feed_video = {"media_type": 2, "product_type": "feed", "pk": 2}
        photo = {"media_type": 1, "product_type": "feed", "pk": 3}
        self.assertTrue(media_matches(reel, "reels"))
        self.assertFalse(media_matches(feed_video, "reels"))
        self.assertFalse(media_matches(photo, "reels"))
        self.assertTrue(media_matches(feed_video, "videos"))
        self.assertFalse(media_matches(photo, "videos"))
        self.assertTrue(media_matches(photo, "all"))

    def test_carousel_with_a_reel_counts_as_reels(self):
        """id: ADR-0003"""
        carousel = {
            "media_type": 8,
            "product_type": "carousel_container",
            "carousel_media": [
                {"media_type": 1, "product_type": "feed"},
                {"media_type": 2, "product_type": "clips"},
            ],
        }
        self.assertTrue(media_matches(carousel, "reels"))

    def test_photo_carousel_is_not_a_video(self):
        """id: ADR-0003"""
        carousel = {
            "media_type": 8,
            "carousel_media": [
                {"media_type": 1},
                {"media_type": 1},
            ],
        }
        self.assertFalse(media_matches(carousel, "videos"))
        self.assertTrue(media_matches(carousel, "all"))

    def test_iter_media_unwraps_the_saved_feed_shape(self):
        """id: ADR-0003"""
        page = {
            "items": [
                {"media": {"pk": 10, "code": "AAA"}},
                {"media_or_ad": {"pk": 11}},
                {"pk": 12},
                {"media": {"code": "no-pk"}},
                "skip",
            ]
        }
        self.assertEqual([item["pk"] for item in iter_media(page)], [10, 11, 12])


class ImageTests(unittest.TestCase):
    def test_photo_becomes_a_format(self):
        """id: ADR-0003"""
        media = {
            "image_versions2": {
                "candidates": [
                    {
                        "url": "https://cdn.example/small.jpg",
                        "width": 150,
                        "height": 150,
                    },
                    {
                        "url": "https://cdn.example/large.webp?stp=1",
                        "width": 1080,
                        "height": 1080,
                    },
                ]
            }
        }
        formats = image_formats(media)
        self.assertEqual(formats[0]["ext"], "jpg")
        self.assertEqual(formats[1]["ext"], "webp")
        self.assertEqual(
            formats[0]["http_headers"]["Referer"], "https://www.instagram.com/"
        )
        attached = attach_images({"id": "abc", "formats": []}, media)
        self.assertEqual(len(attached["formats"]), 2)

    def test_cdn_jpg_conversion_wins_over_the_path_suffix(self):
        """id: ADR-0003"""
        media = {
            "image_versions2": {
                "candidates": [
                    {
                        "url": "https://cdn.example/photo.heic?stp=dst-jpg_e35",
                        "width": 1080,
                        "height": 1080,
                    },
                    {
                        "url": "https://cdn.example/photo.webp?stp=dst-jpg_e35_s640x640",
                        "width": 640,
                        "height": 640,
                    },
                    {
                        "url": "https://cdn.example/plain.heic",
                        "width": 1080,
                        "height": 1080,
                    },
                ]
            }
        }
        formats = image_formats(media)
        self.assertEqual([item["ext"] for item in formats], ["jpg", "jpg", "heic"])

    def test_same_width_candidates_keep_distinct_format_ids(self):
        """id: ADR-0003"""
        media = {
            "image_versions2": {
                "candidates": [
                    {"url": "https://cdn.example/a.jpg", "width": 1080, "height": 1080},
                    {"url": "https://cdn.example/b.jpg", "width": 1080, "height": 1350},
                ]
            }
        }
        formats = image_formats(media)
        self.assertEqual(len({item["format_id"] for item in formats}), 2)
        self.assertEqual(
            [item["url"] for item in formats],
            [
                "https://cdn.example/a.jpg",
                "https://cdn.example/b.jpg",
            ],
        )

    def test_existing_video_formats_are_kept(self):
        """id: ADR-0003"""
        info = {"formats": [{"url": "https://cdn.example/video.mp4"}]}
        media = {
            "image_versions2": {
                "candidates": [{"url": "https://cdn.example/a.jpg", "width": 10}]
            }
        }
        self.assertEqual(attach_images(info, media)["formats"], info["formats"])

    def test_missing_candidates_do_not_raise(self):
        """id: ADR-0003"""
        self.assertEqual(image_formats({"image_versions2": None}), [])
        self.assertEqual(image_formats({}), [])

    def test_default_selector_keeps_the_largest_photo(self):
        """id: ADR-0003"""
        from yt_dlp import YoutubeDL

        # Largest candidate is first. A selector that only reverses the list
        # would keep the small file; the real default selector must not.
        media = {
            "media_type": 1,
            "image_versions2": {
                "candidates": [
                    {
                        "url": "https://cdn.example/large.webp?stp=1",
                        "width": 1080,
                        "height": 1350,
                    },
                    {
                        "url": "https://cdn.example/small.jpg",
                        "width": 150,
                        "height": 150,
                    },
                ]
            },
        }
        info = attach_images({"id": "abc", "formats": []}, media)
        info["extractor"] = "instagram:saved"
        info["extractor_key"] = "InstagramSaved"
        self.assertNotIn("vcodec", info["formats"][0])
        self.assertNotIn("acodec", info["formats"][0])
        ydl = YoutubeDL({"quiet": True, "no_warnings": True})
        selected = ydl.process_ie_result(info, download=False)
        self.assertEqual(selected["url"], "https://cdn.example/large.webp?stp=1")
        self.assertEqual(selected["ext"], "webp")

    def test_video_only_carousel_drops_photo_slides(self):
        """id: ADR-0003"""
        carousel = attach_images(
            {
                "_type": "playlist",
                "id": "CAR",
                "title": "Post by someone",
                "entries": [
                    _video_entry("SLIDEV", "https://cdn.example/s.mp4"),
                    {"id": "SLIDEP", "uploader": "someone", "formats": []},
                ],
            },
            {
                "media_type": 8,
                "carousel_media": [
                    {"media_type": 2, "product_type": "clips"},
                    {
                        "media_type": 1,
                        "image_versions2": {
                            "candidates": [
                                {
                                    "url": "https://cdn.example/slide.jpg",
                                    "width": 640,
                                    "height": 640,
                                },
                            ]
                        },
                    },
                ],
            },
            images=False,
            split_folders=True,
            playlist_id="ada",
        )
        self.assertEqual([entry["id"] for entry in carousel["entries"]], ["SLIDEV"])
        self.assertEqual(carousel["entries"][0]["playlist_title"], "saved videos")

    def test_video_only_include_does_not_attach_a_photo(self):
        """id: ADR-0003"""
        media = {
            "media_type": 1,
            "image_versions2": {
                "candidates": [
                    {"url": "https://cdn.example/a.jpg", "width": 10, "height": 10},
                ]
            },
        }
        info = attach_images(
            {"id": "p", "formats": []},
            media,
            images=False,
            split_folders=True,
            playlist_id="ada",
        )
        self.assertFalse(info["formats"])
        self.assertEqual(info["playlist_title"], "saved images")

    def test_one_saved_run_splits_videos_and_images(self):
        """id: ADR-0003"""
        video = attach_images(
            _video_entry("VID", "https://cdn.example/v.mp4"),
            {"media_type": 2, "product_type": "clips"},
            images=True,
            split_folders=True,
            playlist_id="ada",
        )
        self.assertEqual(video["playlist_title"], "saved videos")
        self.assertEqual(video["formats"][0]["url"], "https://cdn.example/v.mp4")
        paths = _saved_paths(
            [
                video,
                _photo_entry(
                    "PIC",
                    [
                        {
                            "url": "https://cdn.example/small.jpg",
                            "width": 150,
                            "height": 150,
                        },
                        {
                            "url": "https://cdn.example/large.webp?stp=1",
                            "width": 1080,
                            "height": 1080,
                        },
                    ],
                ),
                _carousel_entry(),
            ]
        )
        self.assertEqual(
            paths,
            [
                "/downloads/instagram/ada/Posts by someone/saved videos/someone - VID.mp4",
                "/downloads/instagram/ada/Posts by someone/saved images/someone - PIC.webp",
                "/downloads/instagram/ada/Posts by someone/saved videos/someone - SLIDEV.mp4",
                "/downloads/instagram/ada/Posts by someone/saved images/someone - SLIDEP.jpg",
            ],
        )

    def test_collection_splits_videos_and_images(self):
        """id: ADR-0003"""
        photo = attach_images(
            {"id": "PIC", "uploader": "someone", "channel": "someone", "formats": []},
            {
                "media_type": 1,
                "image_versions2": {
                    "candidates": [
                        {
                            "url": "https://cdn.example/trip.jpg",
                            "width": 800,
                            "height": 800,
                        },
                    ]
                },
            },
            images=True,
            split_folders=True,
            playlist_id="ada",
            list_name="Trips",
        )
        video = attach_images(
            _video_entry("VID", "https://cdn.example/v.mp4"),
            {"media_type": 2, "product_type": "feed"},
            images=True,
            split_folders=True,
            playlist_id="ada",
            list_name="Trips",
        )
        self.assertEqual(video["playlist_title"], "saved videos")
        self.assertEqual(photo["playlist_title"], "saved images")
        self.assertEqual(video["list_name"], "Trips")
        paths = _download_paths(
            [video, photo],
            playlist_title="saved videos",
            outtmpl=(
                "/downloads/instagram/%(playlist_id)s/Posts by %(channel|unknown)s/%(list_name)s/"
                "%(playlist_title)s/%(uploader|unknown)s - %(id)s.%(ext)s"
            ),
        )
        self.assertEqual(
            paths,
            [
                "/downloads/instagram/ada/Posts by someone/Trips/saved videos/someone - VID.mp4",
                "/downloads/instagram/ada/Posts by someone/Trips/saved images/someone - PIC.jpg",
            ],
        )

    def test_archived_video_stays_put_and_a_new_photo_downloads(self):
        """id: ADR-0003"""
        import tempfile

        from yt_dlp import YoutubeDL

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video_src = root / "clip.mp4"
            photo_src = root / "shot.webp"
            video_src.write_bytes(b"already-saved-video")
            photo_src.write_bytes(b"RIFFxxxxWEBPFAKE")
            archive = root / "archive.txt"
            archive.write_text("instagramsaved VID\n", encoding="utf-8")
            video = attach_images(
                {
                    "id": "VID",
                    "uploader": "someone",
                    "formats": [
                        {
                            "url": video_src.as_uri(),
                            "ext": "mp4",
                            "vcodec": "avc1",
                            "acodec": "aac",
                            "format_id": "0",
                        }
                    ],
                },
                {"media_type": 2, "product_type": "clips"},
                images=True,
                split_folders=True,
                playlist_id="ada",
            )
            photo = attach_images(
                {"id": "PIC", "uploader": "someone", "formats": []},
                {
                    "media_type": 1,
                    "image_versions2": {
                        "candidates": [
                            {"url": photo_src.as_uri(), "width": 800, "height": 800},
                        ]
                    },
                },
                images=True,
                split_folders=True,
                playlist_id="ada",
            )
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
                            / "%(playlist_id)s/%(playlist_title)s/%(uploader)s - %(id)s.%(ext)s"
                        ),
                    },
                }
            ).process_ie_result(
                {
                    "_type": "playlist",
                    "id": "ada",
                    "title": "saved videos",
                    "extractor": "instagram:saved",
                    "extractor_key": "InstagramSaved",
                    "entries": [video, photo],
                },
                download=True,
            )
            self.assertFalse((out / "ada/saved videos/someone - VID.mp4").exists())
            written = out / "ada/saved images/someone - PIC.webp"
            self.assertEqual(written.read_bytes(), photo_src.read_bytes())
            recorded = archive.read_text(encoding="utf-8").splitlines()
            self.assertIn("instagramsaved VID", recorded)
            self.assertIn("instagramsaved PIC", recorded)

    def test_extract_product_saves_every_carousel_slide(self):
        """id: ADR-0003"""
        from yt_dlp import YoutubeDL

        ydl = YoutubeDL({"quiet": True, "no_warnings": True, "playlistend": 2})
        ie = InstagramSavedIE(ydl)
        carousel = {
            "pk": 9100000,
            "media_type": 8,
            "product_type": "carousel_container",
            "user": {"username": "someone", "pk": 42, "full_name": "Someone"},
            "carousel_media": [
                _api_photo(9100001, "https://cdn.example/1.jpg"),
                _api_video(9100002, "https://cdn.example/2.mp4"),
                _api_photo(9100003, "https://cdn.example/3.webp"),
                _api_video(9100004, "https://cdn.example/4.mp4", product_type="clips"),
                _api_photo(9100005, "https://cdn.example/5.jpg"),
            ],
        }
        single = _api_video(9100010, "https://cdn.example/single.mp4")
        extra = _api_photo(9100011, "https://cdn.example/extra.jpg")
        ie._paginate = lambda *args, **kwargs: iter(
            [
                {
                    "items": [{"media": carousel}, {"media": single}, {"media": extra}],
                    "more_available": False,
                }
            ]
        )
        result = ydl.process_ie_result(
            {
                "_type": "playlist",
                "id": "ada",
                "title": "saved videos",
                "extractor": ie.IE_NAME,
                "extractor_key": ie.ie_key(),
                "entries": ie._saved_entries(
                    "ada", None, None, "all", split_folders=True, folder_title=None
                ),
            },
            download=False,
        )
        saved = _flat_entries(result.get("entries"))
        folders = [item["playlist_title"] for item in saved]
        self.assertEqual(folders.count("saved images"), 3)
        self.assertEqual(folders.count("saved videos"), 3)
        self.assertEqual(len({item["id"] for item in saved}), 6)
        self.assertNotIn("extra", [item.get("url", "") for item in saved])
        self.assertTrue(all(item.get("playlist_id") == "ada" for item in saved))
        self.assertIsNone(ydl.params.get("playlistend"))

    def test_video_mode_saves_every_video_slide(self):
        """id: ADR-0003"""
        from yt_dlp import YoutubeDL

        ydl = YoutubeDL({"quiet": True, "no_warnings": True})
        ie = InstagramSavedIE(ydl)
        carousel = {
            "pk": 9200000,
            "media_type": 8,
            "product_type": "carousel_container",
            "user": {"username": "someone", "pk": 42, "full_name": "Someone"},
            "carousel_media": [
                _api_photo(9200001, "https://cdn.example/p.jpg"),
                _api_video(9200002, "https://cdn.example/a.mp4", product_type="clips"),
                _api_video(9200003, "https://cdn.example/b.mp4"),
                {
                    "id": "9200004_42",
                    "media_type": 2,
                    "video_url": "https://cdn.example/c.mp4",
                },
            ],
        }
        ie._paginate = lambda *args, **kwargs: iter(
            [
                {
                    "items": [{"media": carousel}],
                    "more_available": False,
                }
            ]
        )
        result = ydl.process_ie_result(
            {
                "_type": "playlist",
                "id": "ada",
                "title": "saved videos",
                "extractor": ie.IE_NAME,
                "extractor_key": ie.ie_key(),
                "entries": ie._saved_entries(
                    "ada", None, None, "videos", split_folders=True, folder_title=None
                ),
            },
            download=False,
        )
        saved = _flat_entries(result.get("entries"))
        self.assertEqual(
            [item["playlist_title"] for item in saved], ["saved videos"] * 3
        )
        self.assertEqual({item["ext"] for item in saved}, {"mp4"})
        self.assertEqual(len({item["id"] for item in saved}), 3)

    def test_archived_carousel_slide_is_not_downloaded_again(self):
        """id: ADR-0003"""
        import tempfile

        from yt_dlp import YoutubeDL
        from yt_dlp_plugins.extractor.instagram_saved import keep_every_slide

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local = [
                (root / "one.jpg", b"photo-one"),
                (root / "two.webp", b"photo-two"),
                (root / "three.mp4", b"video-three"),
            ]
            for path, body in local:
                path.write_bytes(body)
            carousel = {
                "pk": 9300000,
                "media_type": 8,
                "product_type": "carousel_container",
                "user": {"username": "someone", "pk": 42, "full_name": "Someone"},
                "carousel_media": [
                    _api_photo(9300001, "https://cdn.example/one.jpg"),
                    _api_photo(9300002, "https://cdn.example/two.webp"),
                    _api_video(9300003, "https://cdn.example/three.mp4"),
                ],
            }
            ie = InstagramSavedIE(YoutubeDL({"quiet": True, "no_warnings": True}))
            preview = attach_images(
                ie._extract_product(carousel, get_comments=False),
                carousel,
                images=True,
                split_folders=True,
                playlist_id="ada",
            )
            for entry, (path, _body) in zip(preview["entries"], local):
                entry["formats"][0]["url"] = path.as_uri()
                entry["formats"][0]["ext"] = path.suffix[1:]
            archived_id = preview["entries"][0]["id"]
            archive = root / "archive.txt"
            archive.write_text(f"instagramsaved {archived_id}\n", encoding="utf-8")
            out = root / "downloads"
            ydl = YoutubeDL(
                {
                    "quiet": True,
                    "no_warnings": True,
                    "noprogress": True,
                    "enable_file_urls": True,
                    "download_archive": str(archive),
                    "outtmpl": {
                        "default": str(
                            out
                            / "%(playlist_id)s/%(playlist_title)s/%(uploader)s - %(id)s.%(ext)s"
                        ),
                    },
                }
            )
            keep_every_slide(ydl)

            def entries():
                yield preview

            ydl.process_ie_result(
                {
                    "_type": "playlist",
                    "id": "ada",
                    "title": "saved videos",
                    "extractor": ie.IE_NAME,
                    "extractor_key": ie.ie_key(),
                    "entries": entries(),
                },
                download=True,
            )
            saved = out / "ada"
            written = [
                path.relative_to(saved).as_posix()
                for path in saved.rglob("*")
                if path.is_file()
            ]
            self.assertEqual(
                sorted(written),
                sorted(
                    [
                        f"saved images/Someone - {preview['entries'][1]['id']}.webp",
                        f"saved videos/Someone - {preview['entries'][2]['id']}.mp4",
                    ]
                ),
            )
            recorded = set(archive.read_text(encoding="utf-8").splitlines())
            self.assertEqual(
                recorded,
                {f"instagramsaved {entry['id']}" for entry in preview["entries"]},
            )

    def test_safe_label_strips_path_separators(self):
        """id: ADR-0003"""
        self.assertEqual(safe_label("a/b:c"), "a-b-c")
        self.assertEqual(safe_label("   "), "saved")
        self.assertNotIn("%", safe_label("100%"))

    def test_collection_name_matching(self):
        """id: ADR-0003"""
        self.assertTrue(collection_names_match("trips", "Trips", "1819"))
        self.assertTrue(collection_names_match("My-Reels", "My Reels", "2000"))
        self.assertTrue(collection_names_match("1819", "Trips", "1819"))
        self.assertFalse(collection_names_match("Trip", "Trips", "1819"))
        items = [
            {"collection_id": "1819", "collection_name": "Trips"},
            {"collection_id": "2000", "collection_name": "My Reels"},
            {"collection_id": "2000", "collection_name": "My Reels"},
        ]
        self.assertEqual(match_collection(items, "my reels"), ("My Reels", "2000"))
        with self.assertRaises(LookupError):
            match_collection(items, "missing")
        dupes = items + [{"collection_id": "2001", "collection_name": "My Reels"}]
        with self.assertRaises(ValueError):
            match_collection(dupes, "My Reels")
        self.assertEqual(
            collection_query_from_url(
                "https://www.instagram.com/ada/saved/?collection=My%20Reels"
            ),
            "My Reels",
        )
        self.assertIsNone(
            collection_query_from_url("https://www.instagram.com/ada/saved/")
        )
        with self.assertRaises(ValueError):
            collection_query_from_url(
                "https://www.instagram.com/ada/saved/?collection=Trips&collection=Other"
            )

    def _logged_in(self):
        from yt_dlp import YoutubeDL

        ydl = YoutubeDL({"quiet": True, "no_warnings": True})
        ie = InstagramSavedIE(ydl)
        ie._get_cookies = lambda url: {"sessionid": object(), "csrftoken": object()}
        ie._confirm_account = lambda username: username
        return ydl, ie

    def test_named_collection_uses_list_folders(self):
        """id: ADR-0003"""
        ydl, ie = self._logged_in()
        calls = []

        def paginate(api_url, display_id, note_prefix):
            calls.append(api_url)
            if api_url.endswith("/collections/list/"):
                return iter(
                    [
                        {
                            "items": [
                                {"collection_id": "1819", "collection_name": "Trips"},
                                {
                                    "collection_id": "2000",
                                    "collection_name": "My Reels",
                                },
                            ],
                            "more_available": False,
                        }
                    ]
                )
            self.assertIn("/feed/collection/1819/posts/", api_url)
            return iter(
                [
                    {
                        "items": [
                            {
                                "media": _api_video(
                                    9100010,
                                    "https://cdn.example/v.mp4",
                                    product_type="clips",
                                )
                            }
                        ],
                        "more_available": False,
                    }
                ]
            )

        ie._paginate = paginate
        info = ie._real_extract("https://www.instagram.com/ada/saved/?collection=trips")
        saved = _flat_entries(info.get("entries"))
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["list_name"], "Trips")
        self.assertEqual(saved[0]["playlist_title"], "saved videos")
        self.assertEqual(saved[0]["playlist_id"], "ada")
        self.assertTrue(any(url.endswith("/collections/list/") for url in calls))
        self.assertTrue(any("/feed/collection/1819/posts/" in url for url in calls))
        self.assertFalse(any(url.endswith("/feed/saved/posts/") for url in calls))

    def test_collection_url_does_not_list_every_collection(self):
        """id: ADR-0003"""
        ydl, ie = self._logged_in()
        calls = []

        def paginate(api_url, display_id, note_prefix):
            calls.append(api_url)
            return iter(
                [
                    {
                        "items": [
                            {
                                "media": _api_video(
                                    9100010,
                                    "https://cdn.example/v.mp4",
                                    product_type="clips",
                                )
                            }
                        ],
                        "more_available": False,
                    }
                ]
            )

        ie._paginate = paginate
        info = ie._real_extract("https://www.instagram.com/ada/saved/My-Reels/1819/")
        saved = _flat_entries(info.get("entries"))
        self.assertEqual(saved[0]["list_name"], "My-Reels")
        self.assertEqual(saved[0]["playlist_title"], "saved videos")
        self.assertEqual(
            calls, ["https://www.instagram.com/api/v1/feed/collection/1819/posts/"]
        )

    def test_saved_feed_stays_out_of_a_list_folder(self):
        """id: ADR-0003"""
        ydl, ie = self._logged_in()
        calls = []

        def paginate(api_url, display_id, note_prefix):
            calls.append(api_url)
            return iter(
                [
                    {
                        "items": [
                            {
                                "media": _api_video(
                                    9100010,
                                    "https://cdn.example/v.mp4",
                                    product_type="clips",
                                )
                            }
                        ],
                        "more_available": False,
                    }
                ]
            )

        ie._paginate = paginate
        info = ie._real_extract("https://www.instagram.com/ada/saved/")
        saved = _flat_entries(info.get("entries"))
        self.assertEqual(saved[0]["playlist_title"], "saved videos")
        self.assertNotIn("list_name", saved[0])
        self.assertEqual(calls, ["https://www.instagram.com/api/v1/feed/saved/posts/"])


class LayoutAndArchiveTests(unittest.TestCase):
    def test_reels_carousel_drops_feed_video_slides(self):
        """id: ADR-0003"""
        from yt_dlp import YoutubeDL

        ydl = YoutubeDL({"quiet": True, "no_warnings": True})
        ie = InstagramSavedIE(ydl)
        carousel = {
            "pk": 9400000,
            "media_type": 8,
            "product_type": "carousel_container",
            "user": {"username": "nasa", "pk": 9, "full_name": "NASA"},
            "carousel_media": [
                _api_video(
                    9400001, "https://cdn.example/reel.mp4", product_type="clips"
                ),
                _api_video(
                    9400002, "https://cdn.example/feed.mp4", product_type="feed"
                ),
                _api_photo(9400003, "https://cdn.example/p.jpg"),
            ],
        }
        ie._paginate = lambda *args, **kwargs: iter(
            [
                {
                    "items": [{"media": carousel}],
                    "more_available": False,
                }
            ]
        )
        result = ydl.process_ie_result(
            {
                "_type": "playlist",
                "id": "ada",
                "title": "saved videos",
                "extractor": ie.IE_NAME,
                "extractor_key": ie.ie_key(),
                "entries": ie._saved_entries(
                    "ada", None, None, "reels", split_folders=True, folder_title=None
                ),
            },
            download=False,
        )
        saved = _flat_entries(result.get("entries"))
        self.assertEqual(len(saved), 1)
        self.assertTrue(saved[0]["formats"][0]["url"].endswith("reel.mp4"))
        self.assertEqual(saved[0]["channel"], "nasa")
        self.assertEqual(saved[0]["uploader"], "NASA")

    def test_single_post_and_carousel_share_the_username_folder(self):
        """id: ADR-0003"""
        from yt_dlp import YoutubeDL

        ydl = YoutubeDL({"quiet": True, "no_warnings": True})
        ie = InstagramSavedIE(ydl)
        single = {
            "pk": 9500001,
            "media_type": 2,
            "product_type": "clips",
            "user": {"username": "esa.int", "pk": 7, "full_name": "ESA"},
            "video_versions": [
                {
                    "url": "https://cdn.example/one.mp4",
                    "width": 720,
                    "height": 1280,
                    "type": 101,
                }
            ],
        }
        carousel = {
            "pk": 9500002,
            "media_type": 8,
            "product_type": "carousel_container",
            "user": {"username": "esa.int", "pk": 7, "full_name": "ESA"},
            "carousel_media": [
                _api_video(
                    9500003, "https://cdn.example/slide.mp4", product_type="clips"
                ),
            ],
        }
        carousel["carousel_media"][0]["user"] = carousel["user"]
        entries = [
            attach_images(
                ie._extract_product(single, get_comments=False),
                single,
                images=False,
                split_folders=True,
                playlist_id="ada",
            ),
            attach_images(
                ie._extract_product(carousel, get_comments=False),
                carousel,
                images=False,
                split_folders=True,
                playlist_id="ada",
                reel_only=True,
            ),
        ]
        outtmpl = (
            "/downloads/instagram/%(playlist_id)s/Posts by %(channel|unknown)s/"
            "%(playlist_title,saved)s/%(uploader|unknown)s - %(id)s.%(ext)s"
        )
        paths = _download_paths(entries, outtmpl=outtmpl)
        self.assertEqual(len(paths), 2)
        self.assertTrue(
            all("/Posts by esa.int/saved videos/" in path for path in paths), paths
        )
        self.assertFalse(any("/Posts by ESA/" in path for path in paths), paths)
        self.assertTrue(
            any(
                path.endswith("ESA - " + entries[0]["id"] + ".mp4") or "ESA - " in path
                for path in paths
            )
        )

    def test_shared_archive_skips_an_id_recorded_by_another_instagram_command(self):
        """id: ADR-0003"""
        import tempfile

        from yt_dlp import YoutubeDL

        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "archive.txt"
            archive.write_text(
                "instagram VID\ninstagramaccount PIC\n", encoding="utf-8"
            )
            ydl = YoutubeDL(
                {
                    "quiet": True,
                    "no_warnings": True,
                    "download_archive": str(archive),
                }
            )
            self.assertTrue(
                ydl.in_download_archive(
                    {
                        "id": "VID",
                        "extractor_key": "InstagramSaved",
                    }
                )
            )
            self.assertTrue(
                ydl.in_download_archive(
                    {
                        "id": "PIC",
                        "extractor_key": "Instagram",
                    }
                )
            )
            self.assertTrue(
                ydl.in_download_archive(
                    {
                        "id": "VID",
                        "extractor_key": "InstagramAccount",
                    }
                )
            )
            self.assertFalse(
                ydl.in_download_archive(
                    {
                        "id": "VID",
                        "extractor_key": "Youtube",
                    }
                )
            )
            self.assertFalse(
                ydl.in_download_archive(
                    {
                        "id": "OTHER",
                        "extractor_key": "InstagramSaved",
                    }
                )
            )

    def test_config_skips_playlist_metafiles_and_post_by_folders(self):
        """id: ADR-0003"""
        import tempfile

        from yt_dlp import YoutubeDL

        conf = (ROOT / "server" / "config" / "yt-dlp.conf").read_text(encoding="utf-8")
        self.assertIn("--write-info-json", conf)
        self.assertIn("--no-write-playlist-metafiles", conf)
        allow_playlist_files = "--no-write-playlist-metafiles" not in conf
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "slide.mp4"
            source.write_bytes(b"video-bytes")
            out = root / "downloads"
            slide = _video_entry("SLIDE", source.as_uri())
            slide["channel"] = "nasa"
            slide["uploader"] = "NASA"
            info = attach_images(
                {
                    "_type": "playlist",
                    "id": "SHORT",
                    "title": "Post by nasa",
                    "uploader": "NASA",
                    "channel": "nasa",
                    "extractor": "instagram:saved",
                    "extractor_key": "InstagramSaved",
                    "entries": [slide],
                },
                {
                    "media_type": 8,
                    "user": {"username": "nasa"},
                    "carousel_media": [{"media_type": 2, "product_type": "clips"}],
                },
                images=False,
                split_folders=True,
                playlist_id="ada",
            )
            info["entries"][0]["formats"][0]["url"] = source.as_uri()
            info["entries"][0]["formats"][0]["ext"] = "mp4"
            YoutubeDL(
                {
                    "quiet": True,
                    "no_warnings": True,
                    "noprogress": True,
                    "enable_file_urls": True,
                    "writeinfojson": True,
                    "allow_playlist_files": allow_playlist_files,
                    "outtmpl": {
                        "default": str(
                            out / "%(playlist_id)s/Posts by %(channel|unknown)s/"
                            "%(playlist_title,saved)s/%(uploader|unknown)s - %(id)s.%(ext)s"
                        ),
                    },
                }
            ).process_ie_result(
                {
                    "_type": "playlist",
                    "id": "ada",
                    "title": "saved videos",
                    "extractor": "instagram:saved",
                    "extractor_key": "InstagramSaved",
                    "entries": [info],
                },
                download=True,
            )
            files = [
                path.relative_to(out).as_posix()
                for path in out.rglob("*")
                if path.is_file()
            ]
            self.assertTrue(any(name.endswith(".info.json") for name in files), files)
            self.assertFalse(any("/Post by " in f"/{name}" for name in files), files)
            self.assertFalse(
                any(name.startswith("SHORT/") or "/SHORT/" in name for name in files),
                files,
            )
            self.assertTrue(
                any(
                    name.startswith("ada/Posts by nasa/saved videos/")
                    and name.endswith(".mp4")
                    for name in files
                ),
                files,
            )


class RegistrationTests(unittest.TestCase):
    def test_stock_instagram_extractor_does_not_claim_saved(self):
        """id: ADR-0006"""
        from yt_dlp.extractor.instagram import InstagramIE

        self.assertFalse(InstagramIE.suitable("https://www.instagram.com/ada/saved/"))
        self.assertTrue(InstagramIE.suitable("https://www.instagram.com/reel/Cabc123/"))

    def test_plugin_is_discovered_and_does_not_steal_reels(self):
        """id: ADR-0006"""
        from yt_dlp import YoutubeDL

        def matches(ie, url):
            try:
                return ie.suitable(url)
            except Exception:
                return False

        with YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
            saved = [
                ie
                for ie in ydl._ies.values()
                if matches(ie, "https://www.instagram.com/ada/saved/")
            ]
            reel = [
                ie
                for ie in ydl._ies.values()
                if matches(ie, "https://www.instagram.com/reel/Cabc123/")
            ]
        self.assertTrue(any(ie.IE_NAME == "instagram:saved" for ie in saved))
        self.assertFalse(any(ie.IE_NAME == "instagram:saved" for ie in reel))
        self.assertTrue(any(ie.IE_NAME == "Instagram" for ie in reel))


if __name__ == "__main__":
    unittest.main()
