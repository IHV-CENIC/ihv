// CVAT 2.84's public plugin entrypoint adds this launcher to the user menu.
(function () {
  let registered = false;
  function register() {
    if (registered || !window.cvatUI) return;
    registered = true;
    window.cvatUI.registerComponent(({ dispatch, actionCreators }) => {
      function semanticMenuItem() {
        return {
          key: "ihv_dense_sam3_video",
          label: "Dense SAM3 video",
          onClick: () => {
            window.location.href = "/dense-video/";
          },
        };
      }
      const path = "header.userMenu.items";
      dispatch(actionCreators.addUIComponent(path, semanticMenuItem, { weight: 35 }));
      function yoloMenuItem() {
        return {
          key: "ihv_yolo_models",
          label: "YOLO models",
          onClick: () => {
            window.location.href = "/dense-video/yolo/";
          },
        };
      }
      dispatch(actionCreators.addUIComponent(path, yoloMenuItem, { weight: 36 }));
      return {
        name: "IHV vineyard models",
        destructor: () => {
          dispatch(actionCreators.removeUIComponent(path, semanticMenuItem));
          dispatch(actionCreators.removeUIComponent(path, yoloMenuItem));
        },
      };
    });
  }
  document.addEventListener("plugins.ready", register, { once: true });
  register();
})();
