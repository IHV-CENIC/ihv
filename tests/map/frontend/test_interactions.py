"""Regression coverage for public map controls, persistence, and imagery interactions."""

from __future__ import annotations

from pathlib import Path

from tests.support.map_frontend_support import (
    FRONTEND_SOURCE_ROOT,
    STYLESHEET_ENTRY,
    read_stylesheet,
    stylesheet_partials,
)


ROOT = Path(__file__).parents[3]


def test_every_stylesheet_partial_is_imported_by_the_entry_manifest() -> None:
    """A partial that no longer reaches the entry stylesheet ships no rules at all."""
    imported = stylesheet_partials()
    present = sorted((FRONTEND_SOURCE_ROOT / "styles").rglob("*.css"))

    assert sorted(imported) == present
    assert len(imported) == len(set(imported))
    entry = STYLESHEET_ENTRY.read_text(encoding="utf-8")
    assert entry.startswith('@import "tailwindcss";')
    assert "{" not in entry, "the entry stylesheet is an import manifest, not a rule sheet"


def test_shadcn_accordion_content_can_grow_after_catalog_data_loads() -> None:
    """Keep dynamically loaded control content from being height-clipped."""
    accordion = (ROOT / "map/frontend/src/components/ui/accordion.tsx").read_text()

    assert 'data-slot="accordion-content"' in accordion
    assert "h-(--radix-accordion-content-height)" not in accordion


def test_react_frontend_uses_a_horizontal_control_bar_instead_of_a_sidebar() -> None:
    """Protect the compact top-bar layout and disclosure ownership."""
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    panel = (ROOT / "map/frontend/src/components/MapControlPanel.tsx").read_text()
    styles = read_stylesheet()

    assert '<header className="topbar">' in app
    assert 'aria-label="Map layer controls" className="topbar-menu"' in app
    assert 'className="topbar-footer"' not in app
    assert "Open STAC API" not in app
    assert "Open TiTiler" not in app
    assert '<aside className="sidebar"' not in app
    assert 'value={(disclosures[panelId] ?? false) ? panelId : ""}' in panel
    assert '"panel:imagery": panelId === "panel:imagery" ? expanded : false' in panel
    assert '"panel:boundaries": panelId === "panel:boundaries" ? expanded : false' in panel
    assert '"panel:sensors": panelId === "panel:sensors" ? expanded : false' in panel
    assert "panel:reference" not in panel
    assert "grid-template-rows: auto minmax(0, 1fr);" in styles
    assert "grid-template-columns: minmax(0, 1fr) auto;" in styles
    assert ".brand {\n  grid-column: 2;" in styles
    assert ".topbar-menu {\n  grid-column: 1;" in styles
    assert "@media (width <= 460px)" in styles
    assert ".topbar-menu .count" in styles
    assert '.topbar-menu > [data-slot="accordion"]' in styles
    assert "position: absolute;" in styles
    assert "position: fixed;" in styles


def test_topbar_labels_and_accordion_triggers_match_the_workspace_control() -> None:
    """Keep the public-map entry point and category controls visually and verbally aligned."""
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    imagery = (ROOT / "map/frontend/src/components/ImageryControls.tsx").read_text()
    styles = read_stylesheet()

    assert 'aria-label="Open Scout workspace"' in app
    assert "Workspace" in app
    assert "Field workspace" not in app
    assert '<span className="accordion-title">Imagery</span>' in imagery
    assert "Imagery layers" not in imagery
    assert ".workspace-link {" in styles
    assert ".topbar-menu .panel-heading {" in styles
    workspace_style = styles.split(".workspace-link {", maxsplit=1)[1].split("}", maxsplit=1)[
        0
    ]
    accordion_text_style = styles.split(".topbar-menu .panel-heading {", maxsplit=1)[1].split(
        "}", maxsplit=1
    )[0]
    assert "font-size: 0.8rem;" not in workspace_style
    assert "font-weight: 500;" not in workspace_style
    assert "color: #e9f7ec;" in accordion_text_style
    assert "font-size: 0.8rem;" in accordion_text_style
    assert "font-weight: 500;" in accordion_text_style


def test_react_frontend_keeps_persistence_and_drag_stack_contracts() -> None:
    """Protect persisted selection, direct control ownership, and raster draw ordering."""
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    app_state = (ROOT / "map/frontend/src/hooks/useMapAppState.ts").read_text()
    catalog = (ROOT / "map/frontend/src/hooks/useMapCatalogData.ts").read_text()
    catalog_requests = (ROOT / "map/frontend/src/catalog/mapCatalogRequests.ts").read_text()
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    active_layer_stack = (
        ROOT / "map/frontend/src/components/ActiveLayerStack.tsx"
    ).read_text()
    boundary_controls = (ROOT / "map/frontend/src/components/BoundaryControls.tsx").read_text()
    imagery_controls = (ROOT / "map/frontend/src/components/ImageryControls.tsx").read_text()
    dataset_selection_list = (
        ROOT / "map/frontend/src/components/DatasetSelectionList.tsx"
    ).read_text()
    selection_actions = (
        ROOT / "map/frontend/src/components/FeatureSelectionActions.tsx"
    ).read_text()
    sensor_controls = (ROOT / "map/frontend/src/components/SensorControls.tsx").read_text()
    basemap = (ROOT / "map/frontend/src/mapBasemap.ts").read_text()
    catalog_sync = (ROOT / "map/frontend/src/hooks/useMapCatalogLayerSync.ts").read_text()
    runtime = (ROOT / "map/frontend/src/hooks/useMapRuntime.ts").read_text()
    state_storage = (ROOT / "map/frontend/src/uiStateStorage.ts").read_text()
    state_schema = (ROOT / "map/frontend/src/uiStateSchema.ts").read_text()
    state_snapshot = (ROOT / "map/frontend/src/uiStateSnapshot.ts").read_text()
    raster_rendering = (ROOT / "map/frontend/src/mapRasterRendering.ts").read_text()
    dataset_ordering = (ROOT / "map/frontend/src/mapDatasetOrdering.ts").read_text()
    presentation = (ROOT / "map/frontend/src/mapBoundaryPresentation.ts").read_text()
    styles = read_stylesheet()

    assert not (ROOT / "map/frontend/src/uiState.ts").exists()
    assert 'from "./hooks/useMapAppState"' in app
    assert 'from "../uiStateStorage"' in app_state
    assert 'from "./useMapCatalogData"' in app_state
    assert "loadPersistedUiState" not in app
    assert "persistUiState" not in app
    assert "useMapCatalogData" not in app
    assert "useEffect" not in app
    assert "useMemo" not in app
    assert "export function useMapAppState" in app_state
    assert app_state.count("export function") == 1
    assert "useMapCatalogData(initialUiState)" in app_state
    assert "persistUiState({" in app_state
    assert 'UI_STATE_STORAGE_KEY = "ihv-map-ui-state-v2"' in state_storage
    assert "loadPersistedUiState" in state_storage
    assert "persistUiState" in state_storage
    assert state_storage.count("export function") == 2
    assert 'from "./uiStateSchema"' in state_storage
    assert 'from "./uiStateSnapshot"' in state_storage
    assert "localStorage" in state_storage
    assert "decodeUiState" in state_schema
    assert "stringArray" in state_schema
    assert "const vegetationIndices = validatedRecord(" in state_schema
    assert "isVegetationIndex," in state_schema
    assert "knownDatasetIds" in state_schema
    assert "knownBoundaryIds" in state_schema
    assert "knownSensorIds" in state_schema
    assert "buildUiStateSnapshot" in state_snapshot
    assert "vegetationIndexByDatasetId" in state_snapshot
    assert "overlayCardPositions" in state_snapshot
    assert "basemap" in state_snapshot
    assert "localStorage" not in state_schema
    assert "localStorage" not in state_snapshot
    assert "featureStateId" not in state_storage
    assert "isVegetationIndex" not in state_storage
    assert "fetchMapCatalogSources" in catalog
    assert "Promise.allSettled" not in catalog
    assert 'credentials: "omit"' in catalog_requests
    assert "buildMapDatasets" in catalog_records
    assert "buildMapBoundaries" in catalog_records
    assert "buildMapSensors" in catalog_records
    assert "restoreEnabledFeatures" in catalog_records
    assert "restoreDatasetOrder" in catalog_records
    assert "restoreByDatasetId" in catalog_records
    assert "initialUiState.vegetationIndexByDatasetId" in catalog_records
    assert "export function restore" not in catalog_records
    assert 'from "../uiState"' not in catalog_records
    assert "}, [initialUiState]);" in catalog
    assert "reorderedDatasetItems" in dataset_ordering
    assert "FeatureSelectionActions" in imagery_controls
    assert "ActiveLayerStack" not in imagery_controls
    assert "ActiveLayerStack" in app
    assert 'cardId="activeLayers"' in app
    assert (
        "const enabledDatasetCount = datasets.filter(({ enabled }) => enabled).length;"
        in app_state
    )
    assert 'overlayExpanded("overlay:active-layers-visible", true)' in app
    assert 'aria-label="Hide active layers"' in app
    assert "Show active layers" in imagery_controls
    assert "DatasetSelectionList" in imagery_controls
    assert "ButtonGroup" not in imagery_controls
    assert "ButtonGroup" not in boundary_controls
    assert "ButtonGroup" not in sensor_controls
    assert "ButtonGroup" in selection_actions
    assert "onAll" in selection_actions
    assert "onNone" in selection_actions
    assert "onInvert" in selection_actions
    assert "draggable" in active_layer_stack
    assert "map.moveLayer(dataset.layerId, beforeLayerId)" in catalog_sync
    assert "BASEMAPS" in app
    assert "map.setStyle(basemapStyle(basemap))" in runtime
    assert "setStyleRevision((revision) => revision + 1)" in runtime
    assert 'aria-label="Choose basemap"' in app
    assert "Street" in basemap
    assert "Topo" in basemap
    assert "Satellite" in basemap
    assert (
        "const activeDatasets = datasets.filter(({ enabled }) => enabled);"
        in active_layer_stack
    )
    assert '(["Scout", "Boundaries", "Sensors"] as const)' in active_layer_stack
    assert "LayerActions" in active_layer_stack
    assert "onBulkVisibility" in active_layer_stack
    assert "{activeDatasets.map((dataset) => (" in active_layer_stack
    assert "VEGETATION_INDEX_OPTIONS" in dataset_selection_list
    assert "Toggle ${label} imagery" in dataset_selection_list
    assert "groupChecked" in dataset_selection_list
    assert "updateDatasets" in dataset_selection_list
    assert 'dataset.kind === "multispectral"' in dataset_selection_list
    assert 'className="dataset-index-select"' in dataset_selection_list
    assert 'ndre: "(b3-b4)/(b3+b4)"' in raster_rendering
    assert 'gndvi: "(b3-b2)/(b3+b2)"' in raster_rendering
    assert "boundary_aliases.json" in presentation
    assert ".dataset-index-select" in styles
    assert ".layer-group-heading" in styles
    assert ".active-layers" in styles
    assert ".dataset-order-card.is-drop-target" in styles
    assert "body.field-capture-page" in styles
    assert ".gps-coordinate-picker-map" in styles


def test_react_frontend_can_group_and_sort_the_imagery_browser() -> None:
    """Keep grouping independent from persisted map draw order and layer selection."""
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    app_state = (ROOT / "map/frontend/src/hooks/useMapAppState.ts").read_text()
    controls = (ROOT / "map/frontend/src/components/ImageryControls.tsx").read_text()
    selection_list = (
        ROOT / "map/frontend/src/components/DatasetSelectionList.tsx"
    ).read_text()
    browsing = (ROOT / "map/frontend/src/mapDatasetBrowsing.ts").read_text()
    dataset_metadata = (ROOT / "map/frontend/src/mapDatasetMetadata.ts").read_text()
    state_schema = (ROOT / "map/frontend/src/uiStateSchema.ts").read_text()
    styles = read_stylesheet()

    assert "imageryGrouping" in app
    assert "imagerySort" in app
    assert "imagerySortDirection" in app
    assert 'initialUiState.imageryGrouping || "type"' in app_state
    assert 'initialUiState.imagerySort || "date"' in app_state
    assert 'initialUiState.imagerySortDirection || "ascending"' in app_state
    assert 'aria-label="Group imagery layers"' in controls
    assert 'aria-label="Sort imagery layers"' in controls
    assert "data-sort-direction={sortDirection}" in controls
    assert "setSortDirection" in controls
    assert "DATASET_GROUPING_OPTIONS" in controls
    assert "DATASET_SORT_OPTIONS" in controls
    assert "browserDatasetGroups(datasets, grouping, sort, sortDirection)" in selection_list
    assert "updateDatasetEnabled(" in selection_list
    assert "sortedDatasets" in browsing
    assert 'direction === "descending" ? -1 : 1' in browsing
    assert "compareBrowserGroups(left, right, grouping, direction)" in browsing
    assert 'value: "none"' in browsing
    assert 'value: "type"' in browsing
    assert 'value: "block"' in browsing
    assert 'value: "date"' in browsing
    assert "datasetBlock" in dataset_metadata
    assert "datasetGrouping(value.imageryGrouping)" in state_schema
    assert "datasetSort(value.imagerySort)" in state_schema
    assert "datasetSortDirection(value.imagerySortDirection)" in state_schema
    assert ".imagery-selection-toolbar" in styles
    assert ".imagery-browse-control" in styles
    assert ".imagery-sort-control" in styles
    assert ".imagery-sort-direction" in styles


def test_react_frontend_supports_extended_indices_and_rgb_vari_rendering() -> None:
    """Protect index rendering and the legend-owned vegetation guide trigger."""
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    vegetation_scale = (
        ROOT / "map/frontend/src/hooks/useMapVegetationScaleControl.ts"
    ).read_text()
    dataset_metadata = (ROOT / "map/frontend/src/mapDatasetMetadata.ts").read_text()
    raster_rendering = (ROOT / "map/frontend/src/mapRasterRendering.ts").read_text()
    catalog_records = (ROOT / "map/frontend/src/catalog/mapCatalogRecords.ts").read_text()
    index_help = (
        ROOT / "map/frontend/src/components/VegetationIndexHelpDialog.tsx"
    ).read_text()
    selection_list = (
        ROOT / "map/frontend/src/components/DatasetSelectionList.tsx"
    ).read_text()
    active_layers = (ROOT / "map/frontend/src/components/ActiveLayerStack.tsx").read_text()
    state_schema = (ROOT / "map/frontend/src/uiStateSchema.ts").read_text()
    state_snapshot = (ROOT / "map/frontend/src/uiStateSnapshot.ts").read_text()
    styles = read_stylesheet()

    assert 'msavi: "MSAVI"' in raster_rendering
    assert 'evi: "EVI"' in raster_rendering
    assert 'ndwi: "NDWI"' in raster_rendering
    assert 'msavi: "(2*b3+1-sqrt((2*b3+1)*(2*b3+1)-8*(b3-b1)))/2"' in raster_rendering
    assert 'evi: "2.5*(b3-b1)/(b3+6*b1-7.5*b2+1)"' in raster_rendering
    assert 'ndwi: "(b2-b3)/(b2+b3)"' in raster_rendering
    assert 'const VARI_EXPRESSION = "(b2-b1)/(b2+b1-b3)"' in raster_rendering
    assert "supportsRgbVari" in dataset_metadata
    assert "RGB_RENDERING_OPTIONS" in selection_list
    assert (
        "aria-label={`RGB rendering for ${formatDatasetName(dataset.feature)}`}"
        in selection_list
    )
    assert "updateDatasetRgbRendering" in selection_list
    assert "rgbRendering" in catalog_records
    assert "initialUiState.rgbRenderingByDatasetId" in catalog_records
    assert "rgbRenderingByDatasetId" in state_schema
    assert "rgbRenderingByDatasetId" in state_snapshot
    assert 'dataset.rgbRendering === "vari"' in active_layers
    assert "VegetationIndexHelpDialog" in app
    assert 'aria-label="Open vegetation index guide"' not in app
    assert 'setAttribute("aria-label", "Open vegetation index guide")' in vegetation_scale
    assert 'aria-controls", "vegetation-index-help"' in vegetation_scale
    assert 'this.helpButton.addEventListener("click", onOpenHelp)' in vegetation_scale
    assert "map-vegetation-scale-help-trigger" in vegetation_scale
    assert "VEGETATION_INDEX_HELP_ITEMS" in raster_rendering
    assert "VARI" in raster_rendering
    assert "<dialog" in index_help
    assert "showModal" in index_help
    assert "vegetation-index-help-trigger" not in styles
    assert "map-vegetation-scale-help-trigger" in styles
    assert "vegetation-index-help-dialog" in styles
