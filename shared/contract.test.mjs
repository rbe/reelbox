// id: ADR-0004
// Client side of the shared contract. The cases live next to this file.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { test } from "node:test";
import { getCACertificates, setDefaultCACertificates } from "node:tls";
import { fileURLToPath } from "node:url";

import {
  createReelboxClient,
  ReelboxClientError,
  validateRequest,
  validateResponse,
} from "../client/dist/index.js";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const cases = JSON.parse(await readFile(new URL("./contract/cases.json", import.meta.url), "utf8"));
const spec = JSON.parse(await readFile(new URL("./openapi.json", import.meta.url), "utf8"));

const callers = {
  "/doctor": (client, body) => client.doctor(body),
  "/download": (client, body) => client.download(body),
  "/instagram/saved": (client, body) => client.instagramSaved(body),
  "/instagram/account": (client, body) => client.instagramAccount(body),
  "/instagram/collections": (client, body) => client.instagramCollections(body),
  "/youtube/saved": (client, body) => client.youtubeSaved(body),
  "/youtube/account": (client, body) => client.youtubeAccount(body),
  "/run": (client, body) => client.run(body),
  "/transcribe": (client, body) => client.transcribe(body),
  "/instagram/cookies": (client, body) => client.instagramCookies(body),
  "/health": (client) => client.health(),
  "/jobs": (client) => client.jobs(),
  "/jobs/{id}": (client, body) => client.job(body.id),
  "/jobs/download": (client, body) => client.startDownload(body),
  "/jobs/sync": (client, body) => client.startSync(body),
  "/jobs/transcribe": (client, body) => client.startTranscribe(body),
  "/jobs/model": (client, body) => client.startModel(body),
  "/media": (client) => client.media(),
  "/media/file": (client, body) => client.mediaFile(body.path),
  "/transcripts/text": (client, body) => client.transcript(body.path),
  "/search": (client, body) => client.search(body.q),
  "/timeline": (client, body) => client.timeline(body.from, body.to),
  "/export": (client, body) => client.exportRecord(body.path),
  "/tools": (client) => client.tools(),
  "/settings/allowed-hosts": (client) => client.allowedHosts(),
  "/models": (client) => client.models(),
};

function sorted(values) {
  return [...values].sort();
}

test("client covers every path", () => {
  assert.deepEqual(sorted(Object.keys(callers)), sorted(Object.keys(spec.paths)));
});

test("every path has a valid request and response", () => {
  const requestPaths = cases.requests.filter((item) => item.valid).map((item) => item.path);
  const responsePaths = cases.responses
    .filter((item) => item.valid && (item.status === "200" || item.status === "202"))
    .map((item) => item.path);
  assert.deepEqual(sorted(new Set(requestPaths)), sorted(Object.keys(spec.paths)));
  assert.deepEqual(sorted(new Set(responsePaths)), sorted(Object.keys(spec.paths)));
});

test("request cases", () => {
  for (const item of cases.requests) {
    const errors = validateRequest(item.path, item.method, item.body);
    if (item.valid) {
      assert.deepEqual(errors, [], item.name);
    } else {
      assert.notEqual(errors.length, 0, item.name);
    }
  }
});

test("response cases", () => {
  for (const item of cases.responses) {
    const errors = validateResponse(item.path, item.method, item.status, item.body);
    if (item.valid) {
      assert.deepEqual(errors, [], item.name);
    } else {
      assert.notEqual(errors.length, 0, item.name);
    }
  }
});

function startServer() {
  return new Promise((resolve, reject) => {
    const home = mkdtempSync(path.join(tmpdir(), "reelbox-contract-"));
    const child = spawn("python3", ["-m", "server", "--port", "0"], {
      cwd: root,
      env: {
        ...process.env,
        HOME: home,
        XDG_CONFIG_HOME: path.join(home, "config"),
        XDG_DATA_HOME: path.join(home, "data"),
        XDG_CACHE_HOME: path.join(home, "cache"),
        COOKIES: path.join(home, "missing-cookies.txt"),
      },
      stdio: ["ignore", "pipe", "pipe"],
    });
    let out = "";
    let err = "";
    const timer = setTimeout(() => {
      child.kill();
      reject(new Error(`server did not listen\n${out}\n${err}`));
    }, 5000);
    child.stdout.on("data", (chunk) => {
      out += chunk;
      const match = out.match(/reelbox-http listening (https:\/\/\S+)/);
      if (match) {
        clearTimeout(timer);
        const certificate = path.join(home, "data", "reelbox", "tls", "cert.pem");
        resolve({ child, baseUrl: match[1], certificate });
      }
    });
    child.stderr.on("data", (chunk) => {
      err += chunk;
    });
    child.on("exit", (code) => {
      if (!out.includes("listening")) {
        clearTimeout(timer);
        reject(new Error(`server exited ${code}\n${err}`));
      }
    });
  });
}

function clientWithAnswer(status, body, calls = []) {
  return createReelboxClient({
    baseUrl: "https://reelbox.test",
    fetch: async (url, init) => {
      calls.push({ url, headers: init.headers });
      return new Response(body, { status });
    },
  });
}

test("media file returns the bytes of the asked part", async () => {
  const calls = [];
  const client = clientWithAnswer(206, new Uint8Array([0, 255, 7]), calls);
  const answer = await client.mediaFile("Youtube/ada/talk [x].mp4", "bytes=0-2");
  assert.deepEqual([...new Uint8Array(await answer.arrayBuffer())], [0, 255, 7]);
  assert.equal(calls[0].url, "https://reelbox.test/media/file?path=Youtube%2Fada%2Ftalk%20%5Bx%5D.mp4");
  assert.equal(calls[0].headers.range, "bytes=0-2");
});

test("media file reports the error of the API", async () => {
  const client = clientWithAnswer(404, JSON.stringify({ error: "No such file.", code: "not_found" }));
  await assert.rejects(
    () => client.mediaFile("gone.mp4"),
    (error) =>
      error instanceof ReelboxClientError && error.status === 404 && error.message === "No such file.",
  );
});

test("timeline asks for both days", async () => {
  const calls = [];
  await clientWithAnswer(200, JSON.stringify({ items: [] }), calls).timeline("2026-12-01", "2026-12-31");
  assert.equal(calls[0].url, "https://reelbox.test/timeline?from=2026-12-01&to=2026-12-31");
});

test("export asks for the record of one file", async () => {
  const calls = [];
  const record = cases.responses.find((item) => item.path === "/export" && item.valid && item.status === "200").body;
  const answer = await clientWithAnswer(200, JSON.stringify(record), calls).exportRecord("ada/talk [x].mp4");
  assert.deepEqual(answer, record);
  assert.equal(calls[0].url, "https://reelbox.test/export?path=ada%2Ftalk%20%5Bx%5D.mp4");
});

test("tools returns the list of the API", async () => {
  const calls = [];
  const list = cases.responses.find((item) => item.path === "/tools" && item.valid && item.status === "200").body;
  const answer = await clientWithAnswer(200, JSON.stringify(list), calls).tools();
  assert.deepEqual(answer, list);
  assert.equal(calls[0].url, "https://reelbox.test/tools");
});

test("live cases", async () => {
  const started = await startServer();
  const trusted = getCACertificates("default");
  try {
    setDefaultCACertificates([...trusted, await readFile(started.certificate, "utf8")]);
    const client = createReelboxClient({ baseUrl: started.baseUrl });
    for (const item of cases.live) {
      if (item.status === 200) {
        const result = await callers[item.path](client, item.body);
        assert.equal(result.command, item.command, item.name);
        assert.equal(result.exit_code, item.exit_code, item.name);
        assert.ok(result.stdout.includes(item.stdout_contains ?? ""), item.name);
        assert.ok(result.stderr.includes(item.stderr_contains ?? ""), item.name);
      } else {
        await assert.rejects(
          () => callers[item.path](client, item.body),
          (error) => error instanceof ReelboxClientError && error.status === 0,
          item.name,
        );
        const response = await fetch(`${started.baseUrl}${item.path}`, {
          method: "POST",
          headers: {
            accept: "application/json",
            "content-type": "application/json",
          },
          body: JSON.stringify(item.body),
        });
        const payload = await response.json();
        assert.equal(response.status, item.status, item.name);
        assert.deepEqual(
          validateResponse(item.path, "post", String(response.status), payload),
          [],
          item.name,
        );
      }
    }
  } finally {
    setDefaultCACertificates(trusted);
    const exited = new Promise((resolve) => started.child.once("exit", resolve));
    started.child.kill();
    await exited;
  }
});
