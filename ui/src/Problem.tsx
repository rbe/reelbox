import { ErrorState } from "@rbe/orgme-ui";
import { ApiProblem } from "./api";
import type { Translate } from "./language";

/** The text for a failed call: the text of the API, or what to do when it did not answer. */
export function problemText(error: unknown, t: Translate): string {
  if (error instanceof ApiProblem) {
    if (error.status === 0) return t("noAnswer");
    return error.message || t("errorStatus", { status: error.status });
  }
  return t("noAnswer");
}

export function Problem({
  error,
  t,
  retry,
}: {
  error: unknown;
  t: Translate;
  retry: () => void;
}) {
  return (
    <ErrorState onRetry={retry} retryLabel={t("reload")}>
      {problemText(error, t)}
    </ErrorState>
  );
}
