// Pluggable TTS abstraction.
// Uses browser SpeechSynthesis by default so a dedicated backend/cloud TTS
// provider can be swapped in later without changing UI components.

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

export function isTtsSupported() {
  return typeof window !== "undefined" && "speechSynthesis" in window;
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

  // Prefer higher-quality neural/natural/Google voices when available.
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
  if (!isTtsSupported()) return null;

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
  if (!isTtsSupported()) return Promise.resolve([]);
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
    // Convert raw URLs into speakable domain names (e.g., udyamregistration.gov.in)
    .replace(/https?:\/\/(?:www\.)?([^/\s)]+)(?:\/[^\s)]*)?/gi, "$1")
    // Strip markdown formatting symbols that TTS reads literally
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`([^`]*)`/g, "$1")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/__([^_]+)__/g, "$1")
    .replace(/^#{1,6}\s*/gm, "")
    .replace(/^\s*[-*•]\s+/gm, "")
    .replace(/[*_|~]/g, " ")
    // Replace line breaks with natural pauses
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
      // Split an extra-long sentence safely on commas/spaces.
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
  if (isTtsSupported()) {
    window.speechSynthesis.cancel();
  }
}

export function speakText(text, language = "en", callbacks = {}) {
  const { onStart, onEnd, onError, onWarning } = callbacks;

  if (!isTtsSupported()) {
    onWarning?.("Text-to-speech is not supported in this browser.");
    onEnd?.();
    return false;
  }

  const chunks = splitIntoSpeechChunks(text);
  if (!chunks.length) {
    onEnd?.();
    return false;
  }

  stopSpeaking();
  const playbackId = activePlaybackId;

  const beginPlayback = () => {
    if (playbackId !== activePlaybackId) return;

    const preferredLocale = SPEECH_LOCALES[language] || "en-IN";
    const matchedVoice = findBestVoice(language);
    const rate = SPEECH_RATES[language] ?? 0.96;

    if (matchedVoice) {
      onWarning?.("");
    } else if (language === "te") {
      onWarning?.(
        "No Telugu (తెలుగు) voice is installed in this browser. For clear Telugu speech, please use Chrome or Edge with a Telugu voice enabled in your device settings."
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
        // Ignore intentional cancel events triggered by stopSpeaking()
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

  // Voices often load asynchronously in Chrome/Edge; wait briefly if empty.
  if ((window.speechSynthesis.getVoices() || []).length > 0) {
    beginPlayback();
  } else {
    waitForVoices().then(beginPlayback);
  }

  return true;
}
