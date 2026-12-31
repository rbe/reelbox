import { useCallback, useEffect, useState } from "react";
import { type MediaItem, type MediaKind, listMedia } from "./api";
import { useApiBase } from "./apiBase";

/** The number of files that a page asks for at once. */
export const MEDIA_PART = 500;

export interface LoadedMedia {
  /** The files so far, newest first. Undefined until the first answer. */
  items: MediaItem[] | undefined;
  /** The number of all files on the machine that match. */
  total: number;
  /** True while files are missing in items. */
  hasMore: boolean;
  error: unknown;
  loading: boolean;
  /** Loads the next part, or the same part again after an error. */
  loadNext: () => void;
}

interface Parts {
  items: MediaItem[] | undefined;
  next: number;
  total: number;
}

const NOTHING: Parts = { items: undefined, next: 0, total: 0 };

// A file that comes while the page is open moves the older files down, so the
// next part can repeat a file that the page already has.
function joined(known: MediaItem[], part: MediaItem[]): MediaItem[] {
  const paths = new Set(known.map((item) => item.path));
  const fresh = part.filter((item) => !paths.has(item.path));
  return [...known, ...fresh].sort((a, b) => b.modified - a.modified);
}

// A file that goes while the page is open moves the older files up, past the
// start of this part. The next part goes back by the number of these files.
function withPart(
  known: Parts,
  offset: number,
  { items, total }: { items: MediaItem[]; total: number },
): Parts {
  const gone = offset === 0 ? 0 : Math.max(0, known.total - total);
  return {
    items: joined(known.items ?? [], items),
    next: gone > 0 ? Math.max(0, offset - gone) : offset + items.length,
    // An empty part ends the list when no file is gone.
    total: items.length === 0 && gone === 0 ? offset : total,
  };
}

/** The downloaded files of kinds in parts of MEDIA_PART. kinds must be a constant. */
export function useMedia(kinds: readonly MediaKind[]): LoadedMedia {
  const apiBase = useApiBase();
  const [parts, setParts] = useState(NOTHING);
  const [error, setError] = useState<unknown>(undefined);
  const [loading, setLoading] = useState(true);
  const [request, setRequest] = useState({ offset: 0 });
  const { next } = parts;
  const loadNext = useCallback(() => {
    setLoading(true);
    setError(undefined);
    setRequest({ offset: next });
  }, [next]);
  useEffect(() => {
    let current = true;
    const { offset } = request;
    listMedia(apiBase, { kinds, offset, limit: MEDIA_PART }).then(
      (part) => {
        if (!current) return;
        setParts((known) => withPart(known, offset, part));
        setLoading(false);
      },
      (problem: unknown) => {
        if (!current) return;
        setError(problem);
        setLoading(false);
      },
    );
    return () => {
      current = false;
    };
  }, [apiBase, kinds, request]);
  return {
    items: parts.items,
    total: parts.total,
    hasMore: parts.next < parts.total,
    error,
    loading,
    loadNext,
  };
}
