// id: ADR-2026-12-14-vyu
import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JobState } from "../api";
import { fakeApi } from "../fakeApi";
import { JobsPackagePage } from "../package";

beforeEach(() => window.localStorage.setItem("reelbox.language", "en"));
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const running: JobState = {
  id: "a".repeat(32),
  kind: "download",
  title: "https://www.youtube.com/watch?v=x",
  state: "running",
  progress: 0.42,
  result: null,
  error: null,
  created: "2026-12-14T19:30:00+00:00",
  log: ["[download]  42.0% of 10.00MiB"],
};

describe("the Jobs page", () => {
  it("shows the state, the progress, and the output of each job", async () => {
    fakeApi({ "GET /jobs": { body: { jobs: [running] } } });
    render(<JobsPackagePage apiBase="/api" />);
    expect(
      await screen.findByText("https://www.youtube.com/watch?v=x"),
    ).toBeVisible();
    expect(screen.getByText("running")).toBeVisible();
    expect(
      screen.getByRole("progressbar", { name: "42 %" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Output")).toBeVisible();
  });

  it("shows the text of a failed job", async () => {
    fakeApi({
      "GET /jobs": {
        body: {
          jobs: [
            {
              ...running,
              state: "failed",
              progress: 0.1,
              error: "The command ended with exit code 1.",
            },
          ],
        },
      },
    });
    render(<JobsPackagePage apiBase="/api" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("exit code 1");
  });

  it("shows what a sync did and that it stopped at its limit", async () => {
    const result = {
      exit_code: 101,
      new: 50,
      skipped: 12,
      failed: 1,
      limit_reached: true,
    };
    const sync: JobState = {
      ...running,
      kind: "sync",
      title: "Instagram: ada",
      state: "done",
      progress: 1,
      result,
    };
    fakeApi({ "GET /jobs": { body: { jobs: [sync] } } });
    render(<JobsPackagePage apiBase="/api" />);
    expect(
      await screen.findByText(/New files: 50. Skipped: 12. Failed: 1./),
    ).toHaveTextContent("Start it again to get more.");
  });

  it("asks again while a job runs, and stops when it is done", async () => {
    let answers = [
      [running],
      [{ ...running, state: "done", progress: 1, result: { exit_code: 0 } }],
    ];
    const calls = fakeApi({
      "GET /jobs": () => ({
        body: { jobs: answers.length > 1 ? answers.shift() : answers[0] },
      }),
    });
    render(<JobsPackagePage apiBase="/api" />);
    expect(await screen.findByText("running")).toBeVisible();
    expect(
      await screen.findByText("done", {}, { timeout: 4000 }),
    ).toBeVisible();
    const count = calls.length;
    await new Promise((resolve) => setTimeout(resolve, 2500));
    expect(calls.length).toBe(count);
    answers = [];
  });
});
