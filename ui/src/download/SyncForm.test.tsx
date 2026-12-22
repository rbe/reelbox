// id: ADR-2026-12-14-vyu
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { type FakeAnswer, fakeApi } from "../fakeApi";
import { DownloadPackagePage } from "../package";

const STARTED: FakeAnswer = { status: 202, body: { id: "a".repeat(32) } };

beforeEach(() => {
  window.localStorage.clear();
  window.localStorage.setItem("reelbox.language", "en");
});
afterEach(() => vi.unstubAllGlobals());

async function showForm(hosts: string[], answer: FakeAnswer = STARTED) {
  const calls = fakeApi({
    "GET /settings/allowed-hosts": { body: { hosts } },
    "POST /jobs/sync": answer,
  });
  render(<DownloadPackagePage apiBase="/api" />);
  await screen.findByText("Sync saved posts");
  return calls;
}

describe("the sync form", () => {
  it("starts no sync while the host is not allowed", async () => {
    await showForm(["youtube.com"]);
    expect(
      screen.getByRole("button", { name: "Sync from instagram.com" }),
    ).toBeDisabled();
    expect(
      screen.getByText(/instagram.com is not in the list of allowed hosts/),
    ).toBeVisible();
  });

  it("syncs the saved posts of the username and remembers it", async () => {
    const calls = await showForm(["instagram.com"]);
    await userEvent.type(
      screen.getByLabelText("Your Instagram username"),
      "ada",
    );
    await userEvent.type(
      screen.getByLabelText("Collection (optional)"),
      "My Reels",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Sync from instagram.com" }),
    );
    expect(
      await screen.findByText("The sync is in the jobs list."),
    ).toBeVisible();
    expect(calls.at(-1)).toEqual({
      method: "POST",
      url: "/api/jobs/sync",
      body: {
        source: "instagram",
        username: "ada",
        collection: "My Reels",
        include: "all",
        limit: 50,
      },
    });
    expect(window.localStorage.getItem("reelbox.instagramUsername")).toBe(
      "ada",
    );
  });

  it("syncs a YouTube playlist by its address with another limit", async () => {
    const calls = await showForm(["youtube.com"]);
    await userEvent.selectOptions(screen.getByLabelText("Source"), "youtube");
    await userEvent.selectOptions(screen.getByLabelText("Playlist"), "address");
    const address = "https://www.youtube.com/playlist?list=PL0123456789";
    await userEvent.type(
      screen.getByLabelText("Address of the playlist"),
      address,
    );
    await userEvent.clear(screen.getByLabelText("Most new files"));
    await userEvent.type(screen.getByLabelText("Most new files"), "5");
    await userEvent.click(
      screen.getByRole("button", { name: "Sync from youtube.com" }),
    );
    await screen.findByText("The sync is in the jobs list.");
    expect(calls.at(-1)?.body).toEqual({
      source: "youtube",
      playlist: address,
      limit: 5,
    });
  });

  it("says in the language of the reader where the login must be", async () => {
    window.localStorage.setItem("reelbox.language", "de");
    fakeApi({
      "GET /settings/allowed-hosts": { body: { hosts: ["youtube.com"] } },
      "POST /jobs/sync": {
        status: 409,
        body: {
          error: "The YouTube login is missing.",
          code: "login_missing",
        },
      },
    });
    render(<DownloadPackagePage apiBase="/api" />);
    await userEvent.selectOptions(
      await screen.findByLabelText("Quelle"),
      "youtube",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Mit youtube.com abgleichen" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "speichern Sie sie als youtube/cookies.txt im Datenordner",
    );
  });
});
