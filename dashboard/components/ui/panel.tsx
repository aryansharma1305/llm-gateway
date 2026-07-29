export function Panel({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <section className={`border border-slate-200 bg-white ${className}`}>{children}</section>;
}

export function PanelHeader({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex min-h-14 items-center justify-between gap-4 border-b border-slate-200 px-4 py-3 sm:px-5">
      <div className="min-w-0">
        <h2 className="text-sm font-semibold text-slate-950">{title}</h2>
        {description ? <p className="mt-0.5 truncate text-xs text-slate-500">{description}</p> : null}
      </div>
      {action}
    </div>
  );
}
