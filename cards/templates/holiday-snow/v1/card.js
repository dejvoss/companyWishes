/** holiday-snow v1 — envelope, snow, signatures and the gift picker. */
export default {
  mount(root, data, ctx) {
    ctx.fillContent(root, data);
    ctx.giftPicker(root.querySelector("[data-gift]"), data.gift);
    ctx.reveal(root, { card: root.querySelector("[data-card]"), motif: "snow", colors: ["#ffffff"], emoji: "🎄" });
  },
  unmount() {},
};
