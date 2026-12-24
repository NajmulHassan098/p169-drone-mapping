interface StatusBadgeProps {
  status: string | null | undefined;
}

export function StatusBadge({ status }: StatusBadgeProps) {
  const s = (status || "draft").toLowerCase();
  let cls = "badge-neutral";
  let label = "Draft";

  if (s === "complete") {
    cls = "badge-success";
    label = "Complete";
  } else if (s === "running" || s === "processing") {
    cls = "badge-info";
    label = "Running";
  } else if (s === "queued") {
    cls = "badge-warning";
    label = "Queued";
  } else if (s === "validated") {
    cls = "badge-success";
    label = "Ready";
  } else if (s === "failed") {
    cls = "badge-danger";
    label = "Failed";
  } else if (s === "cancelled") {
    cls = "badge-neutral";
    label = "Cancelled";
  }

  return <span className={`badge ${cls}`}>{label}</span>;
}
