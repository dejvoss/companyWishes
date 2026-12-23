/** birthday-minimal v1 — Urodziny — minimalistyczna. Content slots and the reveal come from the shared runtime. */
const ILLUSTRATION = "/t/birthday-minimal/v1/assets/illustration.svg";

export default {
  mount(root, data, ctx) {
    ctx.fillContent(root, data);
    ctx.reveal(root, { card: root.querySelector("[data-card]"), motif: null, image: ILLUSTRATION });
  },
  unmount() {},
};
