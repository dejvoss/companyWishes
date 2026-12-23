/** jubilee-stars v1 — no envelope (the runtime counts the open), big years number, stars. */
export default {
  mount(root, data, ctx) {
    ctx.fillContent(root, data);
    ctx.reveal(root, { card: root.querySelector("[data-card]"), motif: "stars", colors: ["#ffd166", "#fff4d6"] });
  },
  unmount() {},
};
