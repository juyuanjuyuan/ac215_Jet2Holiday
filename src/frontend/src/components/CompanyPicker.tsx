import { useMemo, useState } from "react";
import type { Company } from "../api/types";
import { companyLabel, sortCompanies } from "../lib/format";

/** A search box that narrows the company list (350 companies in the label store), and the list itself. */
export function CompanyPicker({ items, value, onChange }: { items: Company[]; value: string; onChange: (cik: string) => void }) {
  const [q, setQ] = useState("");
  const options = useMemo(() => {
    const s = q.trim().toLowerCase();
    const all = sortCompanies(items);
    if (!s) return all;
    return all.filter((c) => c.cik === value || `${c.ticker ?? ""} ${c.name ?? ""} ${c.cik}`.toLowerCase().includes(s));
  }, [items, q, value]);

  return (
    <div className="picker">
      <label>
        Search
        <input type="search" placeholder="Ticker or name" value={q} onChange={(e) => setQ(e.target.value)} />
      </label>
      <label>
        Company
        <select value={value} onChange={(e) => onChange(e.target.value)}>
          {!items.some((c) => c.cik === value) && <option value={value}>{value}</option>}
          {options.map((c) => (
            <option key={c.cik} value={c.cik}>
              {companyLabel(c)} ({c.n_claims} claims)
            </option>
          ))}
        </select>
      </label>
      {q && <span className="small">{options.length} match{options.length === 1 ? "" : "es"}</span>}
    </div>
  );
}
