// id: ADR-2026-12-14-vyu
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeApi } from "../fakeApi";
import { DownloadPackagePage } from "../package";

beforeEach(() => window.localStorage.setItem("reelbox.language", "en"));
afterEach(() => vi.unstubAllGlobals());

describe("the Download page", () => {
  it("says that nothing is downloaded while the list of hosts is empty", async () => {
    fakeApi({ "GET /settings/allowed-hosts": { body: { hosts: [] } } });
    render(<DownloadPackagePage apiBase="/api" />);
    expect(
      await screen.findByText(/reelbox downloads nothing until you add a host/),
    ).toBeVisible();
    await userEvent.type(
      screen.getByLabelText("Address of the video"),
      "https://www.youtube.com/watch?v=x",
    );
    expect(
      screen.getByRole("button", { name: "Download from www.youtube.com" }),
    ).toBeDisabled();
    expect(
      screen.getByText(/www.youtube.com is not in the list of allowed hosts/),
    ).toBeVisible();
  });

  it("starts a download only with the button that names an allowed host", async () => {
    const calls = fakeApi({
      "GET /settings/allowed-hosts": { body: { hosts: ["youtube.com"] } },
      "POST /jobs/download": { status: 202, body: { id: "a".repeat(32) } },
    });
    render(<DownloadPackagePage apiBase="/api" />);
    await userEvent.type(
      await screen.findByLabelText("Address of the video"),
      "https://www.youtube.com/watch?v=x",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Download from www.youtube.com" }),
    );
    expect(
      await screen.findByText("The download is in the jobs list."),
    ).toBeVisible();
    expect(calls.at(-1)).toEqual({
      method: "POST",
      url: "/api/jobs/download",
      body: { url: "https://www.youtube.com/watch?v=x" },
    });
  });

  it("adds and removes an allowed host", async () => {
    let hosts: string[] = [];
    const calls = fakeApi({
      "GET /settings/allowed-hosts": () => ({ body: { hosts } }),
      "PUT /settings/allowed-hosts": () => {
        hosts = (calls.at(-1)?.body as { hosts: string[] }).hosts;
        return { body: { hosts } };
      },
    });
    render(<DownloadPackagePage apiBase="/api" />);
    await userEvent.type(
      await screen.findByLabelText("New host, such as youtube.com"),
      "vimeo.com",
    );
    await userEvent.click(screen.getByRole("button", { name: "Add host" }));
    expect(await screen.findByText("vimeo.com")).toBeVisible();
    await userEvent.click(
      screen.getByRole("button", { name: "Remove vimeo.com" }),
    );
    expect(await screen.findByText(/reelbox downloads nothing/)).toBeVisible();
  });

  it("shows the text of the API when it refuses a download", async () => {
    fakeApi({
      "GET /settings/allowed-hosts": { body: { hosts: ["example.com"] } },
      "POST /jobs/download": {
        status: 403,
        body: {
          error: "The host example.com is not in the list of allowed hosts.",
          code: "host_not_allowed",
        },
      },
    });
    render(<DownloadPackagePage apiBase="/api" />);
    await userEvent.type(
      await screen.findByLabelText("Address of the video"),
      "https://example.com/v",
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Download from example.com" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The host example.com is not in the list",
    );
  });

  it("says what to do when the API does not answer", async () => {
    fakeApi({});
    render(<DownloadPackagePage apiBase="/api" />);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Start the reelbox container of the pod.",
    );
    expect(screen.getByRole("button", { name: "Load again" })).toBeVisible();
  });
});
