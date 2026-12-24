"""Writes invented downloads into the demo folder (ADR-2026-12-14-vyu).

The demo folder is the test world of OrgMe and its subsystems. orgme/ in it is
the data root of OrgMe, so orgme/reelbox/ is the data folder of reelbox in the
pod. Run it with: make demo-data
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

from server.library import transcriber

#: OrgMe and emailtodisk use the same marker file for the same folder.
DEMO_MARKER_FILE = ".demo-data"
MEDIA = Path(__file__).resolve().parent / "media"


class NotADemoFolder(ValueError):
    """The folder has files and no marker, so it can hold data of the owner."""


@dataclass(frozen=True)
class Post:
    """What yt-dlp would know about a downloaded post."""

    author: str
    address: str
    days_before_download: int


@dataclass(frozen=True)
class DemoDownload:
    """One file of the downloads folder. post is None for a file of unknown origin."""

    media: str
    path: str
    days_ago: int
    post: Post | None = None
    speech: tuple[tuple[float, float, str], ...] = ()


DEMO_DOWNLOADS = (
    DemoDownload(
        media="painted-front.mp4",
        path="youtube/Holzwerkstatt Nord/videos/Küchenfront lackieren [demo-video01].mp4",
        days_ago=9,
        post=Post("Holzwerkstatt Nord", "https://example.com/watch?v=demo-video01", 60),
        speech=(
            (0.3, 2.8, "Heute lackieren wir eine Küchenfront."),
            (3.2, 6.9, "Zuerst schleifen wir das Holz mit feinem Papier."),
            (7.3, 11.0, "Danach kommt die Grundierung, sie trocknet vier Stunden."),
            (11.4, 14.3, "Zum Schluss folgt der Lack in Salbeigrün."),
        ),
    ),
    DemoDownload(
        media="travel-talk.opus",
        path="youtube/Reisefunk/videos/Im Frühling an die Ostsee [demo-audio01].opus",
        days_ago=3,
        post=Post("Reisefunk", "https://example.com/watch?v=demo-audio01", 5),
    ),
    DemoDownload(
        media="green-kitchen.jpg",
        path="instagram/alex.muster/Posts by kuechenideen/saved/Küchenideen - demo-image01.jpg",
        days_ago=20,
        post=Post("Küchenideen", "https://example.com/p/demo-image01/", 2),
    ),
    DemoDownload(
        media="test-pattern.mp4",
        path="Video ohne Herkunft.mp4",
        days_ago=0,
    ),
)


def prepare_demo_folder(demo: Path) -> Path:
    """The empty downloads folder of reelbox in demo, or NotADemoFolder."""
    marker = demo / DEMO_MARKER_FILE
    if demo.is_dir() and any(demo.iterdir()) and not marker.is_file():
        raise NotADemoFolder(
            f"{demo} has files and no {DEMO_MARKER_FILE}. It stays unchanged."
        )
    demo.mkdir(parents=True, exist_ok=True)
    marker.touch()
    data_folder = demo / "orgme" / "reelbox"
    if data_folder.exists():
        shutil.rmtree(data_folder)
    downloads = data_folder / "downloads"
    downloads.mkdir(parents=True)
    return downloads


def info_file(post: Post, downloaded: date) -> str:
    """The fields of the .info.json of yt-dlp that reelbox reads."""
    published = downloaded - timedelta(days=post.days_before_download)
    info = {
        "webpage_url": post.address,
        "uploader": post.author,
        "upload_date": published.strftime("%Y%m%d"),
    }
    return json.dumps(info, ensure_ascii=False, indent=2) + "\n"


def write_transcript(media: Path, speech: tuple[tuple[float, float, str], ...]) -> None:
    segments = [{"start": s, "end": e, "text": text} for s, e, text in speech]
    program = transcriber()
    media.with_suffix(".txt").write_text(program.format_txt(segments), encoding="utf-8")
    media.with_suffix(".vtt").write_text(program.format_vtt(segments), encoding="utf-8")


def write_download(downloads: Path, download: DemoDownload, today: date) -> None:
    downloaded = today - timedelta(days=download.days_ago)
    target = downloads / download.path
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(MEDIA / download.media, target)
    # The timeline shows a download on the day of its file time.
    moment = datetime.combine(downloaded, time(9)).timestamp()
    os.utime(target, (moment, moment))
    if download.post:
        target.with_suffix(".info.json").write_text(
            info_file(download.post, downloaded), encoding="utf-8"
        )
    if download.speech:
        write_transcript(target, download.speech)


def write_demo_data(demo: Path, today: date) -> None:
    downloads = prepare_demo_folder(demo)
    for download in DEMO_DOWNLOADS:
        write_download(downloads, download, today)


def main(arguments: list[str]) -> int:
    if len(arguments) != 1:
        print("Usage: python3 -m tests.demo.demo_data FOLDER", file=sys.stderr)
        return 2
    try:
        write_demo_data(Path(arguments[0]), date.today())
    except NotADemoFolder as refused:
        print(f"demo-data: {refused}", file=sys.stderr)
        return 1
    print(f"demo-data: reelbox has {len(DEMO_DOWNLOADS)} downloads.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
