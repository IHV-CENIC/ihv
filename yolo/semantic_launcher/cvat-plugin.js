// CVAT 2.73's public plugin entrypoint adds this launcher to the user menu.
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
      return {
        name: "IHV Dense SAM3 video",
        destructor: () => dispatch(actionCreators.removeUIComponent(path, semanticMenuItem)),
      };
    });
  }
  document.addEventListener("plugins.ready", register, { once: true });
  register();
})();
