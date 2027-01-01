import { useCallback, useEffect, useState } from "react";
import {
  type MediaItem,
  type MediaKind,
  type MediaList,
  listMedia,
} from "./api";
import { useApiBase } from "./apiBase";

/** Which files a list shows, and how many it asks for at once. */
export interface MediaChoice {
  /** Must be a constant. */
  kinds: readonly MediaKind[];
  /** Words of the title, the creator, or the file name. "" for every file. */
  name?: string;
  part: number;
}

export interface LoadedMedia {
  /** The files so far, newest first. Undefined until the first answer. */
  items: MediaItem[] | undefined;
  /** The number of all files on the machine that match. */
  total: number;
  /** The number of files whose title and creator the API still reads. */
  unread: number;
  /** True while the API compares the downloads folder with its list. */
  updating: boolean;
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
  unread: number;
  updating: boolean;
  /** The number of questions for news in a row that brought none. */
  quiet: number;
}

const NOTHING: Parts = {
  items: undefined,
  next: 0,
  total: 0,
  unread: 0,
  updating: false,
  quiet: 0,
};

// A part can repeat a file that the page already has. The newer answer counts,
// because the API can know its title only then.
function joined(known: MediaItem[], part: MediaItem[]): MediaItem[] {
  const files = new Map([...known, ...part].map((item) => [item.path, item]));
  return [...files.values()].sort((a, b) => b.modified - a.modified);
}

/** One question to the API. total is the total that the page knew then. */
interface Request {
  offset: number;
  limit: number;
  total: number;
  /** True when the page asks by itself for news of the files that it shows. */
  refresh?: boolean;
}

/** The pause before a question for news, while the API still changes the list. */
const REFRESH_MS = 1000;
/** The longest pause. Each question without news doubles the pause up to it. */
const MAX_REFRESH_MS = 10_000;

/** The most files that the API answers at once. */
const MAX_LIMIT = 2000;

// A file that comes while the page is open can be anywhere in front of this
// part, also when a search finds more files than before. So the page asks
// again for everything from the newest file to the end of this part.
function repeated(request: Request, part: MediaList): Request | undefined {
  if (request.offset === 0 || part.total <= request.total) return undefined;
  const covered = request.offset + part.items.length;
  return {
    offset: 0,
    limit: Math.min(MAX_LIMIT, Math.max(covered, request.limit)),
    total: part.total,
  };
}

// A file that goes while the page is open moves the older files up, past the
// start of this part. The next part goes back by the number of these files.
function withPart(known: Parts, request: Request, part: MediaList): Parts {
  const { offset } = request;
  const gone = offset === 0 ? 0 : Math.max(0, request.total - part.total);
  if (request.refresh) return refreshed(known, request, part);
  return {
    items: joined(known.items ?? [], part.items),
    next: gone > 0 ? Math.max(0, offset - gone) : offset + part.items.length,
    // An empty part ends the list when no file is gone.
    total: part.items.length === 0 && gone === 0 ? offset : part.total,
    unread: part.unread,
    updating: part.updating,
    quiet: 0,
  };
}

// News of the files that the page shows. They replace the front of the list, so
// a file that is gone goes here too. Files after the limit stay as they are.
function refreshed(known: Parts, request: Request, part: MediaList): Parts {
  // The limit counts new files too, so the time says which files come after it.
  const paths = new Set(part.items.map((item) => item.path));
  const last = part.items.at(-1)?.modified ?? 0;
  const rest = (known.items ?? [])
    .slice(known.next > request.limit ? 0 : known.items?.length)
    .filter((item) => item.modified <= last && !paths.has(item.path));
  const items = joined(rest, part.items);
  const same =
    known.total === part.total &&
    known.unread === part.unread &&
    known.updating === part.updating;
  return {
    items,
    next: items.length,
    total: part.total,
    unread: part.unread,
    updating: part.updating,
    quiet: same ? known.quiet + 1 : 0,
  };
}

/**
 * The downloaded files of a choice, one part after the other. A list with
 * another choice starts anew, so its component needs the choice as its key.
 */
export function useMedia({
  kinds,
  name = "",
  part: limit,
}: MediaChoice): LoadedMedia {
  const apiBase = useApiBase();
  const [parts, setParts] = useState(NOTHING);
  const [error, setError] = useState<unknown>(undefined);
  const [loading, setLoading] = useState(true);
  const [request, setRequest] = useState<Request>({
    offset: 0,
    limit,
    total: 0,
  });
  const { next, total } = parts;
  const loadNext = useCallback(() => {
    setLoading(true);
    setError(undefined);
    setRequest({ offset: next, limit, total });
  }, [next, limit, total]);
  useEffect(() => {
    let current = true;
    listMedia(apiBase, {
      kinds,
      name,
      offset: request.offset,
      limit: request.limit,
    }).then(
      (part) => {
        if (!current) return;
        const again = repeated(request, part);
        if (again) {
          setRequest(again);
          return;
        }
        setParts((known) => withPart(known, request, part));
        setError(undefined);
        setLoading(false);
      },
      (problem: unknown) => {
        if (!current) return;
        setError(problem);
        setLoading(false);
        // The page asks for news again after a longer pause.
        setParts((known) => ({ ...known, quiet: known.quiet + 1 }));
      },
    );
    return () => {
      current = false;
    };
  }, [apiBase, kinds, name, request]);
  const changes = parts.updating || parts.unread > 0;
  useEffect(() => {
    if (!changes || loading) return;
    const limitOfAll = Math.min(MAX_LIMIT, Math.max(limit, next));
    const timer = setTimeout(
      () =>
        setRequest({ offset: 0, limit: limitOfAll, total: 0, refresh: true }),
      Math.min(MAX_REFRESH_MS, REFRESH_MS * 2 ** parts.quiet),
    );
    return () => clearTimeout(timer);
    // Each answer makes new parts, and with them the next question.
  }, [changes, loading, limit, next, parts]);
  return {
    items: parts.items,
    total: parts.total,
    unread: parts.unread,
    updating: parts.updating,
    hasMore: parts.next < parts.total,
    error,
    loading,
    loadNext,
  };
}
