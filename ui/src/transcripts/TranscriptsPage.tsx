import { Badge, Btn, Card, EmptyState, PageHead } from "@rbe/orgme-ui";
import { type FormEvent, useCallback, useState } from "react";
import {
  type MediaItem,
  type ModelState,
  listMedia,
  listModels,
  readTranscript,
  searchTranscripts,
  startModel,
  startTranscribe,
  transcriptHref,
  type SearchHit,
} from "../api";
import { useApiBase } from "../apiBase";
import type { Translate } from "../language";
import { Problem, problemText } from "../Problem";
import { useLoad } from "../useLoad";

/** The model that a new transcript uses until the reader picks another. */
export const DEFAULT_MODEL = "medium";

function chosenPath(): string {
  return new URLSearchParams(window.location.search).get("path")?.trim() ?? "";
}

// The Transcripts page: the search, the files with their transcripts, and the
// models. With ?path= it shows the transcript of one file.
export function TranscriptsPage({ t }: { t: Translate }) {
  const path = chosenPath();
  return path ? <TranscriptView t={t} path={path} /> : <TranscriptList t={t} />;
}

function TranscriptView({ t, path }: { t: Translate; path: string }) {
  const apiBase = useApiBase();
  const load = useCallback(
    () => readTranscript(apiBase, path),
    [apiBase, path],
  );
  const transcript = useLoad(load);
  const missing =
    transcript.error instanceof Error &&
    "status" in transcript.error &&
    transcript.error.status === 404;
  return (
    <>
      <PageHead
        title={transcript.data?.title ?? t("transcriptsTitle")}
        sub={path}
      >
        <a href="transcripts">{t("back")}</a>
      </PageHead>
      {transcript.loading && <p role="status">{t("loadingTranscript")}</p>}
      {missing && <EmptyState>{t("noTranscriptFile")}</EmptyState>}
      {transcript.error !== undefined && !missing && (
        <Problem error={transcript.error} t={t} retry={transcript.reload} />
      )}
      {transcript.data && (
        <Card>
          {transcript.data.text.trim() ? (
            <p className="reelbox-text">{transcript.data.text}</p>
          ) : (
            <EmptyState>{t("emptyTranscript")}</EmptyState>
          )}
        </Card>
      )}
    </>
  );
}

function TranscriptList({ t }: { t: Translate }) {
  const apiBase = useApiBase();
  const loadMedia = useCallback(() => listMedia(apiBase), [apiBase]);
  const loadModels = useCallback(() => listModels(apiBase), [apiBase]);
  const media = useLoad(loadMedia);
  const sounds = media.data?.filter((item) => item.kind !== "image");
  const models = useLoad(loadModels);
  const [model, setModel] = useState(DEFAULT_MODEL);
  const present =
    models.data?.models.find((item) => item.name === model)?.present ?? false;
  return (
    <>
      <PageHead title={t("transcriptsTitle")} sub={t("transcriptsIntro")} />
      <Search t={t} />
      <Card>
        <label>
          {t("model")}{" "}
          <select
            value={model}
            onChange={(event) => setModel(event.target.value)}
          >
            {(
              models.data?.models ?? [{ name: DEFAULT_MODEL, present: false }]
            ).map((item) => (
              <option key={item.name} value={item.name}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        {models.data && !present && (
          <p className="reelbox-note">{t("modelMissing", { model })}</p>
        )}
        {media.error !== undefined && (
          <Problem error={media.error} t={t} retry={media.reload} />
        )}
        {media.data === undefined && media.error === undefined && (
          <p role="status">{t("loadingMedia")}</p>
        )}
        {sounds?.length === 0 && <EmptyState>{t("noMedia")}</EmptyState>}
        {sounds && sounds.length > 0 && (
          <ul className="reelbox-list">
            {sounds.map((item) => (
              <MediaRow
                key={item.path}
                item={item}
                model={model}
                canRun={present}
                t={t}
              />
            ))}
          </ul>
        )}
      </Card>
      {models.error !== undefined && (
        <Problem error={models.error} t={t} retry={models.reload} />
      )}
      {models.data && (
        <Models t={t} models={models.data.models} host={models.data.host} />
      )}
    </>
  );
}

function MediaRow({
  item,
  model,
  canRun,
  t,
}: {
  item: MediaItem;
  model: string;
  canRun: boolean;
  t: Translate;
}) {
  const apiBase = useApiBase();
  const [message, setMessage] = useState("");
  async function transcribe() {
    try {
      await startTranscribe(apiBase, item.path, model);
      setMessage(t("transcribeQueued", { title: item.title }));
    } catch (error) {
      setMessage(problemText(error, t));
    }
  }
  return (
    <li>
      <span className="reelbox-grow">
        {item.transcript ? (
          <a
            href={transcriptHref(item.path)}
            aria-label={t("openTranscript", { title: item.title })}
          >
            {item.title}
          </a>
        ) : (
          item.title
        )}{" "}
        <Badge tone={item.transcript ? "ok" : "neutral"}>
          {item.transcript ? t("hasTranscript") : t("noTranscript")}
        </Badge>
      </span>
      <Btn
        variant="secondary"
        size="sm"
        disabled={!canRun}
        onClick={() => void transcribe()}
      >
        {item.transcript ? t("transcribeAgain") : t("transcribe")}
      </Btn>
      {message && <span role="status">{message}</span>}
    </li>
  );
}

function Search({ t }: { t: Translate }) {
  const apiBase = useApiBase();
  const [words, setWords] = useState("");
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  async function search(event: FormEvent) {
    event.preventDefault();
    if (!words.trim()) return;
    setBusy(true);
    setProblem("");
    try {
      setHits(await searchTranscripts(apiBase, words));
    } catch (error) {
      setHits(null);
      setProblem(problemText(error, t));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card>
      <form className="reelbox-row" role="search" onSubmit={search}>
        <label className="reelbox-grow">
          {t("searchLabel")}
          <input
            type="search"
            value={words}
            onChange={(event) => setWords(event.target.value)}
          />
        </label>
        <Btn type="submit" variant="secondary">
          {t("searchButton")}
        </Btn>
      </form>
      {busy && <p role="status">{t("searching")}</p>}
      {problem && <p role="alert">{problem}</p>}
      {hits?.length === 0 && <EmptyState>{t("noHits")}</EmptyState>}
      {hits && hits.length > 0 && (
        <>
          <p>{t("hitCount", { count: hits.length })}</p>
          <ul className="reelbox-hits">
            {hits.map((hit) => (
              <li key={hit.href}>
                <a href={hit.href}>{hit.title}</a>
                <p>{hit.text}</p>
              </li>
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}

function Models({
  t,
  models,
  host,
}: {
  t: Translate;
  models: ModelState[];
  host: string;
}) {
  const apiBase = useApiBase();
  const [message, setMessage] = useState("");
  async function fetchModel(model: string) {
    try {
      await startModel(apiBase, model);
      setMessage(t("modelQueued", { model }));
    } catch (error) {
      setMessage(problemText(error, t));
    }
  }
  return (
    <Card title={t("modelsTitle")}>
      <p>{t("modelsIntro")}</p>
      <ul className="reelbox-list">
        {models.map((item) => (
          <li key={item.name}>
            <span className="reelbox-grow">
              {item.name}{" "}
              <Badge tone={item.present ? "ok" : "neutral"}>
                {item.present ? t("modelPresent") : t("modelAbsent")}
              </Badge>
            </span>
            {!item.present && (
              <Btn
                variant="secondary"
                size="sm"
                onClick={() => void fetchModel(item.name)}
              >
                {t("downloadModel", { model: item.name, host })}
              </Btn>
            )}
          </li>
        ))}
      </ul>
      {message && <p role="status">{message}</p>}
    </Card>
  );
}
