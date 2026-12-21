import { EmptyState } from "../../../components/common/States";

export const C1_EYEBROW = "Component 1 · Channel Growth Opportunity Prediction";

/** The backend has no Component 1 data access configured. A normal state, shown politely. */
export function NotConfigured({ message }: { message: string | null }) {
  return (
    <EmptyState title="Component 1 data is not connected yet">
      <p>{message ?? "Component 1 dashboard data access is not configured on this server."}</p>
      <p className="muted">
        The backend reads the nightly collection through a dedicated read-only login. Once the server
        administrator sets <code>C1_DASHBOARD_DB_URL</code>, this page shows the collected data.
      </p>
    </EmptyState>
  );
}

/** Connected, but no snapshot has been collected for the owned channels yet. */
export function NoSnapshots({ what }: { what: string }) {
  return (
    <EmptyState title={`No ${what} yet`}>
      <p>The nightly collection has not stored any Derana snapshots yet. Nothing is estimated or filled in.</p>
    </EmptyState>
  );
}
