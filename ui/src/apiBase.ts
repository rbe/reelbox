import { createContext, useContext } from "react";

// The start of the URL of the reelbox API (contract rule 9 of
// rbe/orgme-contract). Inside OrgMe it is a route of the OrgMe server, which
// the UI package gets as `apiBase`.
export const ApiBase = createContext("");

export function useApiBase(): string {
  return useContext(ApiBase);
}
