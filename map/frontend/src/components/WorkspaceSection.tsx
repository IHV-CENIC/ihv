/** Keep a workspace section mounted while its visible content is collapsed. */

import type { ReactNode } from "react";
import { ChevronDown } from "lucide-react";

type WorkspaceSectionProps = {
  children: ReactNode;
  id: string;
  onOpenChange: (open: boolean) => void;
  open: boolean;
  title: string;
};

export function WorkspaceSection({
  children,
  id,
  onOpenChange,
  open,
  title,
}: WorkspaceSectionProps) {
  return (
    <section aria-labelledby={`${id}-heading`} className="workspace-section">
      <h3 id={`${id}-heading`}>
        <button
          aria-controls={`${id}-content`}
          aria-expanded={open}
          className="workspace-section-trigger"
          onClick={() => onOpenChange(!open)}
          type="button"
        >
          <span>{title}</span>
          <ChevronDown aria-hidden="true" data-open={open} size={18} />
        </button>
      </h3>
      <div className="workspace-section-content" hidden={!open} id={`${id}-content`}>
        {children}
      </div>
    </section>
  );
}
