// Pluggable TTS abstraction.
// Primary: server-side neural TTS (/api/assistant/speak/ via edge-tts) which delivers
// human-like Telugu (te-IN-ShrutiNeural), Hindi (hi-IN-SwaraNeural), and Indian English
// (en-IN-NeerjaNeural) audio on every browser and OS (no local voice install required).
// Fallback: browser SpeechSynthesis if the neural endpoint is temporarily unreachable.

import api from "./api";

export const SPEECH_LOCALES = {
  en: "en-IN",
  hi: "hi-IN",
  te: "te-IN",
};

const LANGUAGE_LABELS = {
  en: "English",
  hi: "Hindi",
  te: "Telugu",
};

const SPEECH_RATES = {
  en: 0.98,
  hi: 0.96,
  te: 0.93,
};

const MAX_CHUNK_LENGTH = 200;

let activePlaybackId = 0;
let activeAudio = null;
let activeAudioUrl = null;
let activeAbortController = null;

function isBrowserSpeechSupported() {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export function isTtsSupported() {
  return typeof window !== "undefined" && (typeof Audio !== "undefined" || isBrowserSpeechSupported());
}

function cleanupAudio() {
  if (activeAbortController) {
    try {
      activeAbortController.abort();
    } catch {
      // Ignore abort errors
    }
    activeAbortController = null;
  }

  if (activeAudio) {
    try {
      activeAudio.onplay = null;
      activeAudio.onended = null;
      activeAudio.onerror = null;
      activeAudio.pause();
      activeAudio.src = "";
    } catch {
      // Ignore audio teardown errors
    }
    activeAudio = null;
  }

  if (activeAudioUrl) {
    try {
      URL.revokeObjectURL(activeAudioUrl);
    } catch {
      // Ignore URL revoke errors
    }
    activeAudioUrl = null;
  }
}

function scoreVoice(voice, preferredLocale, baseLang) {
  const lang = (voice.lang || "").toLowerCase();
  const name = (voice.name || "").toLowerCase();

  let score = 0;
  if (lang === preferredLocale) {
    score += 100;
  } else if (lang.startsWith(`${baseLang}-`) || lang === baseLang) {
    score += 60;
  } else {
    return 0;
  }

  if (name.includes("natural") || name.includes("neural") || name.includes("online")) {
    score += 30;
  }
  if (name.includes("google")) {
    score += 25;
  }
  if (name.includes("shruti") || name.includes("mohan") || name.includes("తెలుగు")) {
    score += 15;
  }
  if (!voice.localService) {
    score += 5;
  }

  return score;
}

export function findBestVoice(langCode) {
  if (!isBrowserSpeechSupported()) return null;

  const voices = window.speechSynthesis.getVoices() || [];
  if (!voices.length) return null;

  const preferredLocale = (SPEECH_LOCALES[langCode] || "en-IN").toLowerCase();
  const baseLang = (langCode || "en").toLowerCase();

  let bestVoice = null;
  let bestScore = 0;

  for (const voice of voices) {
    const score = scoreVoice(voice, preferredLocale, baseLang);
    if (score > bestScore) {
      bestScore = score;
      bestVoice = voice;
    }
  }

  return bestVoice;
}

function waitForVoices(timeoutMs = 600) {
  if (!isBrowserSpeechSupported()) return Promise.resolve([]);
  const existing = window.speechSynthesis.getVoices() || [];
  if (existing.length > 0) return Promise.resolve(existing);

  return new Promise((resolve) => {
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      window.speechSynthesis.removeEventListener?.("voiceschanged", onChanged);
      resolve(window.speechSynthesis.getVoices() || []);
    };
    const onChanged = () => finish();
    window.speechSynthesis.addEventListener?.("voiceschanged", onChanged);
    setTimeout(finish, timeoutMs);
  });
}

export function prepareTextForSpeech(text) {
  return String(text || "")
    .replace(/https?:\/\/(?:www\.)?([^/\s)]+)(?:\/[^\s)]*)?/gi, "$1")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`([^`]*)`/g, "$1")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/__([^_]+)__/g, "$1")
    .replace(/^#{1,6}\s*/gm, "")
    .replace(/^\s*[-*•]\s+/gm, "")
    .replace(/[*_|~]/g, " ")
    .replace(/\n+/g, ". ")
    .replace(/\s+/g, " ")
    .replace(/\.\s*\./g, ".")
    .trim();
}

export function splitIntoSpeechChunks(text, maxLength = MAX_CHUNK_LENGTH) {
  const cleaned = prepareTextForSpeech(text);
  if (!cleaned) return [];
  if (cleaned.length <= maxLength) return [cleaned];

  const sentences = cleaned.match(/[^.!?।]+[.!?।]*/g) || [cleaned];
  const chunks = [];
  let current = "";

  for (const rawSentence of sentences) {
    const sentence = rawSentence.trim();
    if (!sentence) continue;

    if (current && current.length + 1 + sentence.length > maxLength) {
      chunks.push(current);
      current = sentence;
    } else if (!current && sentence.length > maxLength) {
      const parts = sentence.split(/(?<=,)\s+|\s+/);
      for (const part of parts) {
        if (!part) continue;
        if (current && current.length + 1 + part.length > maxLength) {
          chunks.push(current);
          current = part;
        } else {
          current = current ? `${current} ${part}` : part;
        }
      }
    } else {
      current = current ? `${current} ${sentence}` : sentence;
    }
  }

  if (current) chunks.push(current);
  return chunks;
}

export function stopSpeaking() {
  activePlaybackId += 1;
  cleanupAudio();
  if (isBrowserSpeechSupported()) {
    window.speechSynthesis.cancel();
  }
}

function speakWithBrowserFallback(text, language, playbackId, callbacks = {}) {
  const { onStart, onEnd, onError, onWarning } = callbacks;

  if (!isBrowserSpeechSupported()) {
    onWarning?.("Voice playback is temporarily unavailable. Please try again.");
    onEnd?.();
    return;
  }

  const chunks = splitIntoSpeechChunks(text);
  if (!chunks.length) {
    onEnd?.();
    return;
  }

  const beginFallback = () => {
    if (playbackId !== activePlaybackId) return;

    const preferredLocale = SPEECH_LOCALES[language] || "en-IN";
    const matchedVoice = findBestVoice(language);
    const rate = SPEECH_RATES[language] ?? 0.96;

    if (matchedVoice) {
      onWarning?.("");
    } else if (language === "te") {
      onWarning?.(
        "Cloud Telugu voice is temporarily unavailable and no Telugu voice is installed in this browser."
      );
    } else if (language !== "en") {
      onWarning?.(
        `No ${LANGUAGE_LABELS[language] || language} voice is installed in this browser. Using a fallback voice.`
      );
    } else {
      onWarning?.("");
    }

    let index = 0;
    let started = false;
    let finished = false;

    const finishOnce = (cb) => {
      if (finished) return;
      finished = true;
      cb?.();
    };

    const speakNextChunk = () => {
      if (playbackId !== activePlaybackId || finished) return;
      if (index >= chunks.length) {
        finishOnce(onEnd);
        return;
      }

      const utterance = new SpeechSynthesisUtterance(chunks[index]);
      index += 1;

      if (matchedVoice) {
        utterance.voice = matchedVoice;
        utterance.lang = matchedVoice.lang;
      } else {
        utterance.lang = preferredLocale;
      }

      utterance.rate = rate;
      utterance.pitch = 1;

      utterance.onstart = () => {
        if (!started && playbackId === activePlaybackId) {
          started = true;
          onStart?.();
        }
      };

      utterance.onend = () => {
        if (playbackId !== activePlaybackId) return;
        speakNextChunk();
      };

      utterance.onerror = (event) => {
        if (playbackId !== activePlaybackId) return;
        if (event?.error === "canceled" || event?.error === "interrupted") {
          finishOnce(onEnd);
          return;
        }
        finishOnce(() => onError?.(event));
      };

      try {
        window.speechSynthesis.speak(utterance);
      } catch (err) {
        finishOnce(() => onError?.(err));
      }
    };

    speakNextChunk();
  };

  if ((window.speechSynthesis.getVoices() || []).length > 0) {
    beginFallback();
  } else {
    waitForVoices().then(beginFallback);
  }
}

export function speakText(text, language = "auto", callbacks = {}) {
  const { onStart, onEnd, onError, onWarning } = callbacks;

  const cleanText = prepareTextForSpeech(text);
  if (!cleanText) {
    onEnd?.();
    return false;
  }

  stopSpeaking();
  const playbackId = activePlaybackId;
  const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
  activeAbortController = controller;

  onWarning?.("");

  const playNeuralAudio = async () => {
    try {
      const response = await api.post(
        "assistant/speak/",
        {
          text: String(text || "").trim(),
          language: language || "auto",
        },
        {
          responseType: "blob",
          signal: controller?.signal,
        }
      );

      if (playbackId !== activePlaybackId) return;
      activeAbortController = null;

      const blob = response.data;
      if (!blob || blob.size === 0 || typeof Audio === "undefined") {
        throw new Error("Empty neural TTS audio response.");
      }

      const objectUrl = URL.createObjectURL(blob);
      activeAudioUrl = objectUrl;
      const audio = new Audio(objectUrl);
      activeAudio = audio;

      let finished = false;
      const finishOnce = (cb) => {
        if (finished) return;
        finished = true;
        if (playbackId === activePlaybackId) {
          cleanupAudio();
        }
        cb?.();
      };

      audio.onplay = () => {
        if (playbackId === activePlaybackId) {
          onWarning?.("");
          onStart?.();
        }
      };

      audio.onended = () => {
        finishOnce(onEnd);
      };

      audio.onerror = () => {
        if (playbackId !== activePlaybackId) return;
        cleanupAudio();
        speakWithBrowserFallback(text, language === "auto" ? "en" : language, playbackId, {
          onStart,
          onEnd,
          onError,
          onWarning,
        });
      };

      await audio.play();
    } catch (err) {
      if (playbackId !== activePlaybackId) return;
      if (err?.code === "ERR_CANCELED" || err?.name === "AbortError" || err?.name === "CanceledError") {
        return;
      }
      cleanupAudio();
      speakWithBrowserFallback(text, language === "auto" ? "en" : language, playbackId, {
        onStart,
        onEnd,
        onError,
        onWarning,
      });
    }
  };

  if (typeof Audio !== "undefined") {
    playNeuralAudio();
    return true;
  }

  speakWithBrowserFallback(text, language === "auto" ? "en" : language, playbackId, {
    onStart,
    onEnd,
    onError,
    onWarning,
  });
  return true;
}
