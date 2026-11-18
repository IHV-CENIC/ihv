import * as THREE from "three";

export function setCameraPathVisible(scene, visible) {
  const group = scene.getObjectByName("reconstruction-camera-path");
  if (group) group.visible = visible;
  const input = document.querySelector("#camera-path-visible");
  if (input) input.checked = visible;
}

export async function attachCameraPath(scene, options = {}) {
  if (scene.getObjectByName("reconstruction-camera-path")) return;
  const response = await fetch("./camera-path.json");
  if (!response.ok) throw new Error("Camera path is unavailable");
  const data = await response.json();
  const group = new THREE.Group();
  group.name = "reconstruction-camera-path";
  group.visible = false;
  const colors = [0xff60d2, 0x5cdcff, 0xffdd60];
  for (const [index, clip] of data.clips.entries()) {
    const positions = new Float32Array(clip.cameras.flatMap((camera) => camera.position));
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    group.add(
      new THREE.Line(
        geometry,
        new THREE.LineBasicMaterial({
          color: colors[index],
          depthTest: false,
          transparent: true,
          opacity: 0.9,
        }),
      ),
    );
    group.add(
      new THREE.Points(
        geometry,
        new THREE.PointsMaterial({
          color: colors[index],
          size: 2,
          sizeAttenuation: false,
          depthTest: false,
        }),
      ),
    );
  }
  scene.add(group);
  const label = document.createElement("label");
  label.style.display = "block";
  label.style.margin = "10px 0";
  const input = document.createElement("input");
  input.type = "checkbox";
  input.id = "camera-path-visible";
  input.checked = false;
  input.addEventListener("change", () => setCameraPathVisible(scene, input.checked));
  label.append(input, " " + (options.label || "Reconstruction camera path"));
  label.title =
    "Input SfM camera centers, transformed into the training coordinates. Per-view training adjustments are not included. Pink: 0006; cyan: 0007; yellow: 0008.";
  document.querySelector("aside").append(label);
  return group;
}
