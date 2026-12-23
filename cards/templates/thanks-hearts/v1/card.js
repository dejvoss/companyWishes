/** thanks-hearts v1 — Podziękowanie — serca. Content slots and the reveal come from the shared runtime. */
const ILLUSTRATION = "/t/thanks-hearts/v1/assets/illustration.svg";

export default {
  mount(root, data, ctx) {
    ctx.fillContent(root, data);
    ctx.reveal(root, { card: root.querySelector("[data-card]"), motif: "hearts", image: ILLUSTRATION });
  },
  unmount() {},
};
