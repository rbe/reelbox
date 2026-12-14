import { vi } from "vitest";

export interface FakeAnswer {
  status?: number;
  body: unknown;
}

export interface FakeCall {
  method: string;
  url: string;
  body: unknown;
}

/**
 * Replaces fetch with a table of answers. A key is "METHOD /path?query"; the
 * first key that the URL starts with answers. Each call is recorded.
 */
export function fakeApi(
  table: Record<string, FakeAnswer | (() => FakeAnswer)>,
): FakeCall[] {
  const calls: FakeCall[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, init?: RequestInit) => {
      const method = (init?.method ?? "GET").toUpperCase();
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ method, url: input, body });
      const key = Object.keys(table)
        .filter((entry) => {
          const [entryMethod, entryPath] = entry.split(" ");
          return entryMethod === method && input.startsWith(`/api${entryPath}`);
        })
        .sort((a, b) => b.length - a.length)[0];
      if (!key) throw new TypeError("no answer");
      const found = table[key];
      const answer = typeof found === "function" ? found() : found;
      return new Response(JSON.stringify(answer.body), {
        status: answer.status ?? 200,
        headers: { "content-type": "application/json" },
      });
    }),
  );
  return calls;
}
