import { Btn } from "@rbe/orgme-ui";
import { useEffect, useRef } from "react";
import type { Translate } from "./language";
import { LoadState, Problem } from "./Problem";
import type { LoadedMedia } from "./useMedia";

// The end of a list of files: how many of all files show, and the button for
// the next part. With onScroll the next part also loads when the reader
// reaches the end of the list.
export function MoreMedia({
  media,
  onScroll = false,
  t,
}: {
  media: LoadedMedia;
  onScroll?: boolean;
  t: Translate;
}) {
  const end = useRef<HTMLDivElement>(null);
  const { items, total, hasMore, error, loading, loadNext } = media;
  const waits = onScroll && hasMore && !loading && error === undefined;
  useEffect(() => {
    if (!waits || !end.current || typeof IntersectionObserver !== "function")
      return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) loadNext();
    });
    observer.observe(end.current);
    return () => observer.disconnect();
  }, [waits, loadNext]);
  if (!items || items.length === 0) return null;
  return (
    <div ref={end} className="reelbox-more">
      <p className="reelbox-note" role="status">
        {t("shownFiles", {
          shown: items.length.toLocaleString(t("locale")),
          total: Math.max(total, items.length).toLocaleString(t("locale")),
        })}
      </p>
      {error !== undefined && <Problem error={error} t={t} retry={loadNext} />}
      {hasMore && error === undefined && (
        <Btn
          variant="secondary"
          onClick={() => {
            // A disabled button loses the focus of the keyboard.
            if (!loading) loadNext();
          }}
        >
          {loading ? t("loadingDownloads") : t("showMoreFiles")}
        </Btn>
      )}
    </div>
  );
}

/** The loading text or the error of a list that has no part yet. */
export function FirstMedia({
  media,
  loading,
  t,
}: {
  media: LoadedMedia;
  loading: string;
  t: Translate;
}) {
  if (media.items && (media.items.length > 0 || media.error === undefined))
    return null;
  const { error, loadNext: reload } = media;
  const load = { data: undefined, error, loading: media.loading, reload };
  return <LoadState load={load} loading={loading} t={t} />;
}
