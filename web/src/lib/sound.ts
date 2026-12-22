import { useSyncExternalStore } from "react";

/** Hamma ovoz shu yerda sintez qilinadi, fayl yuklanmaydi. Har safar o'chiq holda boshlanadi. */
let ctx: AudioContext | null = null;
let out: GainNode | null = null;
let on = false;
let rumble: { gain: GainNode; filter: BiquadFilterNode; source: AudioBufferSourceNode } | null = null;
let lastPop = 0;
const listeners = new Set<() => void>();

export const useSound = () => useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, () => on);

export function toggleSound() {
  on = !on;
  if (on && !ctx) {
    ctx = new AudioContext();
    out = ctx.createGain();
    out.gain.value = 0.5;
    out.connect(ctx.destination);
  }
  if (on) void ctx!.resume();
  else { stopRumble(); void ctx?.suspend(); }
  listeners.forEach((l) => l());
  if (on) tone(660, 0.12, 0.18);
}

function tone(freq: number, length: number, volume: number, delay = 0, type: OscillatorType = "sine", slide = 1) {
  if (!on || !ctx || !out) return;
  const t = ctx.currentTime + delay;
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, t);
  osc.frequency.exponentialRampToValueAtTime(freq * slide, t + length);
  gain.gain.setValueAtTime(0.0001, t);
  gain.gain.exponentialRampToValueAtTime(volume, t + 0.012);
  gain.gain.exponentialRampToValueAtTime(0.0001, t + length);
  osc.connect(gain).connect(out);
  osc.start(t);
  osc.stop(t + length + 0.05);
}

export const sound = {
  /** Shar barabanga tushdi yoki sharlar urildi. */
  pop(strength = 1) {
    const now = performance.now();
    if (now - lastPop < 35) return;
    lastPop = now;
    tone(300 + Math.random() * 420, 0.07, 0.1 * strength, 0, "triangle", 0.55);
  },
  /** Baraban shovqini: 0 to'xtagan, 1 eng tez. */
  rumble(level: number) {
    if (!on || !ctx || !out) return;
    if (!rumble) {
      const buffer = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
      const data = buffer.getChannelData(0);
      for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
      const source = ctx.createBufferSource();
      source.buffer = buffer;
      source.loop = true;
      const filter = ctx.createBiquadFilter();
      filter.type = "lowpass";
      const gain = ctx.createGain();
      gain.gain.value = 0;
      source.connect(filter).connect(gain).connect(out);
      source.start();
      rumble = { gain, filter, source };
    }
    rumble.gain.gain.setTargetAtTime(level * 0.35, ctx.currentTime, 0.25);
    rumble.filter.frequency.setTargetAtTime(160 + level * 700, ctx.currentTime, 0.25);
  },
  slide: () => tone(240, 1.1, 0.16, 0, "sine", 3.2),
  win() {
    [523, 659, 784, 1047].forEach((f, i) => tone(f, 0.9, 0.2, i * 0.09, "triangle"));
    [262, 392].forEach((f) => tone(f, 1.6, 0.14, 0.3));
  },
};
export function stopRumble() {
  if (rumble && ctx) {
    rumble.gain.gain.setTargetAtTime(0, ctx.currentTime, 0.12);
    rumble.source.stop(ctx.currentTime + 0.8);
  }
  rumble = null;
}
