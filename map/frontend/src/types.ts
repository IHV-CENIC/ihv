export type MapFeature = {
  type: "Feature";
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

export type DatasetKind = "rgb" | "multispectral" | "vegetation_index";

export type VegetationIndex = "ndvi" | "ndre" | "gndvi";

export type Basemap = "street" | "topo" | "satellite";

export type Dataset = {
  asset: RasterAsset;
  date: string | null;
  enabled: boolean;
  feature: MapFeature;
  kind: DatasetKind;
  layerId: string;
  tileUrl: string;
  usesVegetationScale: boolean;
  vegetationIndex: VegetationIndex | null;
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

export type OverlayCardId = "activeLayers" | "timeline" | "vegetation";

export type OverlayCardPosition = {
  x: number;
  y: number;
};

export type OverlayCardPositions = Partial<Record<OverlayCardId, OverlayCardPosition>>;

export type PersistedUiState = {
  basemap?: Basemap;
  disclosures?: Record<string, boolean>;
  enabledBoundaryIds?: string[];
  enabledDatasetIds?: string[];
  enabledSensorIds?: string[];
  knownBoundaryIds?: string[];
  knownDatasetIds?: string[];
  knownSensorIds?: string[];
  overlayCardPositions?: OverlayCardPositions;
  orderedDatasetIds?: string[];
  selectedDate?: string | null;
  sensorsVisible?: boolean;
  vegetationIndexByDatasetId?: Record<string, VegetationIndex>;
  version: 2;
  viewport?: Viewport;
};
