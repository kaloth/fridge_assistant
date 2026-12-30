/* Food emoji from 2019 and later are missing on older devices (a Fire tablet
 * runs an Android from before that), which then show an empty box. This finds
 * the ones the device can't draw and borrows just those from a small font. */

const NEWER = "🧄🧅🧇🧆🧈🦪🧃🧉🧊🫐🫒🫑🫓🫔🫕🫖🧋🫘🫗🫙🫚🫛";
const URL_FONT = "/fridge_assistant_static/fonts/emoji-food.woff2";

/* A real emoji has colour in it; the box for a missing one is plain black. */
function missingEmoji() {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 24;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return [];
  ctx.font = "18px sans-serif";
  ctx.textBaseline = "top";
  return [...NEWER].filter((ch) => {
    ctx.clearRect(0, 0, 24, 24);
    ctx.fillText(ch, 1, 2);
    const px = ctx.getImageData(0, 0, 24, 24).data;
    let shown = false;
    for (let i = 0; i < px.length; i += 4) {
      if (!px[i + 3]) continue;
      shown = true;
      if (Math.max(px[i], px[i + 1], px[i + 2]) > 24) return false;
    }
    // Nothing drawn at all means the canvas is being blocked, not the emoji.
    return shown;
  });
}

export function fillMissingEmoji() {
  // Only Chrome's engine (Android, Fire, most desktops) reads this font type.
  if (!/Chrome\//.test(navigator.userAgent) || document.getElementById("fa-doc-emoji")) return;
  let missing = [];
  try { missing = missingEmoji(); } catch (_) { /* no canvas: leave it */ }
  if (!missing.length) return;
  const st = document.createElement("style");
  st.id = "fa-doc-emoji";
  st.textContent = `@font-face{font-family:"FA Emoji";src:url("${URL_FONT}") format("woff2");` +
    `unicode-range:${missing.map((c) => `U+${c.codePointAt(0).toString(16)}`).join(",")};}`;
  document.head.appendChild(st);
}
