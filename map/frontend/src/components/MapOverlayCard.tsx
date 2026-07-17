/** Draggable, collapsible map overlays used by the imagery timeline and vegetation legend. */

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
  type RefObject,
} from "react";
import { ChevronDownIcon, GripVerticalIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader } from "@/components/ui/card";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";

import type { OverlayCardId, OverlayCardPosition } from "../types";

type MapOverlayCardProps = {
  action?: ReactNode;
  ariaLabel?: string;
  cardId: OverlayCardId;
  children: ReactNode;
  className: string;
  expanded: boolean;
  labelledBy?: string;
  mapPanelRef: RefObject<HTMLElement | null>;
  onExpandedChange: (expanded: boolean) => void;
  onPositionChange: (cardId: OverlayCardId, position: OverlayCardPosition) => void;
  position?: OverlayCardPosition;
  size?: "default" | "sm";
  title: ReactNode;
};

/** Render a bounded overlay that users can collapse and reposition within the map panel. */
export function MapOverlayCard({
  action,
  ariaLabel,
  cardId,
  children,
  className,
  expanded,
  labelledBy,
  mapPanelRef,
  onExpandedChange,
  onPositionChange,
  position,
  size = "default",
  title,
}: MapOverlayCardProps) {
  const cardRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<{
    cardHeight: number;
    cardWidth: number;
    pointerId: number;
    startClientX: number;
    startClientY: number;
    startPosition: OverlayCardPosition;
  } | null>(null);
  const [dragging, setDragging] = useState(false);

  const clampPosition = useCallback(
    (candidate: OverlayCardPosition, cardWidth: number, cardHeight: number) => {
      const panel = mapPanelRef.current;
      if (!panel) return candidate;
      return {
        x: Math.min(Math.max(0, candidate.x), Math.max(0, panel.clientWidth - cardWidth)),
        y: Math.min(Math.max(0, candidate.y), Math.max(0, panel.clientHeight - cardHeight)),
      };
    },
    [mapPanelRef],
  );

  useEffect(() => {
    if (!position) return;
    const card = cardRef.current;
    if (!card) return;
    const clamped = clampPosition(position, card.offsetWidth, card.offsetHeight);
    if (clamped.x !== position.x || clamped.y !== position.y) {
      onPositionChange(cardId, clamped);
    }
  }, [cardId, clampPosition, onPositionChange, position]);

  const finishDragging = (event: ReactPointerEvent<HTMLButtonElement>) => {
    if (dragRef.current?.pointerId !== event.pointerId) return;
    dragRef.current = null;
    setDragging(false);
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  };

  const startDragging = (event: ReactPointerEvent<HTMLButtonElement>) => {
    if (event.button !== 0) return;
    const panel = mapPanelRef.current;
    const card = cardRef.current;
    if (!panel || !card) return;
    event.preventDefault();
    const panelBounds = panel.getBoundingClientRect();
    const cardBounds = card.getBoundingClientRect();
    const startPosition = clampPosition(
      { x: cardBounds.left - panelBounds.left, y: cardBounds.top - panelBounds.top },
      cardBounds.width,
      cardBounds.height,
    );
    dragRef.current = {
      cardHeight: cardBounds.height,
      cardWidth: cardBounds.width,
      pointerId: event.pointerId,
      startClientX: event.clientX,
      startClientY: event.clientY,
      startPosition,
    };
    onPositionChange(cardId, startPosition);
    event.currentTarget.setPointerCapture(event.pointerId);
    setDragging(true);
  };

  const drag = (event: ReactPointerEvent<HTMLButtonElement>) => {
    const current = dragRef.current;
    if (!current || current.pointerId !== event.pointerId) return;
    event.preventDefault();
    onPositionChange(
      cardId,
      clampPosition(
        {
          x: current.startPosition.x + event.clientX - current.startClientX,
          y: current.startPosition.y + event.clientY - current.startClientY,
        },
        current.cardWidth,
        current.cardHeight,
      ),
    );
  };

  return (
    <div
      className={`map-overlay-card ${className}${dragging ? " is-dragging" : ""}`}
      ref={cardRef}
      style={
        position
          ? {
              bottom: "auto",
              left: `${position.x}px`,
              margin: 0,
              right: "auto",
              top: `${position.y}px`,
            }
          : undefined
      }
    >
      <Collapsible onOpenChange={onExpandedChange} open={expanded}>
        <Card
          aria-label={ariaLabel}
          aria-labelledby={labelledBy}
          className="map-overlay-card-surface"
          role="region"
          size={size}
        >
          <CardHeader>
            <CollapsibleTrigger asChild>
              <Button className="map-overlay-card-toggle" type="button" variant="ghost">
                {title}
                <ChevronDownIcon aria-hidden="true" data-slot="map-overlay-card-chevron" />
              </Button>
            </CollapsibleTrigger>
            <CardAction className="map-overlay-card-actions">
              {action}
              <Button
                aria-label={`Move ${ariaLabel || cardId}`}
                className="map-overlay-card-drag-handle"
                onPointerCancel={finishDragging}
                onPointerDown={startDragging}
                onPointerMove={drag}
                onPointerUp={finishDragging}
                size="icon-sm"
                type="button"
                variant="ghost"
              >
                <GripVerticalIcon aria-hidden="true" />
              </Button>
            </CardAction>
          </CardHeader>
          <CollapsibleContent>
            <CardContent>{children}</CardContent>
          </CollapsibleContent>
        </Card>
      </Collapsible>
    </div>
  );
}

type MapScaleLegendProps = Pick<
  MapOverlayCardProps,
  "expanded" | "mapPanelRef" | "onExpandedChange" | "onPositionChange" | "position"
>;

/** Render the floating legend used only while a vegetation layer is visible. */
export function MapScaleLegend({
  expanded,
  mapPanelRef,
  onExpandedChange,
  onPositionChange,
  position,
}: MapScaleLegendProps) {
  return (
    <MapOverlayCard
      ariaLabel="Vegetation index color scale"
      cardId="vegetation"
      className="map-scale-legend map-react-scale-legend"
      expanded={expanded}
      mapPanelRef={mapPanelRef}
      onExpandedChange={onExpandedChange}
      onPositionChange={onPositionChange}
      position={position}
      size="sm"
      title={<strong className="map-scale-legend-title">Vegetation index</strong>}
    >
      <div aria-hidden="true" className="map-scale-legend-ramp" />
      <div className="map-scale-legend-labels">
        <span>Low −1</span>
        <span>0</span>
        <span>High +1</span>
      </div>
    </MapOverlayCard>
  );
}
