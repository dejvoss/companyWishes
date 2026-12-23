/** birthday-confetti v1 — envelope, confetti, team signatures. */
export default {
  mount(root, data, ctx) {
    ctx.fillContent(root, data);
    ctx.reveal(root, { card: root.querySelector("[data-card]"), motif: "confetti", emoji: "🎂" });
  },
  unmount() {},
};
