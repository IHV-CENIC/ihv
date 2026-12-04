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

function attachCameraMovement(camera, controls) {
  const canvas = controls.domElement;
  const overviewDistance = controls.getDistance();
  const movement = camera.position.clone();
  const lookOffset = movement.clone();
  const lookUp = movement.clone();
  const lookRight = movement.clone();
  const touches = new Map();
  let mouseDrag = null;
  let lastWheelTime = 0;
  let lastWheelDirection = 0;
  controls.enableZoom = false;
  controls.enableRotate = false;
  controls.touches.ONE = null;

  controls.addEventListener("start", () => {
    // OrbitControls scales pan by the orbit radius. Use the overview scale for every drag.
    const orbitDistance = controls.getDistance();
    controls.panSpeed = orbitDistance > 0 ? overviewDistance / orbitDistance : 1;
  });

  function moveForward(pixels) {
    if (!controls.enabled || !pixels || !canvas.clientHeight) return;
    // Use the overview scale so travel stays responsive at close or restored views.
    const verticalSpan =
      2 * overviewDistance * Math.tan((camera.getEffectiveFOV() * Math.PI) / 360);
    camera
      .getWorldDirection(movement)
      .multiplyScalar((pixels * verticalSpan) / canvas.clientHeight);
    camera.position.add(movement);
    controls.target.add(movement);
    controls.update();
  }

  function stopPanMomentum() {
    if (!controls.enableDamping) return;
    const position = camera.position.clone();
    const target = controls.target.clone();
    // Clear the remaining pan offset and keep the position at the start of the look gesture.
    controls.enableDamping = false;
    controls.update();
    camera.position.copy(position);
    controls.target.copy(target);
    controls.update();
    controls.enableDamping = true;
  }

  function lookAround(dx, dy) {
    if (!controls.enabled || (!dx && !dy) || !canvas.clientHeight) return;
    const radiansPerPixel = (2 * Math.PI * controls.rotateSpeed) / canvas.clientHeight;
    lookUp.copy(camera.up).normalize();
    lookOffset.subVectors(controls.target, camera.position);
    lookOffset.applyAxisAngle(lookUp, -dx * radiansPerPixel);
    lookRight.crossVectors(lookOffset, lookUp).normalize();
    const polar = lookOffset.angleTo(lookUp);
    // Keep the viewing direction clear of the poles, where the right axis is undefined.
    const nextPolar = Math.max(1e-6, Math.min(Math.PI - 1e-6, polar + dy * radiansPerPixel));
    lookOffset.applyAxisAngle(lookRight, polar - nextPolar);
    controls.target.copy(camera.position).add(lookOffset);
    controls.update();
  }

  canvas.addEventListener(
    "wheel",
    (event) => {
      if (!controls.enabled) return;
      const unit =
        event.deltaMode === WheelEvent.DOM_DELTA_LINE
          ? 16
          : event.deltaMode === WheelEvent.DOM_DELTA_PAGE
            ? canvas.clientHeight
            : 1;
      if (event.deltaY === 0) return;
      event.preventDefault();
      const pixels = -event.deltaY * unit;
      const direction = Math.sign(pixels);
      // Give the first scroll after a pause or reversal the same fine control as a slow scroll.
      const interval =
        direction === lastWheelDirection
          ? Math.min(100, Math.max(8, event.timeStamp - lastWheelTime))
          : 100;
      lastWheelTime = event.timeStamp;
      lastWheelDirection = direction;
      const pixelsPerMs = Math.abs(pixels) / interval;
      const gain = 0.6 + (2.4 * pixelsPerMs) / (6 + pixelsPerMs);
      moveForward(pixels * gain);
    },
    { passive: false },
  );

  canvas.addEventListener("pointerdown", (event) => {
    if (!controls.enabled) return;
    if (event.pointerType === "touch") {
      if (touches.size === 0) stopPanMomentum();
      touches.set(event.pointerId, { x: event.clientX, y: event.clientY });
    } else if (event.button === 1) {
      mouseDrag = { id: event.pointerId, x: event.clientX, y: event.clientY, mode: "travel" };
      event.preventDefault();
    } else if (event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
      stopPanMomentum();
      mouseDrag = { id: event.pointerId, x: event.clientX, y: event.clientY, mode: "look" };
    }
  });
  canvas.addEventListener("pointermove", (event) => {
    if (mouseDrag?.id === event.pointerId) {
      if (mouseDrag.mode === "travel") moveForward(mouseDrag.y - event.clientY);
      else lookAround(event.clientX - mouseDrag.x, event.clientY - mouseDrag.y);
      mouseDrag.x = event.clientX;
      mouseDrag.y = event.clientY;
      return;
    }
    const touch = touches.get(event.pointerId);
    if (!touch) return;
    if (touches.size === 1) {
      lookAround(event.clientX - touch.x, event.clientY - touch.y);
    } else if (touches.size === 2) {
      const [first, second] = touches.values();
      const other = touch === first ? second : first;
      const previousDistance = Math.hypot(touch.x - other.x, touch.y - other.y);
      const nextDistance = Math.hypot(event.clientX - other.x, event.clientY - other.y);
      moveForward(nextDistance - previousDistance);
    }
    touch.x = event.clientX;
    touch.y = event.clientY;
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    canvas.addEventListener(type, (event) => {
      if (touches.delete(event.pointerId) && touches.size === 1) stopPanMomentum();
      if (mouseDrag?.id === event.pointerId) mouseDrag = null;
    });
  }
}

// Camera coordinates are shared by the aligned models in one reviewer document.
export function attachReviewControls({ camera, controls, selectView, cameraFrame }) {
  const panel = document.querySelector("aside");
  if (panel.querySelector("#review-panel-toolbar")) return;
  attachCameraMovement(camera, controls);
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
