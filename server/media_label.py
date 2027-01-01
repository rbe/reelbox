"""The title and the creator that name a downloaded file for its reader (ADR-2026-12-14-vyu).

Both come from the <name>.info.json that yt-dlp wrote beside the file. Without
that file, the name of the file and of its folders say what they can.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from server.origin import MAX_AUTHOR_CHARS, author_name, read_info

MAX_TITLE_CHARS = 200
#: The folder of one Instagram account, as ./reelbox and the sync name it.
_POSTS_BY = "Posts by "
#: What yt-dlp and ./reelbox write for a value that is not known.
_NOT_KNOWN = frozenset({"", "unknown", "na"})
#: yt-dlp gives this title to an Instagram post, because Instagram has no titles.
_TITLE_WITHOUT_WORDS = re.compile(r"(?:video|photo|post|reel|story) by (.+)", re.I)


@dataclass(frozen=True)
class MediaLabel:
    """What the list shows for one file, and the text that a search by name reads.

    creator is "" when it is not known. from_info says that the info file was there.
    """

    title: str
    creator: str
    searched: str
    from_info: bool = False


def file_title(path: PurePosixPath) -> str:
    """The file name without its suffix and without the id in brackets."""
    return re.sub(r"\s*\[[^\]]+\]$", "", path.stem) or path.stem


def folder_creator(shown_path: PurePosixPath) -> str:
    """The creator that the folders of shown_path name, or ""."""
    folders = shown_path.parts[:-1]
    for folder in folders:
        if folder.startswith(_POSTS_BY):
            return known(folder.removeprefix(_POSTS_BY))
    # config/yt-dlp.conf writes <Site>/<creator>/<file>. The second folder of
    # instagram/ is the login of the owner, and that of youtube/ can be a playlist.
    if len(folders) != 2 or folders[0] in {"instagram", "youtube"}:
        return ""
    return known(folders[1])


def known(name: str) -> str:
    """name, or "" when it only says that the value is not known."""
    return "" if name.strip().lower() in _NOT_KNOWN else name.strip()


def label_of_name(shown_path: PurePosixPath) -> MediaLabel:
    """The label that the path alone gives."""
    title, creator = file_title(shown_path), folder_creator(shown_path)
    return MediaLabel(title, creator, searched_text(shown_path, title, creator))


def label_of_file(media: Path, shown_path: PurePosixPath) -> MediaLabel:
    """The label from the info file of media, filled up from its path."""
    info = read_info(media.with_suffix(".info.json"))
    by_name = label_of_name(shown_path)
    title = post_title(info) or by_name.title
    creator = known(encodable(author_name(info))) or by_name.creator
    channel = known(first_line(info.get("channel"), MAX_AUTHOR_CHARS))
    return MediaLabel(
        title=title,
        creator=creator,
        # Each file that its path finds is also found after the info file is read.
        searched=searched_text(shown_path, title, creator, channel, by_name.searched),
        from_info=bool(info),
    )


def searched_text(shown_path: PurePosixPath, *names: str) -> str:
    """The names and the file name of one file, in the form that a search compares."""
    return comparable("\n".join((*names, shown_path.stem)))


def post_title(info: dict[str, Any]) -> str:
    """The title of the post, or the first line of its text when it has no title."""
    title = first_line(info.get("title"))
    if title and not only_names_creator(title, info):
        return title
    return first_line(info.get("description"))


def only_names_creator(title: str, info: dict[str, Any]) -> bool:
    """True for a title such as "Video by ada" of a post of ada."""
    match = _TITLE_WITHOUT_WORDS.fullmatch(title)
    if match is None:
        return False
    names = [info.get(key) for key in ("channel", "uploader", "uploader_id")]
    of_instagram = str(info.get("extractor_key")).startswith("Instagram")
    return of_instagram or match.group(1) in names


def encodable(text: str) -> str:
    """text without half characters, which JSON can hold and UTF-8 cannot."""
    return text.encode("utf-8", "replace").decode("utf-8")


def first_line(text: object, most: int = MAX_TITLE_CHARS) -> str:
    """The first line of text that has a letter or a digit, at most most characters long."""
    if not isinstance(text, str):
        return ""
    for line in text.splitlines():
        if any(character.isalnum() for character in line):
            return encodable(" ".join(line.split())[:most])
    return ""


def comparable(text: str) -> str:
    """text without a difference of case or of the Unicode form of an umlaut.

    macOS can name a file with the letter and its dots as two characters.
    """
    return unicodedata.normalize("NFC", text).casefold()
