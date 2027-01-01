import { Badge, Card, EmptyState, PageHead } from "@rbe/orgme-ui";
import { useCallback, useEffect, useState } from "react";
import {
  type MediaItem,
  type MediaKind,
  chosenPath,
  downloadHref,
  findMedia,
  mediaFileUrl,
  readTranscript,
} from "../api";
import { useApiBase } from "../apiBase";
import type { TextKey, Translate } from "../language";
import { FirstMedia, MoreMedia } from "../MoreMedia";
import { LoadState, Problem } from "../Problem";
import { TranscriptText } from "../TranscriptText";
import { useSendTo } from "../sendTo";
import { useLoad } from "../useLoad";
import { useMedia } from "../useMedia";
import { useSettled } from "../useSettled";
import { FilterBar } from "./FilterBar";
import {
  FILE_KINDS,
  type KindFilter,
  rememberFilter,
  rememberPart,
  rememberedFilter,
  rememberedPart,
} from "./listChoice";
import { SendBar } from "./SendBar";

/** The size of a file in MB with one decimal, as the locale writes it. */
export function megabytes(size: number, locale: string): string {
  return (size / 1_000_000).toLocaleString(locale, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
}

/** The day of a file as the locale writes it, from its modification time in seconds. */
export function downloadDay(modified: number, locale: string): string {
  return new Date(modified * 1000).toLocaleDateString(locale, {
    dateStyle: "medium",
  });
}

const KINDS_OF: Record<KindFilter, readonly MediaKind[]> = {
  "": FILE_KINDS,
  video: ["video"],
  audio: ["audio"],
  image: ["image"],
};

/** The pause in the typing after which the search starts. */
const SEARCH_DELAY_MS = 300;

// The Downloaded page: every downloaded file, newest first. With ?path= it
// shows one file with its player and its transcript.
export function DownloadedPage({ t }: { t: Translate }) {
  const path = chosenPath();
  return path ? <DownloadedFile t={t} path={path} /> : <DownloadList t={t} />;
}

function DownloadedFile({ t, path }: { t: Translate; path: string }) {
  const apiBase = useApiBase();
  const load = useCallback(() => findMedia(apiBase, path), [apiBase, path]);
  const file = useLoad(load);
  return (
    <>
      <PageHead title={file.data?.title ?? t("downloadsTitle")} sub={path}>
        <a href="downloads">{t("back")}</a>
      </PageHead>
      <LoadState load={file} loading={t("loadingDownloads")} t={t} />
      {file.data === null && <EmptyState>{t("fileGone")}</EmptyState>}
      {file.data && <DownloadView t={t} item={file.data} />}
    </>
  );
}

// The filter, the search, and the files that both leave. Another choice starts
// the list anew, so the owner sends only files that the list shows.
function DownloadList({ t }: { t: Translate }) {
  const [filter, setFilter] = useState(rememberedFilter);
  const [part, setPart] = useState(rememberedPart);
  const [notice, setNotice] = useState("");
  const name = useSettled(filter.name.trim(), SEARCH_DELAY_MS);
  useEffect(() => rememberFilter(filter), [filter]);
  useEffect(() => rememberPart(part), [part]);
  return (
    <>
      <PageHead title={t("downloadsTitle")} sub={t("downloadsIntro")} />
      <Card>
        <FilterBar
          filter={filter}
          onFilter={setFilter}
          part={part}
          onPart={setPart}
          t={t}
        />
        {/* It stays on the page, so a screen reader reads each new text. */}
        <p className="reelbox-notice" role="status">
          {notice}
        </p>
        <DownloadResults
          key={JSON.stringify([filter.kind, name, part])}
          kind={filter.kind}
          name={name}
          part={part}
          onNotice={setNotice}
          t={t}
        />
      </Card>
    </>
  );
}

// The list loads its next part when the reader scrolls to its end. When the
// shell gives targets, the owner selects files and sends them to another
// subsystem.
function DownloadResults({
  kind,
  name,
  part,
  onNotice,
  t,
}: {
  kind: KindFilter;
  name: string;
  part: number;
  onNotice: (notice: string) => void;
  t: Translate;
}) {
  const sendTo = useSendTo();
  const media = useMedia({ kinds: KINDS_OF[kind], name, part });
  const [chosen, setSelected] = useState<string[]>([]);
  const files = media.items ?? [];
  // A file that is gone from the list is not sent.
  const listed = new Set(files.map((file) => file.path));
  const selected = chosen.filter((path) => listed.has(path));
  const empty = media.items?.length === 0;
  const filtered = name !== "" || kind !== "";
  const notice = noticeKeys({ ...media, empty, filtered, named: name !== "" })
    .map((key) => t(key))
    .join(" ");
  useEffect(() => onNotice(notice), [onNotice, notice]);
  return (
    <>
      <FirstMedia media={media} loading={t("loadingDownloads")} t={t} />
      {empty && !filtered && !media.updating && (
        <EmptyState>{t("noDownloads")}</EmptyState>
      )}
      {files.length > 0 && sendTo && (
        <SendBar
          sendTo={sendTo}
          selected={selected}
          sent={() => setSelected([])}
          t={t}
        />
      )}
      {files.length > 0 && (
        <ul className="reelbox-list reelbox-media">
          {files.map((entry) => (
            <DownloadRow
              key={entry.path}
              item={entry}
              t={t}
              selection={
                sendTo && {
                  chosen: selected.includes(entry.path),
                  toggle: () => setSelected(toggled(selected, entry.path)),
                }
              }
            />
          ))}
        </ul>
      )}
      <MoreMedia media={media} onScroll t={t} />
    </>
  );
}

/** The texts about a list that is empty or that the API still changes. */
function noticeKeys(list: {
  empty: boolean;
  filtered: boolean;
  named: boolean;
  updating: boolean;
  unread: number;
}): TextKey[] {
  const keys: TextKey[] = [];
  if (list.empty && list.filtered) keys.push("noMatch");
  // Each opening starts a check, so a list with files says nothing about it.
  if (list.empty && list.updating) keys.push("listUpdating");
  if (list.named && list.unread > 0) keys.push("namesUnread");
  return keys;
}

/** paths with path added, or without it when it was there. */
export function toggled(paths: string[], path: string): string[] {
  return paths.includes(path)
    ? paths.filter((entry) => entry !== path)
    : [...paths, path];
}

interface Selection {
  chosen: boolean;
  toggle: () => void;
}

function DownloadRow({
  item,
  t,
  selection,
}: {
  item: MediaItem;
  t: Translate;
  selection: Selection | undefined;
}) {
  return (
    <li>
      {selection && (
        <input
          type="checkbox"
          checked={selection.chosen}
          onChange={selection.toggle}
          aria-label={t("selectDownload", { title: item.title })}
        />
      )}
      <span className="reelbox-grow reelbox-title">
        <a
          href={downloadHref(item.path)}
          aria-label={t("openDownload", { title: item.title })}
        >
          {item.title}
        </a>{" "}
        <Badge tone="neutral">{t(`kindLabel_${item.kind}`)}</Badge>{" "}
        {item.transcript && <Badge tone="ok">{t("hasTranscript")}</Badge>}
        <span className="reelbox-creator">
          {item.creator ?? t("creatorUnknown")}
        </span>
      </span>
      <span className="reelbox-note">
        {t("downloadedOn", {
          date: downloadDay(item.modified, t("locale")),
          size: megabytes(item.size, t("locale")),
        })}
      </span>
    </li>
  );
}

function DownloadView({ item, t }: { item: MediaItem; t: Translate }) {
  const apiBase = useApiBase();
  const source = mediaFileUrl(apiBase, item.path);
  return (
    <>
      <Card>
        {item.kind === "video" && (
          <video
            className="reelbox-player"
            controls
            preload="metadata"
            src={source}
          />
        )}
        {item.kind === "audio" && (
          <audio
            className="reelbox-player"
            controls
            preload="metadata"
            src={source}
          />
        )}
        {item.kind === "image" && (
          <img className="reelbox-player" src={source} alt={item.title} />
        )}
        <p>{item.creator ?? t("creatorUnknown")}</p>
        <p className="reelbox-note">
          {t("downloadedOn", {
            date: downloadDay(item.modified, t("locale")),
            size: megabytes(item.size, t("locale")),
          })}
        </p>
      </Card>
      {item.kind !== "image" && <TranscriptCard item={item} t={t} />}
    </>
  );
}

function TranscriptCard({ item, t }: { item: MediaItem; t: Translate }) {
  const apiBase = useApiBase();
  const load = useCallback(
    () =>
      item.transcript
        ? readTranscript(apiBase, item.path)
        : Promise.resolve(null),
    [apiBase, item.path, item.transcript],
  );
  const transcript = useLoad(load);
  return (
    <Card title={t("transcriptTitle")}>
      {!item.transcript && (
        <p>
          {t("noTranscriptFile")}{" "}
          <a href="transcripts">{t("openTranscriptsPage")}</a>
        </p>
      )}
      {transcript.error !== undefined && (
        <Problem error={transcript.error} t={t} retry={transcript.reload} />
      )}
      {item.transcript &&
        transcript.data === undefined &&
        !transcript.error && <p role="status">{t("loadingTranscript")}</p>}
      {transcript.data && <TranscriptText text={transcript.data.text} t={t} />}
    </Card>
  );
}
