// The calls of the pages to the reelbox API (shared/openapi.json).

import type { components } from "../../shared/types";

// The generated types of shared/openapi.json (docs/adr/ADR-0004.md). A type of
// an answer or a request is a name of one of them and is not written here.
type Schemas = components["schemas"];

export type JobState = Schemas["JobState"];
/** The result of a job that is done. Only a sync counts its files. */
export type JobResult = NonNullable<Schemas["JobResult"]>;
export type MediaItem = Schemas["MediaItem"];
export type MediaList = Schemas["MediaList"];
export type MediaKind = MediaItem["kind"];
export type SearchHit = Schemas["SearchHit"];
export type ModelState = Schemas["ModelState"];
export type SyncRequest = Schemas["SyncJobRequest"];
export type SyncSource = SyncRequest["source"];
export type IncludeMode = NonNullable<SyncRequest["include"]>;

/** The file that ?path= of the page address names, or "". */
export function chosenPath(): string {
  return new URLSearchParams(window.location.search).get("path")?.trim() ?? "";
}

/** An answer of the API with a status of 400 or more, or no answer (status 0). */
export class ApiProblem extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiProblem";
    this.status = status;
  }
}

async function call<T>(
  apiBase: string,
  path: string,
  init?: RequestInit,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${apiBase}${path}`, {
      ...init,
      headers: { accept: "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiProblem(0, "");
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const text =
      body &&
      typeof body === "object" &&
      "error" in body &&
      typeof body.error === "string"
        ? body.error
        : "";
    throw new ApiProblem(response.status, text);
  }
  return body as T;
}

function send<T>(
  apiBase: string,
  method: string,
  path: string,
  body: unknown,
): Promise<T> {
  return call<T>(apiBase, path, {
    method,
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
}

export const listJobs = (apiBase: string) =>
  call<Schemas["JobList"]>(apiBase, "/jobs").then((answer) => answer.jobs);

/** The files of kinds that name matches, newest first: at most limit files after the first offset. */
export function listMedia(
  apiBase: string,
  part: {
    kinds: readonly MediaKind[];
    name: string;
    offset: number;
    limit: number;
  },
): Promise<MediaList> {
  const query = new URLSearchParams(part.kinds.map((kind) => ["kind", kind]));
  query.set("offset", String(part.offset));
  query.set("limit", String(part.limit));
  if (part.name) query.set("q", part.name);
  return call<MediaList>(apiBase, `/media?${query}`);
}

/** The one file at path, or null when it is not in the downloads folder. */
export const findMedia = (apiBase: string, path: string) =>
  call<MediaList>(apiBase, `/media?path=${encodeURIComponent(path)}`).then(
    (answer) => answer.items[0] ?? null,
  );

export const readTranscript = (apiBase: string, path: string) =>
  call<Schemas["Transcript"]>(
    apiBase,
    `/transcripts/text?path=${encodeURIComponent(path)}`,
  );

export const searchTranscripts = (apiBase: string, words: string) =>
  call<Schemas["SearchHits"]>(
    apiBase,
    `/search?q=${encodeURIComponent(words)}`,
  ).then((answer) => answer.hits);

export const readAllowedHosts = (apiBase: string) =>
  call<Schemas["AllowedHosts"]>(apiBase, "/settings/allowed-hosts").then(
    (answer) => answer.hosts,
  );

export const saveAllowedHosts = (apiBase: string, hosts: string[]) =>
  send<Schemas["AllowedHosts"]>(apiBase, "PUT", "/settings/allowed-hosts", {
    hosts,
  } satisfies Schemas["AllowedHosts"]).then((answer) => answer.hosts);

export const listModels = (apiBase: string) =>
  call<Schemas["ModelList"]>(apiBase, "/models");

export const startDownload = (apiBase: string, url: string) =>
  send<Schemas["JobStarted"]>(apiBase, "POST", "/jobs/download", {
    url,
  } satisfies Schemas["DownloadJobRequest"]);

export const startSync = (apiBase: string, request: SyncRequest) =>
  send<Schemas["JobStarted"]>(apiBase, "POST", "/jobs/sync", request);

export const startTranscribe = (apiBase: string, path: string, model: string) =>
  send<Schemas["JobStarted"]>(apiBase, "POST", "/jobs/transcribe", {
    path,
    model,
  } satisfies Schemas["TranscribeJobRequest"]);

export const startModel = (apiBase: string, model: string) =>
  send<Schemas["JobStarted"]>(apiBase, "POST", "/jobs/model", { model });

/** The host of an http or https address, or "" when text is no such address. */
export function addressHost(text: string): string {
  try {
    const url = new URL(text.trim());
    return url.protocol === "http:" || url.protocol === "https:"
      ? url.hostname.toLowerCase()
      : "";
  } catch {
    return "";
  }
}

/** True when host is an entry of hosts or a subdomain of one, as the API checks it. */
export function hostAllowed(host: string, hosts: string[]): boolean {
  return hosts.some((entry) => host === entry || host.endsWith(`.${entry}`));
}

// The address of the bytes of one downloaded file, for a player or an image.
// The browser sends it to the API of the shell, which adds the token.
export function mediaFileUrl(apiBase: string, path: string): string {
  return `${apiBase}/media/file?path=${encodeURIComponent(path)}`;
}

// The page of one downloaded file. The link is relative, like the href of a
// search hit and of a timeline item.
export function downloadHref(path: string): string {
  return `downloads?path=${encodeURIComponent(path)}`;
}

// The page of one transcript. The link is relative, so it resolves below the
// mount place of the package, like the href of a search hit.
export function transcriptHref(path: string): string {
  return `transcripts?path=${encodeURIComponent(path)}`;
}
