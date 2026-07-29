import { AlertCircle, Inbox, LockKeyhole } from "lucide-react";
import { Button } from "./ui/button";

export function LoadingState({ rows = 5 }: { rows?: number }) {
  return (
    <div className="animate-pulse divide-y divide-slate-100" aria-label="Loading">
      {Array.from({ length: rows }).map((_, index) => (
        <div className="flex h-12 items-center gap-4 px-5" key={index}>
          <span className="h-3 w-1/4 rounded bg-slate-100" />
          <span className="h-3 w-1/5 rounded bg-slate-100" />
          <span className="ml-auto h-3 w-16 rounded bg-slate-100" />
        </div>
      ))}
    </div>
  );
}

export function EmptyState({ title, description, action }: { title: string; description: string; action?: React.ReactNode }) {
  return (
    <div className="grid min-h-52 place-items-center px-6 py-12 text-center">
      <div className="max-w-sm">
        <Inbox className="mx-auto text-slate-400" size={24} />
        <h3 className="mt-3 text-sm font-semibold text-slate-900">{title}</h3>
        <p className="mt-1 text-sm leading-6 text-slate-500">{description}</p>
        {action ? <div className="mt-4">{action}</div> : null}
      </div>
    </div>
  );
}

export function ErrorState({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="grid min-h-52 place-items-center px-6 py-12 text-center">
      <div className="max-w-sm">
        <AlertCircle className="mx-auto text-red-600" size={24} />
        <h3 className="mt-3 text-sm font-semibold text-slate-900">Could not load this view</h3>
        <p className="mt-1 text-sm leading-6 text-slate-500">{message}</p>
        {retry ? <Button className="mt-4" onClick={retry}>Try again</Button> : null}
      </div>
    </div>
  );
}

export function PermissionState() {
  return (
    <div className="grid min-h-72 place-items-center text-center">
      <div>
        <LockKeyhole className="mx-auto text-slate-400" size={26} />
        <h2 className="mt-3 text-sm font-semibold">Admin access required</h2>
        <p className="mt-1 text-sm text-slate-500">Your workspace role cannot manage this setting.</p>
      </div>
    </div>
  );
}
