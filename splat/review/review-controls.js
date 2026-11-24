const stateKey = "splat-review-controls-v1:" + location.pathname;

function readState(key = stateKey) {
  try {
    return JSON.parse(sessionStorage.getItem(key)) || {};
  } catch {
    return {};
  }
}

function validView(view) {
  const vector = (v) => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite);
  return (
    view &&
    vector(view.position) &&
    vector(view.target) &&
    vector(view.up) &&
    view.up.some((v) => v !== 0) &&
    view.position.some((v, i) => v !== view.target[i]) &&
    Number.isFinite(view.zoom) &&
    view.zoom > 0 &&
    Number.isFinite(view.fov) &&
    view.fov > 0 &&
    view.fov < 180
  );
}

// Camera coordinates are shared by the aligned models in one reviewer document.
export function attachReviewControls({ camera, controls, selectView, cameraFrame }) {
  const panel = document.querySelector("aside");
  if (panel.querySelector("#review-panel-toolbar")) return;
  const state = readState();
  const viewKey = cameraFrame ? stateKey + ":" + cameraFrame : stateKey;
  const savedView = cameraFrame ? readState(viewKey).view : state.view;
  for (const dimension of ["width", "height"]) {
    const pixels = state.dimensions?.[dimension];
    if (typeof pixels === "string" && /^\d+(?:\.\d+)?px$/.test(pixels)) {
      panel.style[dimension] = pixels;
    }
  }
  const toolbar = document.createElement("div");
  toolbar.id = "review-panel-toolbar";
  const reset = document.createElement("button");
  reset.type = "button";
  reset.id = "review-reset-position";
  reset.textContent = "reset pos.";
  reset.title = "Return to this model's overview";
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.id = "review-panel-toggle";
  toolbar.append(reset, toggle);
  panel.prepend(toolbar);
  const style = document.createElement("style");
  style.textContent = `
    #review-panel-toolbar {display:flex;justify-content:flex-end;gap:8px;margin-bottom:8px}
    aside.review-panel-collapsed {padding:4px}
    aside.review-panel-collapsed > :not(#review-panel-toolbar),
    aside.review-panel-collapsed #review-reset-position {display:none!important}
    aside.review-panel-collapsed #review-panel-toolbar {margin:0}
  `;
  document.head.append(style);

  function setCollapsed(collapsed) {
    panel.classList.toggle("review-panel-collapsed", collapsed);
    toggle.textContent = collapsed ? ">" : "<";
    toggle.setAttribute("aria-expanded", String(!collapsed));
    toggle.setAttribute("aria-label", collapsed ? "Expand controls" : "Collapse controls");
    toggle.title = collapsed ? "Expand controls" : "Collapse controls";
  }

  function save() {
    const view = {
      position: camera.position.toArray(),
      target: controls.target.toArray(),
      up: camera.up.toArray(),
      zoom: camera.zoom,
      fov: camera.fov,
    };
    try {
      sessionStorage.setItem(
        stateKey,
        JSON.stringify({
          view: cameraFrame ? readState().view : view,
          dimensions: { width: panel.style.width, height: panel.style.height },
          collapsed: panel.classList.contains("review-panel-collapsed"),
        }),
      );
      if (cameraFrame) sessionStorage.setItem(viewKey, JSON.stringify({ view }));
    } catch {
      // Navigation and panel controls still work when browser storage is unavailable.
    }
  }

  if (validView(savedView)) {
    camera.position.fromArray(savedView.position);
    camera.up.fromArray(savedView.up);
    controls.target.fromArray(savedView.target);
    camera.zoom = savedView.zoom;
    camera.fov = savedView.fov;
    camera.updateProjectionMatrix();
    controls.update();
  }
  setCollapsed(state.collapsed === true);
  reset.addEventListener("click", () => {
    // Drain pending orbit damping before applying the overview, so reset stays still.
    const damping = controls.enableDamping;
    controls.enableDamping = false;
    controls.update();
    selectView("overview");
    controls.enableDamping = damping;
    save();
  });
  toggle.addEventListener("click", () => {
    setCollapsed(!panel.classList.contains("review-panel-collapsed"));
    save();
  });
  panel.addEventListener("click", (event) => {
    if (event.target.closest("a[href]")) save();
  });
  addEventListener("pagehide", save);
}
