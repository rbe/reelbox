import { Badge, Card, EmptyState, PageHead } from "@rbe/orgme-ui";
import { useCallback, useState } from "react";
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
import type { Translate } from "../language";
import { FirstMedia, MoreMedia } from "../MoreMedia";
import { LoadState, Problem } from "../Problem";
import { TranscriptText } from "../TranscriptText";
import { useSendTo } from "../sendTo";
import { useLoad } from "../useLoad";
import { useMedia } from "../useMedia";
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

const EVERY_KIND: readonly MediaKind[] = ["video", "audio", "image"];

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

// The list loads its next part when the reader scrolls to its end. When the
// shell gives targets, the owner selects files and sends them to another
// subsystem.
function DownloadList({ t }: { t: Translate }) {
  const sendTo = useSendTo();
  const media = useMedia(EVERY_KIND);
  const [selected, setSelected] = useState<string[]>([]);
  const files = media.items ?? [];
  return (
    <>
      <PageHead title={t("downloadsTitle")} sub={t("downloadsIntro")} />
      <Card>
        <FirstMedia media={media} loading={t("loadingDownloads")} t={t} />
        {media.items?.length === 0 && (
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
      </Card>
    </>
  );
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
