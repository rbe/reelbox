// id: ADR-2026-12-14-vyu
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeApi } from "../fakeApi";
import { DownloadedPackagePage } from "../package";
import { downloadDay, megabytes, toggled } from "./DownloadedPage";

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

  it("shows no selection when the shell gives no target", async () => {
    fakeApi({ "GET /media": { body: { items: [video] } } });
    render(<DownloadedPackagePage apiBase="/api" />);
    await screen.findByRole("link", { name: "Open talk" });
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.queryByRole("button", { name: /Send to/ })).toBeNull();
    const empty = { targets: [], send: vi.fn() };
    render(<DownloadedPackagePage apiBase="/api" sendTo={empty} />);
    await screen.findAllByRole("link", { name: "Open talk" });
    expect(screen.queryByRole("checkbox")).toBeNull();
  });

  it("sends the selected files only when the owner presses the button", async () => {
    fakeApi({ "GET /media": { body: { items: [video, song, photo] } } });
    const send = vi.fn(async () => ({
      sent: [
        {
          path: video.path,
          title: "talk",
          href: "/subsystems/emailtodisk/unit?path=t",
        },
      ],
      problems: [{ path: "p.jpg", detail: "The target refused it." }],
    }));
    const sendTo = {
      targets: [{ name: "emailtodisk", title: "emailtodisk" }],
      send,
    };
    render(<DownloadedPackagePage apiBase="/api" sendTo={sendTo} />);
    const button = await screen.findByRole("button", {
      name: "Send to emailtodisk",
    });
    expect(button).toBeDisabled();
    await userEvent.click(
      screen.getByRole("checkbox", { name: "Select talk" }),
    );
    await userEvent.click(screen.getByRole("checkbox", { name: "Select p" }));
    expect(send).not.toHaveBeenCalled();
    expect(screen.getByText("Selected files: 2")).toBeVisible();
    await userEvent.click(button);
    expect(send).toHaveBeenCalledWith("emailtodisk", [video.path, "p.jpg"]);
    expect(await screen.findByText("Sent files: 1")).toBeVisible();
    expect(screen.getByRole("link", { name: "talk" })).toHaveAttribute(
      "href",
      "/subsystems/emailtodisk/unit?path=t",
    );
    expect(
      screen.getByText("p.jpg was not sent: The target refused it."),
    ).toBeVisible();
    expect(screen.getByText("Selected files: 0")).toBeVisible();
  });

  it("shows the text of a failed send", async () => {
    fakeApi({ "GET /media": { body: { items: [video] } } });
    const send = vi.fn(async () => {
      throw new Error("emailtodisk did not answer.");
    });
    const sendTo = {
      targets: [{ name: "emailtodisk", title: "emailtodisk" }],
      send,
    };
    render(<DownloadedPackagePage apiBase="/api" sendTo={sendTo} />);
    await userEvent.click(
      await screen.findByRole("checkbox", { name: "Select talk" }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Send to emailtodisk" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "OrgMe did not send the files: emailtodisk did not answer.",
    );
  });

  it("adds a path once and removes it on the second toggle", () => {
    expect(toggled([], "a")).toEqual(["a"]);
    expect(toggled(["a", "b"], "a")).toEqual(["b"]);
  });

  it("shows the size in MB with one decimal", () => {
    expect(megabytes(12_345_678, "en-GB")).toBe("12.3");
    expect(megabytes(12_345_678, "de-DE")).toBe("12,3");
    expect(megabytes(0, "en-GB")).toBe("0.0");
  });

  it("writes the day of a file as the language does", () => {
    const noon = Date.UTC(2026, 11, 24, 12) / 1000;
    expect(downloadDay(noon, "de-DE")).toBe("24.12.2026");
    expect(downloadDay(noon, "en-GB")).toBe("24 Dec 2026");
  });
});
