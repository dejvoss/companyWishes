/** welcome-sunrise v1 — Powitanie — wschód słońca. Content slots and the reveal come from the shared runtime. */
const ILLUSTRATION = "/t/welcome-sunrise/v1/assets/illustration.svg";

export default {
  mount(root, data, ctx) {
    ctx.fillContent(root, data);
    ctx.reveal(root, { card: root.querySelector("[data-card]"), motif: "confetti", image: ILLUSTRATION });
  },
  unmount() {},
};
