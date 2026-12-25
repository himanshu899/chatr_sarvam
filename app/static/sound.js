// Speaking and listening.
import { language } from "./text.js";

const player = new Audio();
let turn = 0; // goes up when something else starts or everything should be quiet

export function quiet() {
  turn++;
  player.pause();
  window.speechSynthesis?.cancel();
}

export const voiceUrl = (text) => `/api/voice?${new URLSearchParams({ language, text })}`;

// Reads the lines one after another. Falls back to the phone's own voice, which may work without internet.
export async function say(...lines) {
  quiet();
  const mine = turn;
  for (const line of lines.filter(Boolean)) {
    if (mine !== turn) return true;
    player.src = voiceUrl(line);
    try {
      await player.play();
      await new Promise((done) => { player.onended = player.onpause = player.onerror = done; });
    } catch (error) {
      if (error.name === "AbortError") return true; // something else was started
      if (error.name === "NotAllowedError") return true; // the phone waits for a tap first
      if (!phoneVoice(line)) return false;
    }
  }
  return true;
}

function phoneVoice(text) {
  const voice = window.speechSynthesis?.getVoices().find((v) => v.lang.toLowerCase().startsWith(language));
  if (!voice) return false;
  speechSynthesis.speak(Object.assign(new SpeechSynthesisUtterance(text), { voice, lang: voice.lang }));
  return true;
}

const SPEECH = ["audio/webm", "audio/mp4", "audio/ogg"].find((type) => window.MediaRecorder?.isTypeSupported(type));
export const canListen = Boolean(SPEECH && navigator.mediaDevices);
export let stopListening = null; // ends the recording in progress, if there is one

// Speech recognition can invent a word for silence, so a silent recording is never sent.
async function isSilent(recording) {
  const context = new AudioContext();
  try {
    const sound = (await context.decodeAudioData(await recording.arrayBuffer())).getChannelData(0);
    return !sound.some((level) => Math.abs(level) > 0.02);
  } catch {
    return false; // this phone cannot check
  } finally {
    context.close();
  }
}

function record(microphone) {
  return new Promise((done) => {
    const recorder = new MediaRecorder(microphone, { mimeType: SPEECH, audioBitsPerSecond: 32000 });
    const parts = [];
    let keep = true;
    const timer = setTimeout(() => stopListening(true), 10000);
    recorder.ondataavailable = (event) => parts.push(event.data);
    recorder.onstop = () => {
      microphone.getTracks().forEach((track) => track.stop());
      done(keep ? new Blob(parts, { type: SPEECH }) : null);
    };
    stopListening = (wanted) => {
      clearTimeout(timer);
      stopListening = null;
      keep = wanted;
      recorder.stop();
    };
    recorder.start();
  });
}

// Returns what was said, "" if nothing was understood, or null if it was called off. onState: "on", "busy".
export async function listen(kind, onState) {
  stopListening?.(false);
  quiet();
  const microphone = await navigator.mediaDevices.getUserMedia({ audio: true });
  onState("on");
  const recording = await record(microphone);
  if (!recording) return null;
  onState("busy");
  if (await isSilent(recording)) return "";
  const response = await fetch(`/api/hear?${new URLSearchParams({ language, kind })}`,
    { method: "POST", headers: { "Content-Type": SPEECH }, body: recording });
  if (!response.ok) throw Object.assign(new Error("not heard"), { status: response.status });
  return (await response.json()).text;
}
