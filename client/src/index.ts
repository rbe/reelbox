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
}

async function post<T>(
  baseUrl: string,
  fetchImpl: typeof fetch,
  path: string,
  body: unknown,
): Promise<T> {
  const payload = body ?? {};
  const requestErrors = validateRequest(path, "post", payload);
  if (requestErrors.length > 0) {
    throw new ReelboxClientError(
      `Request does not match the OpenAPI schema: ${requestErrors.join("; ")}`,
      0,
    );
  }
  const response = await fetchImpl(`${baseUrl}${path}`, {
    method: "POST",
    headers: {
      accept: "application/json",
      "content-type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  const text = await response.text();
  let parsed: unknown;
  try {
    parsed = text === "" ? null : JSON.parse(text) as unknown;
  } catch {
    throw new ReelboxClientError("Response was not JSON.", response.status);
  }
  const errors = validateResponse(path, "post", String(response.status), parsed);
  if (errors.length > 0) {
    throw new ReelboxClientError(
      `Response does not match the OpenAPI schema: ${errors.join("; ")}`,
      response.status,
    );
  }
  if (response.status === 200) {
    return parsed as T;
  }
  const errorBody = parsed as Schemas["Error"];
  throw new ReelboxClientError(errorBody.message, response.status, errorBody);
}

export function createReelboxClient(options: ReelboxClientOptions) {
  const baseUrl = options.baseUrl.replace(/\/$/, "");
  const fetchImpl = options.fetch ?? fetch;
  const call = <T>(path: string, body: unknown) => post<T>(baseUrl, fetchImpl, path, body);
  return {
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
