export function Status({ value }: { value: string }) {
  const green = [
    "approved",
    "active",
    "available",
    "completed",
    "VALIDATION",
    "PROTOTYPE",
    "PILOT",
    "GROWTH",
  ];
  const red = ["rejected", "unavailable", "closed"];
  return (
    <span
      className={`badge ${green.includes(value) ? "badge-green" : red.includes(value) ? "badge-red" : "badge-orange"}`}
    >
      {value.replaceAll("_", " ")}
    </span>
  );
}

export function PageError({ error }: { error: unknown }) {
  return (
    <div className="card panel" role="alert">
      <strong>Sorğu tamamlanmadı</strong>
      <p className="error">
        {error instanceof Error ? error.message : "Naməlum xəta"}
      </p>
    </div>
  );
}
