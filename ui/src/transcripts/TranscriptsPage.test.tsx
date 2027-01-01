// id: ADR-2026-12-14-vyu
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeApi } from "../fakeApi";
import { TranscriptsPackagePage } from "../package";

beforeEach(() => {
  window.localStorage.setItem("reelbox.language", "en");
  window.history.pushState({}, "", "/transcripts");
});
afterEach(() => vi.unstubAllGlobals());

const item = {
  path: "Youtube/ada/talk [x].mp4",
  title: "talk",
  kind: "video",
  size: 10,
  modified: 1765740000,
  transcript: true,
};
const models = {
  models: [
    { name: "medium", present: true },
    { name: "small", present: false },
  ],
  host: "huggingface.co",
};

describe("the Transcripts page", () => {
  it("lists the files with a link to each transcript and starts a transcript", async () => {
    const calls = fakeApi({
      "GET /media": {
        body: {
          items: [
            item,
            { ...item, path: "b.mp3", title: "b", transcript: false },
          ],
          total: 2,
          unread: 0,
          updating: false,
        },
      },
      "GET /models": { body: models },
      "POST /jobs/transcribe": { status: 202, body: { id: "b".repeat(32) } },
    });
    render(<TranscriptsPackagePage apiBase="/api" />);
    const link = await screen.findByRole("link", {
      name: "Open the transcript of talk",
    });
    expect(link).toHaveAttribute(
      "href",
      "transcripts?path=Youtube%2Fada%2Ftalk%20%5Bx%5D.mp4",
    );
    await userEvent.click(screen.getByRole("button", { name: "Transcribe" }));
    expect(
      await screen.findByText("The transcript of b is in the jobs list."),
    ).toBeVisible();
    expect(calls.at(-1)?.body).toEqual({ path: "b.mp3", model: "medium" });
  });

  it("offers a model download that names the host, and no transcript without the model", async () => {
    const calls = fakeApi({
      "GET /media": {
        body: { items: [item], total: 1, unread: 0, updating: false },
      },
      "GET /models": { body: models },
      "POST /jobs/model": { status: 202, body: { id: "c".repeat(32) } },
    });
    render(<TranscriptsPackagePage apiBase="/api" />);
    await userEvent.selectOptions(
      await screen.findByLabelText("Whisper model"),
      "small",
    );
    expect(
      screen.getByText(/The model small is not on this machine/),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Transcribe again" }),
    ).toBeDisabled();
    await userEvent.click(
      screen.getByRole("button", {
        name: "Download small from huggingface.co",
      }),
    );
    expect(
      await screen.findByText("The download of small is in the jobs list."),
    ).toBeVisible();
    expect(calls.at(-1)).toEqual({
      method: "POST",
      url: "/api/jobs/model",
      body: { model: "small" },
    });
  });

  it("finds transcripts by their words", async () => {
    fakeApi({
      "GET /media": {
        body: { items: [item], total: 1, unread: 0, updating: false },
      },
      "GET /models": { body: models },
      "GET /search?q=hello%20world": {
        body: {
          hits: [
            {
              title: "talk",
              text: "… hello world …",
              href: "transcripts?path=x",
            },
          ],
        },
      },
    });
    render(<TranscriptsPackagePage apiBase="/api" />);
    await userEvent.type(
      await screen.findByLabelText("Search titles and transcripts"),
      "hello world",
    );
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByText("… hello world …")).toBeVisible();
    expect(screen.getByRole("link", { name: "talk" })).toHaveAttribute(
      "href",
      "transcripts?path=x",
    );
  });

  it("says when the downloads folder is empty", async () => {
    fakeApi({
      "GET /media": {
        body: { items: [], total: 0, unread: 0, updating: false },
      },
      "GET /models": { body: models },
    });
    render(<TranscriptsPackagePage apiBase="/api" />);
    expect(await screen.findByText(/has no video or audio file/)).toBeVisible();
  });

  it("asks for no image, because Whisper transcribes only video and audio", async () => {
    const calls = fakeApi({
      "GET /media": {
        body: { items: [], total: 0, unread: 0, updating: false },
      },
      "GET /models": { body: models },
    });
    render(<TranscriptsPackagePage apiBase="/api" />);
    expect(await screen.findByText(/has no video or audio file/)).toBeVisible();
    const asked = calls.find((call) => call.url.startsWith("/api/media?"));
    const query = new URLSearchParams(asked?.url.split("?")[1]);
    expect(query.getAll("kind")).toEqual(["video", "audio"]);
  });

  it("loads more files only with the button, so the models stay in reach", async () => {
    const observer = vi.fn();
    vi.stubGlobal("IntersectionObserver", observer);
    fakeApi({
      "GET /media": {
        body: { items: [item], total: 2, unread: 0, updating: false },
      },
      "GET /models": { body: models },
    });
    render(<TranscriptsPackagePage apiBase="/api" />);
    expect(
      await screen.findByRole("button", { name: "Show more files" }),
    ).toBeEnabled();
    expect(observer).not.toHaveBeenCalled();
  });

  it("shows one transcript with ?path=", async () => {
    window.history.pushState(
      {},
      "",
      `/transcripts?path=${encodeURIComponent(item.path)}`,
    );
    const calls = fakeApi({
      "GET /transcripts/text": {
        body: { path: item.path, title: "talk", text: "Hello world." },
      },
    });
    render(<TranscriptsPackagePage apiBase="/api" />);
    expect(await screen.findByText("Hello world.")).toBeVisible();
    expect(calls[0]?.url).toBe(
      `/api/transcripts/text?path=${encodeURIComponent(item.path)}`,
    );
    expect(
      screen.getByRole("link", { name: "Back to the list" }),
    ).toHaveAttribute("href", "transcripts");
  });

  it("says when a file has no transcript yet", async () => {
    window.history.pushState({}, "", "/transcripts?path=b.mp3");
    fakeApi({
      "GET /transcripts/text": {
        status: 404,
        body: { error: "This file has no transcript.", code: "not_found" },
      },
    });
    render(<TranscriptsPackagePage apiBase="/api" />);
    expect(
      await screen.findByText("This file has no transcript yet."),
    ).toBeVisible();
  });
});
