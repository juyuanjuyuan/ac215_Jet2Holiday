import type { VerdictStatus } from "../api/types";
import { VERDICT_LABEL } from "../lib/format";

export function VerdictTag({ status }: { status: VerdictStatus }) {
  return <span className={`tag ${status}`}>{VERDICT_LABEL[status] ?? status}</span>;
}
