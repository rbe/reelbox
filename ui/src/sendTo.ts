import type { SubsystemSend } from "@rbe/orgme-contract";
import { createContext, useContext } from "react";

// How the Downloaded page sends files to another subsystem (rule 9 and
// rule 15 of rbe/orgme-contract). The shell gives `sendTo` only when another
// subsystem takes records; without it the page shows no selection.
export const SendTo = createContext<SubsystemSend | undefined>(undefined);

export function useSendTo(): SubsystemSend | undefined {
  const sendTo = useContext(SendTo);
  return sendTo && sendTo.targets.length > 0 ? sendTo : undefined;
}
