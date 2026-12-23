/** birthday-balloons v1 — Urodziny — balony. Content slots and the reveal come from the shared runtime. */
const ILLUSTRATION = "/t/birthday-balloons/v1/assets/illustration.svg";

export default {
  mount(root, data, ctx) {
    ctx.fillContent(root, data);
    ctx.giftPicker(root.querySelector("[data-gift]"), data.gift);
    ctx.reveal(root, { card: root.querySelector("[data-card]"), motif: "confetti", image: ILLUSTRATION });
  },
  unmount() {},
};
