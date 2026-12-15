// id: ADR-2026-12-14-vyu
import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeApi } from "../fakeApi";
import { DownloadedPackagePage } from "../package";
import { megabytes } from "./DownloadedPage";

beforeEach(() => {
  window.localStorage.setItem("reelbox.language", "en");
  window.history.pushState({}, "", "/downloads");
});
afterEach(() => vi.unstubAllGlobals());

const video = {
  path: "Youtube/ada/talk [x].mp4",
  title: "talk",
  kind: "video",
  size: 12_345_678,
  modified: 1765740000,
  transcript: true,
};
const song = {
  ...video,
  path: "b.mp3",
  title: "b",
  kind: "audio",
  transcript: false,
};
const photo = {
  ...video,
  path: "p.jpg",
  title: "p",
  kind: "image",
  transcript: false,
};

function open(path: string) {
  window.history.pushState(
    {},
    "",
    `/downloads?path=${encodeURIComponent(path)}`,
  );
}

describe("the Downloaded page", () => {
  it("lists every downloaded file with its kind, size, and a link to its page", async () => {
    fakeApi({ "GET /media": { body: { items: [video, song, photo] } } });
    render(<DownloadedPackagePage apiBase="/api" />);
    const link = await screen.findByRole("link", { name: "Open talk" });
    expect(link).toHaveAttribute(
      "href",
      "downloads?path=Youtube%2Fada%2Ftalk%20%5Bx%5D.mp4",
    );
    expect(screen.getByRole("link", { name: "Open p" })).toBeVisible();
    expect(screen.getByText("image")).toBeVisible();
    expect(screen.getAllByText(/12\.3 MB/)).toHaveLength(3);
    expect(screen.getAllByText("transcript")).toHaveLength(1);
  });

  it("plays a video from the file route and shows its transcript", async () => {
    open(video.path);
    fakeApi({
      "GET /media": { body: { items: [video] } },
      "GET /transcripts/text": {
        body: { path: video.path, title: "talk", text: "Hello world." },
      },
    });
    const { container } = render(<DownloadedPackagePage apiBase="/api" />);
    expect(await screen.findByText("Hello world.")).toBeVisible();
    expect(container.querySelector("video")).toHaveAttribute(
      "src",
      `/api/media/file?path=${encodeURIComponent(video.path)}`,
    );
    expect(
      screen.getByRole("link", { name: "Back to the list" }),
    ).toHaveAttribute("href", "downloads");
  });

  it("plays audio and points to the Transcripts page when there is no transcript", async () => {
    open(song.path);
    const calls = fakeApi({ "GET /media": { body: { items: [song] } } });
    const { container } = render(<DownloadedPackagePage apiBase="/api" />);
    expect(
      await screen.findByRole("link", {
        name: "Make a transcript on the Transcripts page.",
      }),
    ).toHaveAttribute("href", "transcripts");
    expect(container.querySelector("audio")).toHaveAttribute(
      "src",
      "/api/media/file?path=b.mp3",
    );
    expect(calls.map((call) => call.url)).toEqual(["/api/media"]);
  });

  it("shows an image and no transcript part", async () => {
    open(photo.path);
    fakeApi({ "GET /media": { body: { items: [photo] } } });
    render(<DownloadedPackagePage apiBase="/api" />);
    expect(await screen.findByRole("img", { name: "p" })).toHaveAttribute(
      "src",
      "/api/media/file?path=p.jpg",
    );
    expect(screen.queryByText("Transcript")).toBeNull();
  });

  it("says when the file is gone and when the folder is empty", async () => {
    open("gone.mp4");
    fakeApi({ "GET /media": { body: { items: [] } } });
    const first = render(<DownloadedPackagePage apiBase="/api" />);
    expect(
      await screen.findByText("This file is not in the downloads folder."),
    ).toBeVisible();
    first.unmount();
    window.history.pushState({}, "", "/downloads");
    render(<DownloadedPackagePage apiBase="/api" />);
    expect(
      await screen.findByText(/has no video, audio, or image file/),
    ).toBeVisible();
  });

  it("shows the size in MB with one decimal", () => {
    expect(megabytes(12_345_678)).toBe("12.3");
    expect(megabytes(0)).toBe("0.0");
  });
});
