import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertCircle,
  ExternalLink,
  Globe,
  Loader2,
  Mic,
  Plus,
  Send,
  Square,
  Volume2,
  VolumeX,
} from "lucide-react";

import api from "../services/api";
import { isTtsSupported, speakText, stopSpeaking as cancelTts } from "../services/tts";
import "./VoiceAssistant.css";

const MAX_RECORDING_MS = 60000;
const SUPPORTED_LANG_CODES = new Set(["en", "hi", "te"]);

const LANGUAGE_BADGE_LABELS = {
  auto: "Auto-detect",
  en: "English",
  hi: "Hindi",
  te: "Telugu",
};

const STATUS_LABELS = {
  ready: "Ready",
  recording: "Recording",
  transcribing: "Transcribing",
  thinking: "Thinking",
  speaking: "Speaking",
  error: "Error",
};

const STARTER_PROMPTS = [
  "What registrations do I need to start a food business in India?",
  "What are the latest MSME schemes and subsidies available in 2026?",
  "Am I eligible for Udyam and GST registration?",
];

function getPreferredMimeType() {
  if (typeof MediaRecorder === "undefined") {
    return "";
  }
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/mp4",
    "audio/ogg;codecs=opus",
  ];
  return candidates.find((type) => MediaRecorder.isTypeSupported(type)) || "";
}

function getExtensionForMimeType(mimeType) {
  if (!mimeType) return "webm";
  if (mimeType.includes("mp4")) return "mp4";
  if (mimeType.includes("ogg")) return "ogg";
  return "webm";
}

function formatDuration(seconds) {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function formatTimestamp(isoString) {
  if (!isoString) return "";
  try {
    return new Date(isoString).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

const URL_REGEX = /(https?:\/\/[^\s<>"']+)/g;

function renderMessageContent(text) {
  if (!text) return null;
  const parts = String(text).split(URL_REGEX);
  return parts.map((part, index) => {
    if (part.startsWith("http://") || part.startsWith("https://")) {
      const match = part.match(/^(https?:\/\/[^\s<>"']*?)([.,;:!?)]*)$/);
      const cleanUrl = match ? match[1] : part;
      const trailing = match ? match[2] : "";
      return (
        <span key={`url-${index}`}>
          <a
            href={cleanUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="voice-inline-link"
          >
            {cleanUrl}
          </a>
          {trailing}
        </span>
      );
    }
    return <span key={`txt-${index}`}>{part}</span>;
  });
}

export default function VoiceAssistant({ initialConversationId = null, onConversationChange }) {
  const navigate = useNavigate();

  const [conversationId, setConversationId] = useState(initialConversationId);
  const [messages, setMessages] = useState([]);
  const [suggestedActions, setSuggestedActions] = useState([]);
  const [language, setLanguage] = useState("auto");
  const [detectedLanguage, setDetectedLanguage] = useState("");
  const [status, setStatus] = useState("ready");
  const [errorMessage, setErrorMessage] = useState("");
  const [ttsNotice, setTtsNotice] = useState("");
  const [textInput, setTextInput] = useState("");
  const [inputSource, setInputSource] = useState("text");
  const [autoSpeak, setAutoSpeak] = useState(true);
  const [isRecording, setIsRecording] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [speakingMessageId, setSpeakingMessageId] = useState(null);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [audioLevel, setAudioLevel] = useState(0);

  const mediaStreamRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);
  const audioContextRef = useRef(null);
  const analyserRef = useRef(null);
  const meterTimerRef = useRef(null);
  const durationTimerRef = useRef(null);
  const maxRecordTimerRef = useRef(null);
  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);
  const isMountedRef = useRef(true);
  const languageRef = useRef(language);

  useEffect(() => {
    languageRef.current = language;
  }, [language]);

  const stopRecordingResources = useCallback(() => {
    if (meterTimerRef.current) {
      clearInterval(meterTimerRef.current);
      meterTimerRef.current = null;
    }
    if (durationTimerRef.current) {
      clearInterval(durationTimerRef.current);
      durationTimerRef.current = null;
    }
    if (maxRecordTimerRef.current) {
      clearTimeout(maxRecordTimerRef.current);
      maxRecordTimerRef.current = null;
    }
    if (audioContextRef.current) {
      audioContextRef.current.close().catch(() => {});
      audioContextRef.current = null;
    }
    analyserRef.current = null;
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      mediaStreamRef.current = null;
    }
    mediaRecorderRef.current = null;
    setAudioLevel(0);
    setRecordingSeconds(0);
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      cancelTts();
      stopRecordingResources();
    };
  }, [stopRecordingResources]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isSending]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 128)}px`;
  }, [textInput]);

  useEffect(() => {
    let active = true;
    if (!initialConversationId) {
      return () => {
        active = false;
      };
    }

    api
      .get(`assistant/conversations/${initialConversationId}/`)
      .then((res) => {
        if (!active || !isMountedRef.current) return;
        setConversationId(res.data.id);
        setMessages(res.data.messages || []);
      })
      .catch(() => {
        if (!active || !isMountedRef.current) return;
        setErrorMessage("Could not load the selected conversation.");
      });

    return () => {
      active = false;
    };
  }, [initialConversationId]);

  const handleStopSpeaking = useCallback(() => {
    cancelTts();
    setIsSpeaking(false);
    setSpeakingMessageId(null);
    setStatus((prev) => (prev === "speaking" ? "ready" : prev));
  }, []);

  const speakAssistantReply = useCallback(
    (text, replyLanguage, messageId = null) => {
      if (!text || !isTtsSupported()) return;

      cancelTts();
      const targetLang = SUPPORTED_LANG_CODES.has(replyLanguage)
        ? replyLanguage
        : languageRef.current;

      speakText(text, targetLang, {
        onStart: () => {
          if (!isMountedRef.current) return;
          setIsSpeaking(true);
          setSpeakingMessageId(messageId);
          setStatus("speaking");
        },
        onEnd: () => {
          if (!isMountedRef.current) return;
          setIsSpeaking(false);
          setSpeakingMessageId(null);
          setStatus((prev) => (prev === "speaking" ? "ready" : prev));
        },
        onError: () => {
          if (!isMountedRef.current) return;
          setIsSpeaking(false);
          setSpeakingMessageId(null);
          setStatus((prev) => (prev === "speaking" ? "ready" : prev));
        },
        onWarning: (warningText) => {
          if (!isMountedRef.current) return;
          setTtsNotice(warningText || "");
        },
      });
    },
    []
  );

  const transcribeRecordedBlob = useCallback(async (blob, mimeType) => {
    if (!blob || blob.size < 400) {
      setErrorMessage("Recording was too short or empty. Please try speaking again.");
      setStatus("ready");
      return;
    }

    setIsTranscribing(true);
    setStatus("transcribing");
    setErrorMessage("");

    try {
      const formData = new FormData();
      const ext = getExtensionForMimeType(mimeType);
      formData.append("audio", blob, `recording.${ext}`);
      formData.append("language", languageRef.current || "auto");

      const response = await api.post("assistant/transcribe/", formData);
      if (!isMountedRef.current) return;

      const recognizedText = (response.data?.text || "").trim();
      const respLang = response.data?.language;
      if (SUPPORTED_LANG_CODES.has(respLang)) {
        setDetectedLanguage(respLang);
      }

      if (!recognizedText) {
        setErrorMessage("No speech was detected in the recording. Please try again.");
        setStatus("ready");
        return;
      }

      setTextInput((prev) => {
        const existing = prev.trim();
        return existing ? `${existing} ${recognizedText}` : recognizedText;
      });
      setInputSource("voice");
      setStatus("ready");

      setTimeout(() => {
        textareaRef.current?.focus();
      }, 50);
    } catch (err) {
      if (!isMountedRef.current) return;
      const detail =
        err.response?.data?.detail ||
        "Could not transcribe audio right now. Please type your message or try again.";
      setErrorMessage(detail);
      setStatus("error");
    } finally {
      if (isMountedRef.current) {
        setIsTranscribing(false);
      }
    }
  }, []);

  const stopVoiceRecording = useCallback(() => {
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      try {
        recorder.stop();
      } catch {
        stopRecordingResources();
      }
    } else {
      stopRecordingResources();
    }
    setIsRecording(false);
  }, [stopRecordingResources]);

  const startVoiceRecording = useCallback(async () => {
    if (isRecording || isTranscribing || isSending) return;

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setErrorMessage("Audio recording is not supported in this browser.");
      setStatus("error");
      return;
    }

    handleStopSpeaking();
    setErrorMessage("");
    setTtsNotice("");

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });

      if (!isMountedRef.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }

      mediaStreamRef.current = stream;
      audioChunksRef.current = [];

      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) {
        const audioCtx = new AudioCtx();
        const sourceNode = audioCtx.createMediaStreamSource(stream);
        const analyser = audioCtx.createAnalyser();
        analyser.fftSize = 1024;
        sourceNode.connect(analyser);
        audioContextRef.current = audioCtx;
        analyserRef.current = analyser;

        const dataArray = new Uint8Array(analyser.fftSize);
        meterTimerRef.current = setInterval(() => {
          if (!analyserRef.current || !isMountedRef.current) return;
          analyserRef.current.getByteTimeDomainData(dataArray);
          let sum = 0;
          for (let i = 0; i < dataArray.length; i += 1) {
            const sample = (dataArray[i] - 128) / 128;
            sum += sample * sample;
          }
          const rms = Math.sqrt(sum / dataArray.length);
          setAudioLevel(Math.min(100, Math.round(rms * 420)));
        }, 90);
      }

      const mimeType = getPreferredMimeType();
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);
      const effectiveMimeType = recorder.mimeType || mimeType || "audio/webm";

      recorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      recorder.onstop = () => {
        const blob = new Blob(audioChunksRef.current, { type: effectiveMimeType });
        audioChunksRef.current = [];
        stopRecordingResources();
        if (isMountedRef.current) {
          setIsRecording(false);
          transcribeRecordedBlob(blob, effectiveMimeType);
        }
      };

      recorder.onerror = () => {
        stopRecordingResources();
        if (isMountedRef.current) {
          setIsRecording(false);
          setErrorMessage("Microphone recording failed. Please try again.");
          setStatus("error");
        }
      };

      mediaRecorderRef.current = recorder;
      recorder.start(250);
      setIsRecording(true);
      setRecordingSeconds(0);
      setStatus("recording");

      durationTimerRef.current = setInterval(() => {
        if (!isMountedRef.current) return;
        setRecordingSeconds((prev) => prev + 1);
      }, 1000);

      maxRecordTimerRef.current = setTimeout(() => {
        stopVoiceRecording();
      }, MAX_RECORDING_MS);
    } catch (err) {
      stopRecordingResources();
      if (!isMountedRef.current) return;
      if (err?.name === "NotAllowedError" || err?.name === "PermissionDeniedError") {
        setErrorMessage(
          "Microphone permission was denied. Please allow microphone access in your browser settings."
        );
      } else if (err?.name === "NotFoundError") {
        setErrorMessage("No microphone was found on this device.");
      } else {
        setErrorMessage("Unable to access microphone. Please check your device settings.");
      }
      setStatus("error");
    }
  }, [
    handleStopSpeaking,
    isRecording,
    isSending,
    isTranscribing,
    stopRecordingResources,
    stopVoiceRecording,
    transcribeRecordedBlob,
  ]);

  const sendMessageText = useCallback(
    async (rawText, overrideSource = null) => {
      const trimmed = (rawText || "").trim();
      if (!trimmed || isSending || isTranscribing || isRecording) return;

      handleStopSpeaking();
      setErrorMessage("");
      setTtsNotice("");

      const messageSource = overrideSource || inputSource || "text";
      const tempId = `temp-${Date.now()}`;
      const optimisticUserMsg = {
        id: tempId,
        role: "user",
        content: trimmed,
        source: messageSource,
        language,
        sources: [],
        web_search_used: false,
        created_at: new Date().toISOString(),
      };

      setMessages((prev) => [...prev, optimisticUserMsg]);
      setTextInput("");
      setInputSource("text");
      setIsSending(true);
      setStatus("thinking");

      try {
        const response = await api.post("assistant/chat/", {
          message: trimmed,
          language,
          source: messageSource,
          conversation_id: conversationId,
        });

        if (!isMountedRef.current) return;

        const data = response.data || {};
        const nextConversationId = data.conversation_id;
        if (nextConversationId && nextConversationId !== conversationId) {
          setConversationId(nextConversationId);
          onConversationChange?.(nextConversationId);
        }

        const respLang = data.language;
        if (SUPPORTED_LANG_CODES.has(respLang)) {
          setDetectedLanguage(respLang);
        }

        const savedUserMsg = data.user_message || optimisticUserMsg;
        const savedAssistantMsg = data.assistant_message || {
          id: `assistant-${Date.now()}`,
          role: "assistant",
          content: data.answer || data.message || "",
          source: messageSource,
          language: respLang || language,
          sources: data.sources || [],
          web_search_used: Boolean(data.web_search_used),
          created_at: new Date().toISOString(),
        };

        setMessages((prev) => [
          ...prev.filter((m) => m.id !== tempId),
          savedUserMsg,
          savedAssistantMsg,
        ]);

        const actions = data.advisor_meta?.suggested_actions || [];
        setSuggestedActions(Array.isArray(actions) ? actions : []);

        if (autoSpeak && isTtsSupported() && savedAssistantMsg.content) {
          speakAssistantReply(
            savedAssistantMsg.content,
            savedAssistantMsg.language || respLang,
            savedAssistantMsg.id
          );
        } else {
          setStatus("ready");
        }
      } catch (err) {
        if (!isMountedRef.current) return;
        setMessages((prev) => prev.filter((m) => m.id !== tempId));
        setTextInput(trimmed);
        const detail =
          err.response?.data?.detail ||
          "Could not get a response right now. Please try again.";
        setErrorMessage(detail);
        setStatus("error");
      } finally {
        if (isMountedRef.current) {
          setIsSending(false);
        }
      }
    },
    [
      autoSpeak,
      conversationId,
      handleStopSpeaking,
      inputSource,
      isRecording,
      isSending,
      isTranscribing,
      language,
      onConversationChange,
      speakAssistantReply,
    ]
  );

  const handleFormSubmit = (event) => {
    event.preventDefault();
    sendMessageText(textInput);
  };

  const handleTextareaKeyDown = (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessageText(textInput);
    }
  };

  const handleNewConversation = () => {
    handleStopSpeaking();
    if (isRecording) {
      stopVoiceRecording();
    }
    setConversationId(null);
    setMessages([]);
    setSuggestedActions([]);
    setDetectedLanguage("");
    setErrorMessage("");
    setTtsNotice("");
    setTextInput("");
    setInputSource("text");
    setStatus("ready");
    onConversationChange?.(null);
  };

  const handleToggleMic = () => {
    if (isRecording) {
      stopVoiceRecording();
    } else {
      startVoiceRecording();
    }
  };

  const activeLangCode = SUPPORTED_LANG_CODES.has(detectedLanguage)
    ? detectedLanguage
    : language;

  return (
    <section className="voice-assistant" aria-label="Vyapaar Sahayak AI Business Advisor">
      <div className="voice-header">
        <div>
          <span className="voice-kicker">AI Business Advisor</span>
          <h2>Vyapaar Sahayak</h2>
        </div>

        <div className="voice-header-badges">
          <span className={`voice-status status-${status}`}>
            <span className="voice-status-dot" />
            {STATUS_LABELS[status] || "Ready"}
          </span>
          <span className="voice-lang-pill">
            {LANGUAGE_BADGE_LABELS[activeLangCode] || "Auto-detect"}
          </span>
        </div>
      </div>

      <div className="voice-toolbar">
        <div className="voice-toolbar-left">
          <label className="voice-language-picker">
            <span>Language</span>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              disabled={isRecording || isTranscribing}
            >
              <option value="auto">Auto (EN / HI / TE)</option>
              <option value="en">English</option>
              <option value="hi">Hindi (हिन्दी)</option>
              <option value="te">Telugu (తెలుగు)</option>
            </select>
          </label>

          {isTtsSupported() && (
            <button
              type="button"
              className={`voice-toggle-btn ${autoSpeak ? "active" : ""}`}
              onClick={() => {
                if (autoSpeak && isSpeaking) {
                  handleStopSpeaking();
                }
                setAutoSpeak((prev) => !prev);
              }}
              title={autoSpeak ? "Disable automatic voice replies" : "Enable automatic voice replies"}
            >
              {autoSpeak ? <Volume2 size={15} /> : <VolumeX size={15} />}
              <span>{autoSpeak ? "Voice Replies On" : "Voice Replies Off"}</span>
            </button>
          )}

          {isSpeaking && (
            <button
              type="button"
              className="voice-stop-speak-btn"
              onClick={handleStopSpeaking}
            >
              <Square size={14} />
              <span>Stop Speaking</span>
            </button>
          )}
        </div>

        <button
          type="button"
          className="voice-new-chat-btn"
          onClick={handleNewConversation}
          disabled={isSending || isTranscribing}
        >
          <Plus size={15} />
          <span>New Chat</span>
        </button>
      </div>

      {errorMessage && (
        <div className="voice-banner error" role="alert">
          <AlertCircle size={16} />
          <span>{errorMessage}</span>
        </div>
      )}

      {ttsNotice && (
        <div className="voice-banner info">
          <Volume2 size={16} />
          <span>{ttsNotice}</span>
        </div>
      )}

      <div className="voice-chat-messages">
        {messages.length === 0 && !isSending ? (
          <div className="voice-empty">
            <div className="voice-mic-circle">
              <Mic size={26} />
            </div>
            <h3>Ask your business or government registration question</h3>
            <p>
              Type below or tap the microphone to speak in English, Hindi, or Telugu. Your
              speech will appear in the input box so you can review or edit before sending.
            </p>
            <div className="voice-starter-list">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="voice-starter-chip"
                  onClick={() => sendMessageText(prompt, "text")}
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => {
            const isAssistant = msg.role === "assistant";
            const isThisSpeaking = isSpeaking && speakingMessageId === msg.id;
            const sources = Array.isArray(msg.sources) ? msg.sources : [];

            return (
              <div key={msg.id} className={`voice-message ${msg.role}`}>
                <div className="voice-message-meta">
                  <strong>{isAssistant ? "Vyapaar Sahayak" : "You"}</strong>
                  <span className="voice-message-meta-right">
                    {msg.source === "voice" && (
                      <span className="voice-source-tag">Voice</span>
                    )}
                    {isAssistant && msg.web_search_used && (
                      <span className="voice-web-tag">
                        <Globe size={11} /> Live Web Search
                      </span>
                    )}
                    {msg.created_at && <span>{formatTimestamp(msg.created_at)}</span>}
                  </span>
                </div>

                <p>{renderMessageContent(msg.content)}</p>

                {isAssistant && sources.length > 0 && (
                  <div className="voice-sources-section">
                    <div className="voice-sources-header">
                      <Globe size={13} />
                      <span>
                        {msg.web_search_used
                          ? "Live Web Search Sources"
                          : "Official Registration & Permission Links"}
                      </span>
                    </div>
                    <div className="voice-sources-list">
                      {sources.map((src, idx) => (
                        <a
                          key={`${src.url}-${idx}`}
                          href={src.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="voice-source-card"
                        >
                          <div className="voice-source-card-top">
                            <span className="voice-source-title">
                              {src.title || src.domain || src.url}
                            </span>
                            <ExternalLink size={12} className="voice-source-ext" />
                          </div>
                          <div className="voice-source-meta">
                            {src.is_official && (
                              <span className="voice-source-badge official">
                                Official Gov Source
                              </span>
                            )}
                            {src.domain && (
                              <span className="voice-source-domain">{src.domain}</span>
                            )}
                            {src.published_date && (
                              <span className="voice-source-date">{src.published_date}</span>
                            )}
                          </div>
                          {src.snippet && (
                            <p className="voice-source-snippet">{src.snippet}</p>
                          )}
                        </a>
                      ))}
                    </div>
                  </div>
                )}

                {isAssistant && isTtsSupported() && (
                  <div className="voice-message-actions">
                    <button
                      type="button"
                      className="voice-replay-button"
                      onClick={() =>
                        isThisSpeaking
                          ? handleStopSpeaking()
                          : speakAssistantReply(msg.content, msg.language, msg.id)
                      }
                    >
                      {isThisSpeaking ? <Square size={12} /> : <Volume2 size={13} />}
                      <span>{isThisSpeaking ? "Stop" : "Listen"}</span>
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}

        {isSending && (
          <div className="voice-message assistant voice-loading-bubble">
            <div className="voice-message-meta">
              <strong>Vyapaar Sahayak</strong>
              <span className="voice-message-meta-right">
                <Globe size={11} /> Checking knowledge &amp; live sources
              </span>
            </div>
            <div className="voice-thinking-row">
              <Loader2 size={16} className="spin" />
              <span>Preparing personalized business guidance...</span>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {suggestedActions.length > 0 && (
        <div className="voice-suggested-actions">
          {suggestedActions.map((action, idx) => (
            <button
              key={`${action.label}-${idx}`}
              type="button"
              className="voice-action-chip"
              onClick={() => {
                if (action.route) {
                  navigate(action.route);
                } else if (action.prompt) {
                  sendMessageText(action.prompt, "text");
                }
              }}
            >
              {action.label}
            </button>
          ))}
        </div>
      )}

      {(isRecording || isTranscribing) && (
        <div className="voice-recording-bar" role="status" aria-live="polite">
          <div className="voice-recording-info">
            <span className={`voice-rec-dot ${isRecording ? "pulse" : ""}`} />
            {isRecording ? (
              <span>
                Recording ({formatDuration(recordingSeconds)}) — tap Stop when finished to
                review text before sending
              </span>
            ) : (
              <span>Transcribing your speech into the text box...</span>
            )}
          </div>
          {isRecording && (
            <div className="voice-meter-track" aria-hidden="true">
              <div
                className="voice-meter-fill"
                style={{ width: `${Math.max(8, audioLevel)}%` }}
              />
            </div>
          )}
        </div>
      )}

      <form className="unified-input-bar" onSubmit={handleFormSubmit}>
        <textarea
          ref={textareaRef}
          rows={1}
          className="unified-textarea"
          value={textInput}
          onChange={(e) => {
            setTextInput(e.target.value);
            if (!e.target.value.trim()) {
              setInputSource("text");
            }
          }}
          onKeyDown={handleTextareaKeyDown}
          placeholder="Type your business question, or tap the mic to speak... (Enter to send, Shift+Enter for new line)"
          disabled={isSending || isTranscribing}
          aria-label="Business question input"
        />

        <button
          type="button"
          className={`unified-mic-btn ${isRecording ? "recording" : ""}`}
          onClick={handleToggleMic}
          disabled={isSending || isTranscribing}
          title={
            isRecording
              ? "Stop recording and transcribe"
              : "Record voice into text box"
          }
          aria-label={isRecording ? "Stop recording" : "Start voice recording"}
        >
          {isTranscribing ? (
            <Loader2 size={18} className="spin" />
          ) : isRecording ? (
            <>
              <Square size={15} />
              <span className="unified-mic-timer">{formatDuration(recordingSeconds)}</span>
            </>
          ) : (
            <Mic size={18} />
          )}
        </button>

        <button
          type="submit"
          className="unified-send-btn"
          disabled={!textInput.trim() || isSending || isTranscribing || isRecording}
          aria-label="Send message"
        >
          {isSending ? <Loader2 size={18} className="spin" /> : <Send size={17} />}
          <span className="unified-send-label">Send</span>
        </button>
      </form>
    </section>
  );
}
