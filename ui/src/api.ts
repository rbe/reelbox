// The calls of the pages to the reelbox API (shared/openapi.json).

export type JobKind = "download" | "sync" | "transcribe" | "model";
export type JobStatus = "queued" | "running" | "done" | "failed";

/** The result of a job that is done. Only a sync counts its files. */
export interface JobResult {
  exit_code: number;
  new?: number;
  skipped?: number;
  failed?: number;
  limit_reached?: boolean;
}

export interface JobState {
  id: string;
  kind: JobKind;
  title: string;
  state: JobStatus;
  progress: number | null;
  result: JobResult | null;
  error: string | null;
  created: string;
  log: string[];
}

export type MediaKind = "video" | "audio" | "image";

export interface MediaItem {
  path: string;
  title: string;
  kind: MediaKind;
  size: number;
  modified: number;
  transcript: boolean;
}

export interface Transcript {
  path: string;
  title: string;
  text: string;
}

export interface SearchHit {
  title: string;
  text: string;
  href: string;
}

export interface ModelState {
  name: string;
  present: boolean;
}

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
  call<{ jobs: JobState[] }>(apiBase, "/jobs").then((answer) => answer.jobs);

export const listMedia = (apiBase: string) =>
  call<{ items: MediaItem[] }>(apiBase, "/media").then(
    (answer) => answer.items,
  );

export const readTranscript = (apiBase: string, path: string) =>
  call<Transcript>(
    apiBase,
    `/transcripts/text?path=${encodeURIComponent(path)}`,
  );

export const searchTranscripts = (apiBase: string, words: string) =>
  call<{ hits: SearchHit[] }>(
    apiBase,
    `/search?q=${encodeURIComponent(words)}`,
  ).then((answer) => answer.hits);

export const readAllowedHosts = (apiBase: string) =>
  call<{ hosts: string[] }>(apiBase, "/settings/allowed-hosts").then(
    (answer) => answer.hosts,
  );

export const saveAllowedHosts = (apiBase: string, hosts: string[]) =>
  send<{ hosts: string[] }>(apiBase, "PUT", "/settings/allowed-hosts", {
    hosts,
  }).then((answer) => answer.hosts);

export const listModels = (apiBase: string) =>
  call<{ models: ModelState[]; host: string }>(apiBase, "/models");

export const startDownload = (apiBase: string, url: string) =>
  send<{ id: string }>(apiBase, "POST", "/jobs/download", { url });

export type SyncSource = "instagram" | "youtube";
export type IncludeMode = "reels" | "videos" | "all";

export type SyncRequest =
  | {
      source: "instagram";
      username: string;
      collection?: string;
      include: IncludeMode;
      limit: number;
    }
  | { source: "youtube"; playlist: string; limit: number };

export const startSync = (apiBase: string, request: SyncRequest) =>
  send<{ id: string }>(apiBase, "POST", "/jobs/sync", request);

export const startTranscribe = (apiBase: string, path: string, model: string) =>
  send<{ id: string }>(apiBase, "POST", "/jobs/transcribe", { path, model });

export const startModel = (apiBase: string, model: string) =>
  send<{ id: string }>(apiBase, "POST", "/jobs/model", { model });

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
