export default function DashboardPanel({ title, children }) {
  return (
    <section className="dashboard-panel">
      <h2>{title}</h2>
      <div>{children}</div>
    </section>
  );
}
