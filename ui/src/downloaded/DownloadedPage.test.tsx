// id: ADR-2026-12-14-vyu
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeApi } from "../fakeApi";
import { DownloadedPackagePage } from "../package";
import { downloadDay, megabytes, toggled } from "./DownloadedPage";

beforeEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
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

const KINDS = "kind=video&kind=audio&kind=image";

function open(path: string) {
  window.history.pushState(
    {},
    "",
    `/downloads?path=${encodeURIComponent(path)}`,
  );
}

describe("the Downloaded page", () => {
  it("lists every downloaded file with its kind, size, and a link to its page", async () => {
    fakeApi({
      "GET /media": {
        body: {
          items: [video, song, photo],
          total: 3,
          unread: 0,
          updating: false,
        },
      },
    });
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

  it("shows the files of the next part below the first ones, each file once", async () => {
    const part = (offset: number) => `GET /media?${KINDS}&offset=${offset}&`;
    fakeApi({
      [part(0)]: {
        body: { items: [video, song], total: 3, unread: 0, updating: false },
      },
      [part(2)]: {
        body: { items: [song, photo], total: 3, unread: 0, updating: false },
      },
    });
    render(<DownloadedPackagePage apiBase="/api" />);
    expect(await screen.findByText("2 of 3 files")).toBeVisible();
    await userEvent.click(
      screen.getByRole("button", { name: "Show more files" }),
    );
    expect(await screen.findByRole("link", { name: "Open p" })).toBeVisible();
    const links = screen.getAllByRole("link", { name: /^Open / });
    expect(links.map((link) => link.textContent)).toEqual(["talk", "b", "p"]);
    expect(
      screen.queryByRole("button", { name: "Show more files" }),
    ).toBeNull();
  });

  it("reaches every file when a file goes between two parts", async () => {
    // The list was talk, b, p, q. talk goes, so p moves up before the next part.
    const last = { ...photo, path: "q.jpg", title: "q", modified: 1 };
    const part = (offset: number) => `GET /media?${KINDS}&offset=${offset}&`;
    fakeApi({
      [part(0)]: {
        body: { items: [video, song], total: 4, unread: 0, updating: false },
      },
      [part(2)]: {
        body: { items: [last], total: 3, unread: 0, updating: false },
      },
      [part(1)]: {
        body: { items: [photo, last], total: 3, unread: 0, updating: false },
      },
    });
    render(<DownloadedPackagePage apiBase="/api" />);
    const more = () => screen.getByRole("button", { name: "Show more files" });
    await screen.findByRole("link", { name: "Open talk" });
    await userEvent.click(more());
    await screen.findByRole("link", { name: "Open q" });
    await userEvent.click(more());
    expect(await screen.findByRole("link", { name: "Open p" })).toBeVisible();
    const links = screen.getAllByRole("link", { name: /^Open / });
    expect(links.map((link) => link.textContent)).toEqual([
      "talk",
      "b",
      "p",
      "q",
    ]);
  });

  it("reaches a file that a search finds only after the first part", async () => {
    // The API reads the names behind the list, so "new" matches later.
    const added = { ...photo, path: "n.jpg", title: "new", modified: 2e9 };
    const part = (offset: number, limit: number) =>
      `GET /media?${KINDS}&offset=${offset}&limit=${limit}`;
    window.localStorage.setItem("reelbox.downloads.part", "50");
    const calls = fakeApi({
      [part(0, 50)]: () => ({
        body:
          calls.length === 1
            ? { items: [video], total: 2, unread: 9, updating: false }
            : {
                items: [added, video, song],
                total: 3,
                unread: 0,
                updating: false,
              },
      }),
      [part(1, 50)]: {
        body: { items: [video, song], total: 3, unread: 0, updating: false },
      },
    });
    render(<DownloadedPackagePage apiBase="/api" />);
    await screen.findByRole("link", { name: "Open talk" });
    // One press brings the file from the front and the rest of the list.
    await userEvent.click(
      screen.getByRole("button", { name: "Show more files" }),
    );
    expect(await screen.findByRole("link", { name: "Open new" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Open b" })).toBeVisible();
    expect(screen.getByText("3 of 3 files")).toBeVisible();
    expect(calls).toHaveLength(3);
  });

  it("loads the next part when the reader reaches the end of the list", async () => {
    let reachEnd = () => {};
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(seen: (entries: { isIntersecting: boolean }[]) => void) {
          reachEnd = () => seen([{ isIntersecting: true }]);
        }
        observe() {}
        disconnect() {}
      },
    );
    fakeApi({
      [`GET /media?${KINDS}&offset=0&`]: {
        body: { items: [video], total: 2, unread: 0, updating: false },
      },
      [`GET /media?${KINDS}&offset=1&`]: {
        body: { items: [photo], total: 2, unread: 0, updating: false },
      },
    });
    render(<DownloadedPackagePage apiBase="/api" />);
    await screen.findByRole("link", { name: "Open talk" });
    act(() => reachEnd());
    expect(await screen.findByRole("link", { name: "Open p" })).toBeVisible();
    expect(screen.getByText("2 of 2 files")).toBeVisible();
  });

  it("keeps the files and loads the part again after an error", async () => {
    let failed = false;
    fakeApi({
      [`GET /media?${KINDS}&offset=0&`]: {
        body: { items: [video], total: 2, unread: 0, updating: false },
      },
      [`GET /media?${KINDS}&offset=1&`]: () => {
        if (failed)
          return {
            body: { items: [photo], total: 2, unread: 0, updating: false },
          };
        failed = true;
        return { status: 500, body: { error: "It broke.", code: "internal" } };
      },
    });
    render(<DownloadedPackagePage apiBase="/api" />);
    await userEvent.click(
      await screen.findByRole("button", { name: "Show more files" }),
    );
    expect(await screen.findByText("It broke.")).toBeVisible();
    expect(screen.getByRole("link", { name: "Open talk" })).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Load again" }));
    expect(await screen.findByRole("link", { name: "Open p" })).toBeVisible();
  });

  it("shows the creator of each file, and says when it is not known", async () => {
    const items = [{ ...video, creator: "Ada" }, song];
    fakeApi({
      "GET /media": { body: { items, total: 2, unread: 0, updating: false } },
    });
    render(<DownloadedPackagePage apiBase="/api" />);
    expect(await screen.findByText("Ada")).toBeVisible();
    expect(screen.getAllByText("Creator not known")).toHaveLength(1);
  });

  it("asks for 25 files at once, or for the number that the owner chose", async () => {
    const calls = fakeApi({
      "GET /media": {
        body: { items: [video], total: 1, unread: 0, updating: false },
      },
    });
    const first = render(<DownloadedPackagePage apiBase="/api" />);
    await screen.findByRole("link", { name: "Open talk" });
    await userEvent.selectOptions(
      screen.getByLabelText("Files at once"),
      "100",
    );
    await screen.findByRole("link", { name: "Open talk" });
    first.unmount();
    render(<DownloadedPackagePage apiBase="/api" />);
    await screen.findByRole("link", { name: "Open talk" });
    expect(calls.map((call) => call.url)).toEqual([
      `/api/media?${KINDS}&offset=0&limit=25`,
      `/api/media?${KINDS}&offset=0&limit=100`,
      `/api/media?${KINDS}&offset=0&limit=100`,
    ]);
  });

  it("filters by type and by name, and keeps both on the way back", async () => {
    const none = { items: [], total: 0, unread: 0, updating: false };
    const calls = fakeApi({
      "GET /media": {
        body: { items: [video], total: 1, unread: 0, updating: false },
      },
      "GET /media?kind=image": { body: none },
    });
    const first = render(<DownloadedPackagePage apiBase="/api" />);
    await userEvent.type(await screen.findByRole("searchbox"), "ada shelf");
    await waitFor(() =>
      expect(calls.at(-1)?.url).toBe(
        `/api/media?${KINDS}&offset=0&limit=25&q=ada+shelf`,
      ),
    );
    // One call for the whole search, not one for each letter.
    expect(calls).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Images" }));
    expect(
      await screen.findByText("No file matches the search and the type."),
    ).toBeVisible();
    first.unmount();
    render(<DownloadedPackagePage apiBase="/api" />);
    expect(screen.getByRole("searchbox")).toHaveValue("ada shelf");
    expect(screen.getByRole("button", { name: "Images" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(calls.at(-1)?.url).toBe(
      "/api/media?kind=image&offset=0&limit=25&q=ada+shelf",
    );
  });

  it("says that a search is not complete, and asks again until it is", async () => {
    let unread = 1200;
    const calls = fakeApi({
      "GET /media": () => ({
        body: { items: [video], total: 1, unread, updating: false },
      }),
    });
    window.sessionStorage.setItem("reelbox.downloads.name", "talk");
    render(<DownloadedPackagePage apiBase="/api" />);
    expect(await screen.findByText(/still reads some titles/)).toBeVisible();
    unread = 0;
    await waitFor(
      () => expect(screen.queryByText(/still reads some titles/)).toBeNull(),
      { timeout: 3000 },
    );
    const count = calls.length;
    await new Promise((done) => setTimeout(done, 1200));
    expect(calls).toHaveLength(count);
  });

  it("shows the known files at once, and then what changed in the folder", async () => {
    const added = { ...photo, path: "n.jpg", title: "new", modified: 2e9 };
    let body = { items: [video, song], total: 2, unread: 0, updating: true };
    const calls = fakeApi({ "GET /media": () => ({ body }) });
    render(<DownloadedPackagePage apiBase="/api" />);
    expect(await screen.findByRole("link", { name: "Open b" })).toBeVisible();
    body = { items: [added, video], total: 2, unread: 0, updating: false };
    expect(
      await screen.findByRole("link", { name: "Open new" }, { timeout: 3000 }),
    ).toBeVisible();
    expect(screen.queryByRole("link", { name: "Open b" })).toBeNull();
    expect(calls.map((call) => call.url)).toEqual([
      `/api/media?${KINDS}&offset=0&limit=25`,
      `/api/media?${KINDS}&offset=0&limit=25`,
    ]);
  });

  it("keeps the files after the first 2000 when it asks for news", async () => {
    const files = Array.from({ length: 2001 }, (_, number) => ({
      ...video,
      path: `${number}.mp4`,
      title: `clip ${number}`,
      modified: 9000 - number,
    }));
    let body = { items: files, total: 2001, unread: 0, updating: true };
    const calls = fakeApi({ "GET /media": () => ({ body }) });
    render(<DownloadedPackagePage apiBase="/api" />);
    await screen.findByText("2,001 of 2,001 files");
    // Two files came in front, so two known files are no longer in the answer.
    const added = [1, 2].map((number) => ({
      ...photo,
      path: `new ${number}.jpg`,
      title: `new ${number}`,
      modified: 9999,
    }));
    const items = [...added, ...files.slice(0, 1998)];
    body = { items, total: 2003, unread: 0, updating: false };
    await waitFor(() => expect(calls).toHaveLength(2), { timeout: 3000 });
    expect(calls[1].url).toContain("offset=0&limit=2000");
    expect(await screen.findByText("2,003 of 2,003 files")).toBeVisible();
    for (const title of ["new 1", "clip 1998", "clip 1999", "clip 2000"])
      expect(screen.getByText(title)).toBeInTheDocument();
  }, 20_000);

  it("shows an error of an empty list, and goes on by itself", async () => {
    let failed = false;
    const calls = fakeApi({
      "GET /media": () => {
        const first = calls.length === 1;
        if (!first && !failed) {
          failed = true;
          return { status: 500, body: { error: "It broke.", code: "x" } };
        }
        const items = first ? [] : [video];
        const body = { items, total: 1, unread: 0, updating: first };
        return { body };
      },
    });
    render(<DownloadedPackagePage apiBase="/api" />);
    expect(
      await screen.findByText("It broke.", {}, { timeout: 3000 }),
    ).toBeVisible();
    expect(
      await screen.findByRole("link", { name: "Open talk" }, { timeout: 4000 }),
    ).toBeVisible();
    expect(screen.queryByText("It broke.")).toBeNull();
  }, 10_000);

  it("says that the first look at the folder is not done", async () => {
    fakeApi({
      "GET /media": {
        body: { items: [], total: 0, unread: 0, updating: true },
      },
    });
    render(<DownloadedPackagePage apiBase="/api" />);
    expect(
      await screen.findByText(/checks the downloads folder for changes/),
    ).toBeVisible();
    expect(screen.queryByText(/has no video, audio/)).toBeNull();
  });

  it("plays a video from the file route and shows its transcript", async () => {
    open(video.path);
    fakeApi({
      "GET /media": {
        body: { items: [video], total: 1, unread: 0, updating: false },
      },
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
    const calls = fakeApi({
      "GET /media": {
        body: { items: [song], total: 1, unread: 0, updating: false },
      },
    });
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
    expect(calls.map((call) => call.url)).toEqual(["/api/media?path=b.mp3"]);
  });

  it("shows an image and no transcript part", async () => {
    open(photo.path);
    fakeApi({
      "GET /media": {
        body: { items: [photo], total: 1, unread: 0, updating: false },
      },
    });
    render(<DownloadedPackagePage apiBase="/api" />);
    expect(await screen.findByRole("img", { name: "p" })).toHaveAttribute(
      "src",
      "/api/media/file?path=p.jpg",
    );
    expect(screen.queryByText("Transcript")).toBeNull();
  });

  it("says when the file is gone and when the folder is empty", async () => {
    open("gone.mp4");
    fakeApi({
      "GET /media": {
        body: { items: [], total: 0, unread: 0, updating: false },
      },
    });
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
    fakeApi({
      "GET /media": {
        body: { items: [video], total: 1, unread: 0, updating: false },
      },
    });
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
    fakeApi({
      "GET /media": {
        body: {
          items: [video, song, photo],
          total: 3,
          unread: 0,
          updating: false,
        },
      },
    });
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
    fakeApi({
      "GET /media": {
        body: { items: [video], total: 1, unread: 0, updating: false },
      },
    });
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
