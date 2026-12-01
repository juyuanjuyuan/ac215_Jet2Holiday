import type { TableStatus } from "../api/types";

export const FAMILIES = ["revenue", "gross_margin", "capex"] as const;

export function FamilySelect({ value, onChange }: { value: string; onChange: (f: string) => void }) {
  return (
    <label>
      Metric family
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="revenue">revenue</option>
        <option value="gross_margin">gross margin</option>
        <option value="capex">capex</option>
      </select>
    </label>
  );
}

/** The contract's rule: a table that is `unavailable` shows its reason and no number. */
export function Unavailable({ table }: { table: TableStatus }) {
  return (
    <div className="state empty">
      <p>Not available yet: {table.reason ?? "no reason given"}</p>
      <p className="small">Produced by {table.producer}.</p>
    </div>
  );
}
