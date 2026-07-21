/** Shared bulk-selection actions for public-map feature control panels. */

import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";

type FeatureSelectionActionsProps = {
  ariaLabel: string;
  className?: string;
  onAll: () => void;
  onInvert: () => void;
  onNone: () => void;
};

/** Render the common All, None, and Invert actions without owning feature state. */
export function FeatureSelectionActions({
  ariaLabel,
  className,
  onAll,
  onInvert,
  onNone,
}: FeatureSelectionActionsProps) {
  return (
    <div
      className={
        className ? `selection-action-control ${className}` : "selection-action-control"
      }
    >
      <span>Selection</span>
      <ButtonGroup aria-label={ariaLabel} className="selection-actions">
        <Button onClick={onAll} size="xs" type="button" variant="outline">
          All
        </Button>
        <Button onClick={onNone} size="xs" type="button" variant="outline">
          None
        </Button>
        <Button onClick={onInvert} size="xs" type="button" variant="outline">
          Invert
        </Button>
      </ButtonGroup>
    </div>
  );
}
