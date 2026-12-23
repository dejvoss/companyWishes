/** anniversary-laurel v1 — Jubileusz — laur. Content slots and the reveal come from the shared runtime. */
const ILLUSTRATION = "/t/anniversary-laurel/v1/assets/illustration.svg";

export default {
  mount(root, data, ctx) {
    ctx.fillContent(root, data);
    ctx.giftPicker(root.querySelector("[data-gift]"), data.gift);
    ctx.reveal(root, {
      card: root.querySelector("[data-card]"),
      motif: "stars",
      colors: ["#f3d98b", "#fff4d6"],
      image: ILLUSTRATION,
    });
  },
  unmount() {},
};
