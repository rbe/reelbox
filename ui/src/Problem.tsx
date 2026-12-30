import { ErrorState } from "@rbe/orgme-ui";
import { ApiProblem } from "./api";
import type { Translate } from "./language";
import type { Loaded } from "./useLoad";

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

/** The error of a load with its retry, or the loading text until the first answer. */
export function LoadState({
  load,
  loading,
  t,
}: {
  load: Loaded<unknown>;
  loading: string;
  t: Translate;
}) {
  if (load.error !== undefined)
    return <Problem error={load.error} t={t} retry={load.reload} />;
  return load.data === undefined ? <p role="status">{loading}</p> : null;
}
