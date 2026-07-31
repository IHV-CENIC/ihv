/** Explain the map's available vegetation and RGB index views without changing a selected layer. */

import { useEffect, useRef } from "react";

import { Button } from "@/components/ui/button";

import { VEGETATION_INDEX_HELP_ITEMS } from "../mapRasterRendering";

type VegetationIndexHelpDialogProps = {
  onOpenChange: (open: boolean) => void;
  open: boolean;
};

/** Keep the index guide in the native modal top layer while it is open. */
export function VegetationIndexHelpDialog({
  onOpenChange,
  open,
}: VegetationIndexHelpDialogProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      aria-labelledby="vegetation-index-help-title"
      className="vegetation-index-help-dialog"
      id="vegetation-index-help"
      onClose={() => onOpenChange(false)}
      ref={dialogRef}
    >
      <div className="vegetation-index-help-content">
        <header className="vegetation-index-help-heading">
          <div>
            <p className="eyebrow">Map interpretation guide</p>
            <h2 id="vegetation-index-help-title">Vegetation and visual indices</h2>
          </div>
          <Button
            aria-label="Close vegetation index guide"
            onClick={() => onOpenChange(false)}
            size="icon-sm"
            type="button"
            variant="outline"
          >
            <span aria-hidden="true">×</span>
          </Button>
        </header>
        <p className="vegetation-index-help-intro">
          Red means lower and green means higher on the visible scale. Compare the same index
          from captures with compatible timing and processing; use field observations before
          making a management decision.
        </p>
        <dl className="vegetation-index-help-list">
          {VEGETATION_INDEX_HELP_ITEMS.map(({ description, label }) => (
            <div className="vegetation-index-help-item" key={label}>
              <dt>{label}</dt>
              <dd>{description}</dd>
            </div>
          ))}
        </dl>
      </div>
    </dialog>
  );
}
