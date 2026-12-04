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
  roles?: string[];
  "ihv:boundary_id"?: string;
  "ihv:boundary_name"?: string;
  "ihv:boundary_type"?: string;
};

export type RasterView = {
  asset: RasterAsset;
  id: string;
  label: string;
};

export type DatasetKind = "rgb" | "multispectral" | "vegetation_index";

/** Ways the imagery browser can divide the catalog into independently selectable sections. */
export type DatasetGrouping = "none" | "type" | "block" | "date";

/** Catalog metadata fields available for ordering imagery inside a browser section. */
export type DatasetSort = "type" | "block" | "date";

/** Direction applied to the imagery browser's catalog sort without changing map draw order. */
export type DatasetSortDirection = "ascending" | "descending";

export type VegetationIndex = "ndvi" | "ndre" | "gndvi" | "msavi" | "evi" | "ndwi";

/** Renderings available for RGB orthomosaics with red, green, and blue bands. */
export type RgbRendering = "rgb" | "vari";

export type Basemap = "street" | "topo" | "satellite";

export type Dataset = {
  asset: RasterAsset;
  date: string | null;
  enabled: boolean;
  feature: MapFeature;
  kind: DatasetKind;
  layerId: string;
  rgbRendering: RgbRendering | null;
  rasterViewId: string;
  rasterViews: RasterView[];
  supportsRgbVari: boolean;
  tileUrl: string;
  usesVegetationScale: boolean;
  vegetationIndex: VegetationIndex | null;
};

export type Boundary = {
  enabled: boolean;
  feature: MapFeature;
};

export type SensorGrouping = "block" | "type";

export type Sensor = {
  enabled: boolean;
  feature: MapFeature;
};

/** Map sensors whose public history opens first: a title and their inventory device names. */
export type SensorHistoryFocus = { title: string; devices: string[] };

export type Viewport = {
  center: [number, number];
  zoom: number;
};

export type OverlayCardId = "activeLayers";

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
  imageryGrouping?: DatasetGrouping;
  imagerySort?: DatasetSort;
  imagerySortDirection?: DatasetSortDirection;
  overlayCardPositions?: OverlayCardPositions;
  orderedDatasetIds?: string[];
  rgbRenderingByDatasetId?: Record<string, RgbRendering>;
  rasterViewByDatasetId?: Record<string, string>;
  selectedDate?: string | null;
  sensorGrouping?: SensorGrouping;
  sensorsVisible?: boolean;
  vegetationIndexByDatasetId?: Record<string, VegetationIndex>;
  version: 2;
  viewport?: Viewport;
};
