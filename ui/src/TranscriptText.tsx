import { EmptyState } from "@rbe/orgme-ui";
import type { Translate } from "./language";

/** The text of one transcript, or a note when it holds no words. */
export function TranscriptText({ text, t }: { text: string; t: Translate }) {
  return text.trim() ? (
    <p className="reelbox-text">{text}</p>
  ) : (
    <EmptyState>{t("emptyTranscript")}</EmptyState>
  );
}
