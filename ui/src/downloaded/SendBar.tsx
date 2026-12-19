import type { SendResult, SubsystemSend } from "@rbe/orgme-contract";
import { Btn } from "@rbe/orgme-ui";
import { useState } from "react";
import type { Translate } from "../language";

// The buttons that send the selected files to another subsystem. The shell
// copies each file and its transcripts (rule 15 and 16 of rbe/orgme-contract).
// Nothing is sent before the owner presses a button.
export function SendBar({
  sendTo,
  selected,
  sent,
  t,
}: {
  sendTo: SubsystemSend;
  selected: string[];
  sent: () => void;
  t: Translate;
}) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<SendResult | null>(null);
  const [problem, setProblem] = useState("");
  async function send(target: string) {
    setBusy(true);
    setProblem("");
    setResult(null);
    try {
      setResult(await sendTo.send(target, selected));
      sent();
    } catch (error) {
      const detail = error instanceof Error ? error.message : String(error);
      setProblem(t("sendFailed", { detail }));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="reelbox-send">
      <p className="reelbox-note">
        {t("selectedCount", { count: selected.length })}
      </p>
      <div className="reelbox-row">
        {sendTo.targets.map((target) => (
          <Btn
            key={target.name}
            variant="secondary"
            disabled={busy || selected.length === 0}
            onClick={() => send(target.name)}
          >
            {t("sendTo", { title: target.title })}
          </Btn>
        ))}
      </div>
      {busy && <p role="status">{t("sending")}</p>}
      {problem && <p role="alert">{problem}</p>}
      {result && <SendReport result={result} t={t} />}
    </div>
  );
}

function SendReport({ result, t }: { result: SendResult; t: Translate }) {
  return (
    <div role="status">
      {result.sent.length > 0 && (
        <>
          <p>{t("sentCount", { count: result.sent.length })}</p>
          <ul className="reelbox-hits">
            {result.sent.map((entry) => (
              <li key={entry.path}>
                <a href={entry.href}>{entry.title}</a>
              </li>
            ))}
          </ul>
        </>
      )}
      {result.problems.length > 0 && (
        <ul className="reelbox-hits" role="alert">
          {result.problems.map((entry) => (
            <li key={entry.path}>
              {t("sendProblem", { path: entry.path, detail: entry.detail })}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
