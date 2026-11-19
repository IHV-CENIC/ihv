import * as THREE from "three";
import { setCameraPathVisible } from "./camera-path-overlay.js?v=20261118-path-off";
import { PLYLoader } from "three/addons/loaders/PLYLoader.js";

export async function attachSeedReference(review, options = {}) {
  if (document.querySelector("#reference-view")) return;
  const label = document.createElement("label");
  label.textContent = "View ";
  const select = document.createElement("select");
  select.id = "reference-view";
  const choices = options.choices || [
    ["splat", "Trained splat"],
    ["seed", "Original SfM points"],
    ["filtered", "Height-filtered SfM points · trial"],
    ["flagged", "Flagged high points · trial"],
    ["both", "Splat + original points"],
  ];
  for (const [value, text] of choices) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = text;
    select.append(option);
  }
  label.append(select);
  document.querySelector("aside").append(label);
  setCameraPathVisible(review.scene, false);
  const points = new Map();
  const loading = new Map();
  const files = {
    seed: options.seedFile || "seed.ply",
    filtered: "filtered-seed.ply",
    flagged: "flagged-seed.ply",
  };
  select.addEventListener("change", async () => {
    if (select.value === "splat") setCameraPathVisible(review.scene, false);
    try {
      const kind = select.value === "both" ? "seed" : select.value;
      if (kind !== "splat" && !points.has(kind)) {
        if (!loading.has(kind))
          loading.set(kind, new PLYLoader().loadAsync("./" + files[kind]));
        const geometry = await loading.get(kind);
        if (!points.has(kind)) {
          const cloud = new THREE.Points(
            geometry,
            new THREE.PointsMaterial({
              size: 1.5,
              sizeAttenuation: false,
              vertexColors: true,
            }),
          );
          cloud.name = "sfm-reference-" + kind;
          cloud.visible = false;
          points.set(kind, cloud);
          review.scene.add(cloud);
        }
      }
      const active = select.value === "both" ? "seed" : select.value;
      review.splat.visible = ["splat", "both"].includes(select.value);
      for (const [key, cloud] of points) cloud.visible = key === active;
    } catch (error) {
      review.splat.visible = true;
      for (const cloud of points.values()) cloud.visible = false;
      select.value = "splat";
      setCameraPathVisible(review.scene, false);
      document.querySelector("#error").textContent =
        "Could not load point reference: " + error;
    }
  });
}
