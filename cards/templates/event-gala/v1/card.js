/** event-gala v1 — Zaproszenie — gala. Content slots and the reveal come from the shared runtime. */
const ILLUSTRATION = "/t/event-gala/v1/assets/illustration.svg";

export default {
  mount(root, data, ctx) {
    ctx.fillContent(root, data);
    ctx.reveal(root, {
      card: root.querySelector("[data-card]"),
      motif: "stars",
      colors: ["#f3d98b", "#fff4d6"],
      image: ILLUSTRATION,
    });
  },
  unmount() {},
};
