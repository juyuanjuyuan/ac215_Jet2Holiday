import type { VerdictStatus } from "../api/types";
import { verdictClass, verdictLabel } from "../lib/format";

export function VerdictTag({ status, reason }: { status: VerdictStatus; reason?: string | null }) {
  const v = { status, reason };
  return <span className={`tag ${verdictClass(v)}`}>{verdictLabel(v)}</span>;
}
