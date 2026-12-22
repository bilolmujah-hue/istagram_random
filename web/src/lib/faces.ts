import type { Face } from "./stage";

const TONES = ["#ffb726", "#26d0ce", "#7f9bff", "#f2f5ff"];
export const toneOf = (name: string) => TONES[(name.charCodeAt(0) + name.length) % TONES.length];
export const letterOf = (name: string) => (name.replace(/^[._]+/, "")[0] ?? "?").toUpperCase();

const images = new Map<string, Promise<HTMLImageElement | null>>();
export function loadFace(url: string | null) {
  if (!url) return Promise.resolve(null);
  let found = images.get(url);
  if (!found) {
    found = new Promise((resolve) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => resolve(null);
      image.src = url;
    });
    if (images.size > 300) images.clear();
    images.set(url, found);
  }
  return found;
}

/** Doira ichida avatar; rasm bo'lmasa ismning birinchi harfi. */
export function paintFace(g: CanvasRenderingContext2D, face: Face, image: HTMLImageElement | null, x: number, y: number, r: number) {
  g.save();
  g.beginPath();
  g.arc(x, y, r, 0, 7);
  g.fillStyle = image ? "#f7f9ff" : "#0a1240";
  g.fill();
  if (image) {
    g.clip();
    const side = Math.min(image.width, image.height);
    g.drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, x - r, y - r, r * 2, r * 2);
  } else {
    g.fillStyle = "#f7f9ff";
    g.font = `700 ${r * 1.15}px "Unbounded Variable", sans-serif`;
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.fillText(letterOf(face.username), x, y + r * 0.06);
  }
  g.restore();
}
