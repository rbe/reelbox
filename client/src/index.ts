// Typed fetch client for the reelbox HTTP API.
// Types are generated from shared/openapi.json into shared/types.ts, then copied here.

import type { components } from "./generated.js";
import { validateRequest, validateResponse } from "./validate.js";

export { validateRequest, validateResponse };

type Schemas = components["schemas"];

export type CommandResult = Schemas["CommandResult"];

export class ReelboxClientError extends Error {
  readonly status: number;
  readonly body?: Schemas["Error"];

  constructor(message: string, status: number, body?: Schemas["Error"]) {
    super(message);
    this.name = "ReelboxClientError";
    this.status = status;
    this.body = body;
  }
}

export interface ReelboxClientOptions {
  baseUrl: string;
  fetch?: typeof fetch;
  // The token of ORGME_TOKEN_FILE, when the API has one.
  token?: string;
}

interface Call {
  method: "get" | "post" | "put";
  path: string;
  // The path of the contract, such as /jobs/{id}, when it differs from path.
  specPath?: string;
  body?: unknown;
  // Headers of this call, such as Range.
  headers?: Record<string, string>;
}

function contractPath(call: Call): string {
  return call.specPath ?? call.path.split("?")[0];
}

async function fetchCall(
  baseUrl: string,
  fetchImpl: typeof fetch,
  headers: Record<string, string>,
  call: Call,
): Promise<Response> {
  const payload = call.method === "get" ? undefined : (call.body ?? {});
  const requestErrors = validateRequest(contractPath(call), call.method, payload ?? {});
  if (requestErrors.length > 0) {
    throw new ReelboxClientError(
      `Request does not match the OpenAPI schema: ${requestErrors.join("; ")}`,
      0,
    );
  }
  return fetchImpl(`${baseUrl}${call.path}`, {
    method: call.method.toUpperCase(),
    headers: {
      accept: "application/json",
      ...(payload === undefined ? {} : { "content-type": "application/json" }),
      ...call.headers,
      ...headers,
    },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
}

async function readJson<T>(call: Call, response: Response): Promise<T> {
  const text = await response.text();
  let parsed: unknown;
  try {
    parsed = text === "" ? null : JSON.parse(text) as unknown;
  } catch {
    throw new ReelboxClientError("Response was not JSON.", response.status);
  }
  const errors = validateResponse(contractPath(call), call.method, String(response.status), parsed);
  if (errors.length > 0) {
    throw new ReelboxClientError(
      `Response does not match the OpenAPI schema: ${errors.join("; ")}`,
      response.status,
    );
  }
  if (response.status === 200 || response.status === 202) {
    return parsed as T;
  }
  const errorBody = parsed as Schemas["Error"];
  throw new ReelboxClientError(errorBody.error, response.status, errorBody);
}

export function createReelboxClient(options: ReelboxClientOptions) {
  const baseUrl = options.baseUrl.replace(/\/$/, "");
  const fetchImpl = options.fetch ?? fetch;
  const headers: Record<string, string> = options.token
    ? { authorization: `Bearer ${options.token}` }
    : {};
  const fetchItem = (item: Call) => fetchCall(baseUrl, fetchImpl, headers, item);
  const send = async <T>(item: Call) => readJson<T>(item, await fetchItem(item));
  const call = <T>(path: string, body: unknown) => send<T>({ method: "post", path, body });
  const get = <T>(path: string, specPath?: string) => send<T>({ method: "get", path, specPath });
  const query = (name: string, value: string) => `?${name}=${encodeURIComponent(value)}`;
  return {
    health() {
      return get<Schemas["Health"]>("/health");
    },
    jobs() {
      return get<Schemas["JobList"]>("/jobs");
    },
    job(id: string) {
      return get<Schemas["JobState"]>(`/jobs/${encodeURIComponent(id)}`, "/jobs/{id}");
    },
    startDownload(body: Schemas["DownloadJobRequest"]) {
      return call<Schemas["JobStarted"]>("/jobs/download", body);
    },
    startSync(body: Schemas["SyncJobRequest"]) {
      return call<Schemas["JobStarted"]>("/jobs/sync", body);
    },
    startTranscribe(body: Schemas["TranscribeJobRequest"]) {
      return call<Schemas["JobStarted"]>("/jobs/transcribe", body);
    },
    startModel(body: Schemas["ModelJobRequest"]) {
      return call<Schemas["JobStarted"]>("/jobs/model", body);
    },
    /** Files of the downloads folder, newest first, 2000 without a limit. name filters by title, creator, and file name. */
    media(part: { offset?: number; limit?: number; name?: string } = {}) {
      const { offset = 0, limit = 2000, name } = part;
      const words = name ? `&q=${encodeURIComponent(name)}` : "";
      return get<Schemas["MediaList"]>(`/media?offset=${offset}&limit=${limit}${words}`, "/media");
    },
    /** The unread answer with the bytes of one file, or of the part that range names, as bytes=0-99. */
    async mediaFile(mediaPath: string, range?: string): Promise<Response> {
      const item: Call = {
        method: "get",
        path: `/media/file${query("path", mediaPath)}`,
        headers: { accept: "*/*", ...(range === undefined ? {} : { range }) },
      };
      const response = await fetchItem(item);
      return response.ok ? response : readJson<never>(item, response);
    },
    transcript(mediaPath: string) {
      return get<Schemas["Transcript"]>(`/transcripts/text${query("path", mediaPath)}`);
    },
    search(words: string) {
      return get<Schemas["SearchHits"]>(`/search${query("q", words)}`);
    },
    /** Files that came on the days from to to, each as YYYY-MM-DD. */
    timeline(from: string, to: string) {
      const days = `${query("from", from)}&to=${encodeURIComponent(to)}`;
      return get<Schemas["TimelineItems"]>(`/timeline${days}`);
    },
    exportRecord(mediaPath: string) {
      return get<Schemas["ExportRecord"]>(`/export${query("path", mediaPath)}`);
    },
    tools() {
      return get<Schemas["ToolList"]>("/tools");
    },
    allowedHosts() {
      return get<Schemas["AllowedHosts"]>("/settings/allowed-hosts");
    },
    setAllowedHosts(body: Schemas["AllowedHosts"]) {
      return send<Schemas["AllowedHosts"]>({ method: "put", path: "/settings/allowed-hosts", body });
    },
    models() {
      return get<Schemas["ModelList"]>("/models");
    },
    doctor(body: Schemas["DoctorRequest"] = {}) {
      return call<Schemas["DoctorResult"]>("/doctor", body);
    },
    download(body: Schemas["DownloadRequest"]) {
      return call<Schemas["DownloadResult"]>("/download", body);
    },
    instagramSaved(body: Schemas["InstagramSavedRequest"]) {
      return call<Schemas["InstagramSavedResult"]>("/instagram/saved", body);
    },
    instagramAccount(body: Schemas["InstagramAccountRequest"]) {
      return call<Schemas["InstagramAccountResult"]>("/instagram/account", body);
    },
    instagramCollections(body: Schemas["InstagramCollectionsRequest"]) {
      return call<Schemas["InstagramCollectionsResult"]>("/instagram/collections", body);
    },
    youtubeSaved(body: Schemas["YoutubeSavedRequest"] = {}) {
      return call<Schemas["YoutubeSavedResult"]>("/youtube/saved", body);
    },
    youtubeAccount(body: Schemas["YoutubeAccountRequest"]) {
      return call<Schemas["YoutubeAccountResult"]>("/youtube/account", body);
    },
    run(body: Schemas["RunRequest"] = {}) {
      return call<Schemas["RunResult"]>("/run", body);
    },
    transcribe(body: Schemas["TranscribeRequest"] = {}) {
      return call<Schemas["TranscribeResult"]>("/transcribe", body);
    },
    instagramCookies(body: Schemas["InstagramCookiesRequest"] = {}) {
      return call<Schemas["InstagramCookiesResult"]>("/instagram/cookies", body);
    },
  };
}

export type ReelboxClient = ReturnType<typeof createReelboxClient>;
