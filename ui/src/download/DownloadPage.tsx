import { Btn, Card, EmptyState, PageHead } from "@rbe/orgme-ui";
import { type FormEvent, useCallback, useState } from "react";
import {
  addressHost,
  hostAllowed,
  readAllowedHosts,
  saveAllowedHosts,
  startDownload,
} from "../api";
import { useApiBase } from "../apiBase";
import type { Translate } from "../language";
import { Problem, problemText } from "../Problem";
import { useLoad } from "../useLoad";
import { SyncForm } from "./SyncForm";

// The Download page: one address with one button that names its host, the sync
// of saved posts, and the list of allowed hosts (decision 12 of ADR-0025 of rbe/finanzdesk).
export function DownloadPage({ t }: { t: Translate }) {
  const apiBase = useApiBase();
  const load = useCallback(() => readAllowedHosts(apiBase), [apiBase]);
  const hosts = useLoad(load);
  if (hosts.error !== undefined && hosts.data === undefined) {
    return (
      <>
        <PageHead title={t("downloadTitle")} />
        <Problem error={hosts.error} t={t} retry={hosts.reload} />
      </>
    );
  }
  if (hosts.data === undefined) {
    return (
      <>
        <PageHead title={t("downloadTitle")} />
        <p role="status">{t("loadingHosts")}</p>
      </>
    );
  }
  return <DownloadForms t={t} hosts={hosts.data} />;
}

function DownloadForms({
  t,
  hosts: firstHosts,
}: {
  t: Translate;
  hosts: string[];
}) {
  const apiBase = useApiBase();
  const [hosts, setHosts] = useState(firstHosts);
  const [address, setAddress] = useState("");
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState("");
  const host = addressHost(address);
  const allowed = host !== "" && hostAllowed(host, hosts);

  async function download(event: FormEvent) {
    event.preventDefault();
    setMessage("");
    setProblem("");
    if (!host) return setProblem(t("notAnAddress"));
    if (!allowed) return setProblem(t("hostNotAllowed", { host }));
    try {
      await startDownload(apiBase, address.trim());
      setAddress("");
      setMessage(t("downloadQueued"));
    } catch (error) {
      setProblem(problemText(error, t));
    }
  }

  return (
    <>
      <PageHead title={t("downloadTitle")} sub={t("downloadIntro")} />
      <Card>
        <form className="reelbox-row" onSubmit={download}>
          <label className="reelbox-grow">
            {t("address")}
            <input
              type="url"
              value={address}
              placeholder={t("addressHint")}
              onChange={(event) => setAddress(event.target.value)}
            />
          </label>
          <Btn type="submit" disabled={!allowed}>
            {host ? t("downloadFrom", { host }) : t("downloadNoHost")}
          </Btn>
        </form>
        {host && !allowed && (
          <p className="reelbox-note">{t("hostNotAllowed", { host })}</p>
        )}
        {message && (
          <p role="status">
            {message} <a href="jobs">{t("openJobs")}</a>
          </p>
        )}
        {problem && <p role="alert">{problem}</p>}
      </Card>
      <SyncForm t={t} hosts={hosts} />
      <AllowedHosts t={t} hosts={hosts} saved={setHosts} />
    </>
  );
}

function AllowedHosts({
  t,
  hosts,
  saved,
}: {
  t: Translate;
  hosts: string[];
  saved: (hosts: string[]) => void;
}) {
  const apiBase = useApiBase();
  const [entry, setEntry] = useState("");
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState("");

  async function store(next: string[]) {
    setMessage("");
    setProblem("");
    try {
      saved(await saveAllowedHosts(apiBase, next));
      setMessage(t("hostsSaved"));
      return true;
    } catch (error) {
      setProblem(problemText(error, t));
      return false;
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!entry.trim()) return;
    if (await store([...hosts, entry.trim()])) setEntry("");
  }

  return (
    <Card title={t("hostsTitle")}>
      <p>{t("hostsIntro")}</p>
      {hosts.length === 0 ? (
        <EmptyState>{t("noHosts")}</EmptyState>
      ) : (
        <ul className="reelbox-list">
          {hosts.map((host) => (
            <li key={host}>
              <span>{host}</span>
              <Btn
                variant="ghost"
                size="sm"
                onClick={() =>
                  void store(hosts.filter((item) => item !== host))
                }
              >
                {t("removeHost", { host })}
              </Btn>
            </li>
          ))}
        </ul>
      )}
      <form className="reelbox-row" onSubmit={add}>
        <label className="reelbox-grow">
          {t("newHost")}
          <input
            value={entry}
            onChange={(event) => setEntry(event.target.value)}
          />
        </label>
        <Btn type="submit" variant="secondary">
          {t("addHost")}
        </Btn>
      </form>
      {message && <p role="status">{message}</p>}
      {problem && <p role="alert">{problem}</p>}
    </Card>
  );
}
