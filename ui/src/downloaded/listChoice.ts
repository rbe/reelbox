// What the owner chose for the list of downloads. The number of files stays in
// the browser. The type and the search stay in the tab, so the way back from a
// file shows the same list, and a new tab shows every file.

import type { MediaKind } from "../api";

export const FILE_KINDS: readonly MediaKind[] = ["video", "audio", "image"];
export const PART_SIZES: readonly number[] = [25, 50, 100];

/** A kind of file, or "" for every kind. */
export type KindFilter = MediaKind | "";

export interface ListFilter {
  kind: KindFilter;
  name: string;
}

const PART_KEY = "reelbox.downloads.part";
const KIND_KEY = "reelbox.downloads.kind";
const NAME_KEY = "reelbox.downloads.name";

export function rememberedPart(): number {
  const stored = Number(window.localStorage.getItem(PART_KEY));
  return PART_SIZES.includes(stored) ? stored : PART_SIZES[0];
}

export function rememberPart(part: number): void {
  window.localStorage.setItem(PART_KEY, String(part));
}

export function kindFilter(value: string | null): KindFilter {
  return FILE_KINDS.find((kind) => kind === value) ?? "";
}

export function rememberedFilter(): ListFilter {
  return {
    kind: kindFilter(window.sessionStorage.getItem(KIND_KEY)),
    name: window.sessionStorage.getItem(NAME_KEY) ?? "",
  };
}

export function rememberFilter({ kind, name }: ListFilter): void {
  window.sessionStorage.setItem(KIND_KEY, kind);
  window.sessionStorage.setItem(NAME_KEY, name);
}
