export type MapFeature = {
  id?: string | number;
  bbox?: [number, number, number, number];
  properties: Record<string, any>;
  geometry: any;
  assets?: Record<string, RasterAsset>;
};

export type RasterAsset = {
  href: string;
  type?: string;
};

export type DatasetKind = "rgb" | "multispectral" | "ndvi";

export type Dataset = {
  asset: RasterAsset;
  date: string | null;
  enabled: boolean;
  feature: MapFeature;
  kind: DatasetKind;
  layerId: string;
  tileUrl: string;
  usesVegetationScale: boolean;
};

export type Boundary = {
  enabled: boolean;
  feature: MapFeature;
};

export type Sensor = {
  enabled: boolean;
  feature: MapFeature;
};

export type Viewport = {
  center: [number, number];
  zoom: number;
};

export type OverlayCardId = "timeline" | "vegetation";

export type OverlayCardPosition = {
  x: number;
  y: number;
};

export type OverlayCardPositions = Partial<Record<OverlayCardId, OverlayCardPosition>>;

export type PersistedUiState = {
  disclosures?: Record<string, boolean>;
  enabledBoundaryIds?: string[];
  enabledDatasetIds?: string[];
  enabledSensorIds?: string[];
  overlayCardPositions?: OverlayCardPositions;
  orderedDatasetIds?: string[];
  selectedDate?: string | null;
  sensorsVisible?: boolean;
  version: 1;
  viewport?: Viewport;
};
