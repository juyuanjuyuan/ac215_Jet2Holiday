import { Link } from "react-router-dom";

export function NotFound() {
  return (
    <div className="state empty">
      <h1 className="page-title">Page not found</h1>
      <p>
        There is no page at this address. <Link to="/companies">Go to the company ledger</Link>.
      </p>
    </div>
  );
}
