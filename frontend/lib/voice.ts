"use client";

// The interviewer's voice (the browser's text-to-speech) and the student's microphone
// (the browser's speech-to-text). Both are built into Chrome and Edge, so they cost nothing.

// Women's voices, best first: Edge's natural voices, then Chrome's, Mac's and Windows' own.
const NICE_VOICES = [/\b(ava|aria|jenny|emma|michelle)\b.*natural/i, /\b(sonia|libby|natasha|clara)\b.*natural/i,
  /google us english/i, /samantha/i, /zira/i, /female/i];

function pickVoice(): SpeechSynthesisVoice | null {
  const english = speechSynthesis.getVoices().filter((v) => v.lang.toLowerCase().startsWith("en"));
  for (const want of NICE_VOICES) {
    const v = english.find((x) => want.test(x.name));
    if (v) return v;
  }
  return english.find((v) => v.lang === "en-US") ?? english[0] ?? null;
}

export const canSpeak = () => typeof window !== "undefined" && "speechSynthesis" in window;

/** Says `text` out loud; `done` runs once when it ends (or fails). Returns a function that stops it. */
export function speak(text: string, done: () => void): () => void {
  let finished = false;
  const finish = () => {
    if (finished) return;
    finished = true;
    clearTimeout(safety);
    done();
  };
  // Some browsers never report the end of speech, so stop waiting after a generous time.
  const safety = setTimeout(finish, 4000 + text.split(/\s+/).length * 600);
  if (!canSpeak()) {
    clearTimeout(safety);
    setTimeout(finish, 1500 + text.split(/\s+/).length * 250); // time to read the caption
    return () => {};
  }
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const voice = pickVoice();
  if (voice) u.voice = voice;
  u.lang = voice?.lang ?? "en-US";
  u.rate = 1;
  u.onend = finish;
  u.onerror = finish;
  speechSynthesis.speak(u);
  return () => {
    u.onend = u.onerror = null;
    finished = true;
    clearTimeout(safety);
    speechSynthesis.cancel();
  };
}

// Voices load a moment after the page opens.
export function warmUpVoices() {
  if (canSpeak()) speechSynthesis.getVoices();
}

// ---------- listening ----------

type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((e: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
};

function Recognizer(): (new () => Recognition) | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as Record<string, unknown>;
  return (w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null) as (new () => Recognition) | null;
}

export const canListen = () => Recognizer() !== null;

/**
 * Turns speech into text until stop() is called. `onText` gets everything said so far
 * (the last words may still change). `onProblem` gets a sentence for the student.
 */
export function listen(onText: (text: string) => void, onProblem: (message: string) => void): () => void {
  const R = Recognizer();
  if (!R) {
    onProblem("This browser can't hear you. Type your answer, or use Chrome or Edge.");
    return () => {};
  }
  let active = true;
  let saved = ""; // finished sentences from earlier sessions (the browser stops after a pause)
  let rec: Recognition;

  const begin = () => {
    rec = new R();
    rec.lang = "en-US";
    rec.continuous = true;
    rec.interimResults = true;
    let finals = "";
    rec.onresult = (e) => {
      let interim = "";
      finals = "";
      for (let i = 0; i < e.results.length; i++) {
        const r = e.results[i];
        if (r.isFinal) finals += r[0].transcript + " ";
        else interim += r[0].transcript;
      }
      onText((saved + finals + interim).replace(/\s+/g, " ").trim());
    };
    rec.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        active = false;
        onProblem("Your microphone is blocked. Allow it in the address bar, or type your answer.");
      } else if (e.error === "audio-capture") {
        active = false;
        onProblem("No microphone found. Plug one in, or type your answer.");
      } else if (e.error === "network") {
        active = false;
        onProblem("Speech-to-text needs the internet. Check your connection, or type your answer.");
      }
      // "no-speech" and "aborted" are normal: it just starts again below.
    };
    rec.onend = () => {
      saved += finals;
      if (active) setTimeout(() => active && begin(), 150);
    };
    try {
      rec.start();
    } catch {
      active = false;
      onProblem("Couldn't start the microphone. Type your answer instead.");
    }
  };
  begin();

  return () => {
    active = false;
    try {
      rec.abort();
    } catch {}
  };
}
