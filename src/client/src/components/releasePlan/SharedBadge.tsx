import type { ShareAccess } from "../../lib/releasePlan/planTypes";

/** What each shared level lets the user do, as shown to them. */
const ACCESS_LABEL: Readonly<Record<ShareAccess, string>> = {
  read: "Read only",
  write: "Can edit",
};

/** "Shared with you · <level>" pill for a plan owned by someone else. */
export function SharedBadge({ access, className = "" }: { access: ShareAccess; className?: string }) {
  return (
    <span className={`inline-block whitespace-nowrap rounded-full border border-line-bold bg-surface-raised px-2 py-0.5 text-xs font-medium text-fg-muted ${className}`}>
      {`Shared with you · ${ACCESS_LABEL[access]}`}
    </span>
  );
}
