// id: ADR-2026-12-14-vyu
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { fakeApi } from "./fakeApi";
import { missingKeys } from "./language";
import {
  JobsPackagePage,
  navGroup,
  navGroups,
  reelboxUi,
  routes,
} from "./package";

afterEach(() => vi.unstubAllGlobals());

describe("the UI package of reelbox", () => {
  it("exports a nav group and a route for each item, relative to the mount place", () => {
    expect(navGroup.id).toBe("reelbox");
    expect(routes.map((route) => route.path)).toEqual([
      "",
      "downloads",
      "jobs",
      "transcripts",
    ]);
    expect(navGroup.items.map((item) => item.href)).toEqual([
      "",
      "downloads",
      "jobs",
      "transcripts",
    ]);
    expect(reelboxUi).toEqual({ navGroup, navGroups, routes });
  });

  it("has the same items in German and in English, with the labels of each language", () => {
    const places = (group: typeof navGroup) =>
      group.items.map(({ id, href }) => ({ id, href }));

    expect(navGroup).toBe(navGroups.de);
    expect(places(navGroups.en)).toEqual(places(navGroups.de));
    expect(navGroups.de.items[1]?.label).not.toBe(navGroups.en.items[1]?.label);
  });

  it("follows the language of the shell and shows no switch then", async () => {
    window.localStorage.setItem("reelbox.language", "en");
    fakeApi({ "GET /jobs": { body: { jobs: [] } } });

    const { rerender } = render(
      <JobsPackagePage apiBase="/api" language="de" />,
    );
    expect(await screen.findByText(/keinen Auftrag/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "English" })).toBeNull();

    rerender(<JobsPackagePage apiBase="/api" language="en" />);
    expect(
      await screen.findByText(/No job since the start/),
    ).toBeInTheDocument();
    expect(window.localStorage.getItem("reelbox.language")).toBe("en");
  });

  it("has every text in German and English", () => {
    expect(missingKeys()).toEqual([]);
  });

  it("calls the API at apiBase and switches the language", async () => {
    window.localStorage.setItem("reelbox.language", "de");
    const calls = fakeApi({ "GET /jobs": { body: { jobs: [] } } });
    render(<JobsPackagePage apiBase="/api" />);
    expect(await screen.findByText(/keinen Auftrag/)).toBeInTheDocument();
    expect(calls[0]?.url).toBe("/api/jobs");
    await userEvent.click(screen.getByRole("button", { name: "English" }));
    expect(
      await screen.findByText(/No job since the start/),
    ).toBeInTheDocument();
    expect(window.localStorage.getItem("reelbox.language")).toBe("en");
  });
});
