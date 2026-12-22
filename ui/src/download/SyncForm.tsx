import { Btn, Card } from "@rbe/orgme-ui";
import { type FormEvent, useState } from "react";
import {
  ApiProblem,
  hostAllowed,
  type IncludeMode,
  startSync,
  type SyncRequest,
  type SyncSource,
} from "../api";
import { useApiBase } from "../apiBase";
import type { Translate } from "../language";
import { problemText } from "../Problem";

/** The host that a sync of each source reaches. The button names it. */
export const SYNC_HOSTS: Record<SyncSource, string> = {
  instagram: "instagram.com",
  youtube: "youtube.com",
};
export const DEFAULT_LIMIT = 50;
export const MAX_LIMIT = 500;

const USERNAME_KEY = "reelbox.instagramUsername";
const SOURCES: readonly SyncSource[] = ["instagram", "youtube"];
const INCLUDE_MODES: readonly IncludeMode[] = ["all", "videos", "reels"];
const PLAYLISTS = ["watch-later", "liked", "address"] as const;
type Playlist = (typeof PLAYLISTS)[number];

// The sync of saved posts: one source, its list, the most new files, and one
// button that names the host. Only the button starts it (decision 12 of
// ADR-0025 of rbe/finanzdesk).
export function SyncForm({ t, hosts }: { t: Translate; hosts: string[] }) {
  const apiBase = useApiBase();
  const [source, setSource] = useState<SyncSource>("instagram");
  const [username, setUsername] = useState(
    () => window.localStorage.getItem(USERNAME_KEY) ?? "",
  );
  const [collection, setCollection] = useState("");
  const [include, setInclude] = useState<IncludeMode>("all");
  const [playlist, setPlaylist] = useState<Playlist>("watch-later");
  const [address, setAddress] = useState("");
  const [limit, setLimit] = useState(String(DEFAULT_LIMIT));
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState("");
  const host = SYNC_HOSTS[source];
  const allowed = hostAllowed(host, hosts);

  function request(): SyncRequest {
    if (source === "instagram") {
      const name = collection.trim();
      return {
        source,
        username: username.trim(),
        ...(name && { collection: name }),
        include,
        limit: Number(limit),
      };
    }
    return {
      source,
      playlist: playlist === "address" ? address.trim() : playlist,
      limit: Number(limit),
    };
  }

  async function sync(event: FormEvent) {
    event.preventDefault();
    setMessage("");
    setProblem("");
    try {
      await startSync(apiBase, request());
      if (source === "instagram")
        window.localStorage.setItem(USERNAME_KEY, username.trim());
      setMessage(t("syncQueued"));
    } catch (error) {
      setProblem(syncProblemText(error, source, t));
    }
  }

  return (
    <Card title={t("syncTitle")}>
      <p>{t("syncIntro")}</p>
      <form className="reelbox-sync" onSubmit={sync}>
        <label>
          {t("syncSource")}
          <select
            value={source}
            onChange={(event) => setSource(event.target.value as SyncSource)}
          >
            {SOURCES.map((item) => (
              <option key={item} value={item}>
                {t(`source_${item}`)}
              </option>
            ))}
          </select>
        </label>
        {source === "instagram" ? (
          <>
            <label>
              {t("instagramUsername")}
              <input
                required
                autoCapitalize="none"
                autoComplete="off"
                spellCheck={false}
                value={username}
                onChange={(event) => setUsername(event.target.value)}
              />
            </label>
            <label>
              {t("collection")}
              <input
                value={collection}
                onChange={(event) => setCollection(event.target.value)}
              />
            </label>
            <label>
              {t("include")}
              <select
                value={include}
                onChange={(event) =>
                  setInclude(event.target.value as IncludeMode)
                }
              >
                {INCLUDE_MODES.map((item) => (
                  <option key={item} value={item}>
                    {t(`include_${item}`)}
                  </option>
                ))}
              </select>
            </label>
          </>
        ) : (
          <>
            <label>
              {t("playlist")}
              <select
                value={playlist}
                onChange={(event) =>
                  setPlaylist(event.target.value as Playlist)
                }
              >
                {PLAYLISTS.map((item) => (
                  <option key={item} value={item}>
                    {t(`playlist_${item}`)}
                  </option>
                ))}
              </select>
            </label>
            {playlist === "address" && (
              <label>
                {t("playlistAddress")}
                <input
                  type="url"
                  required
                  value={address}
                  placeholder="https://www.youtube.com/playlist?list=…"
                  onChange={(event) => setAddress(event.target.value)}
                />
              </label>
            )}
          </>
        )}
        <label>
          {t("syncLimit")}
          <input
            type="number"
            required
            min={1}
            max={MAX_LIMIT}
            step={1}
            value={limit}
            onChange={(event) => setLimit(event.target.value)}
          />
        </label>
        <Btn type="submit" disabled={!allowed}>
          {t("syncFrom", { host })}
        </Btn>
      </form>
      {!allowed && (
        <p className="reelbox-note">{t("hostNotAllowed", { host })}</p>
      )}
      {message && (
        <p role="status">
          {message} <a href="jobs">{t("openJobs")}</a>
        </p>
      )}
      {problem && <p role="alert">{problem}</p>}
    </Card>
  );
}

/** The text of a refused sync. Status 409 is a jar without a usable login. */
function syncProblemText(
  error: unknown,
  source: SyncSource,
  t: Translate,
): string {
  if (error instanceof ApiProblem && error.status === 409)
    return t("loginMissing", {
      host: SYNC_HOSTS[source],
      file: `${source}/cookies.txt`,
    });
  return problemText(error, t);
}
