function meter(context, stream) {
  if (!context || !stream.getAudioTracks().length) return;
  const source = context.createMediaStreamSource(stream);
  const analyser = context.createAnalyser();
  analyser.fftSize = 512;
  source.connect(analyser);
  const samples = new Uint8Array(analyser.fftSize);
  return () => {
    if (context.state !== "running") return null;
    analyser.getByteTimeDomainData(samples);
    let squares = 0;
    for (const sample of samples) squares += ((sample - 128) / 128) ** 2;
    return Math.min(1, 4 * Math.sqrt(squares / samples.length));
  };
}

/** Connect the homepage to the gateway's existing WebRTC voice session. */
export function createLiveVoice(audio, { onState, onCaption, onActivity }) {
  let active;
  let pendingOffer;

  const sessionUrl = id => `/api/live/${encodeURIComponent(id)}`;
  const endRemote = id => fetch(`${sessionUrl(id)}/end`, {
    method: "POST", keepalive: true, redirect: "error",
  }).catch(() => {});

  function stop(message = "Tap to start a conversation") {
    const session = active;
    if (!session) return;
    active = null;
    clearInterval(session.poll);
    clearTimeout(session.connectTimeout);
    clearTimeout(session.disconnectTimeout);
    if (session.channel?.readyState === "open") {
      try { session.channel.send(JSON.stringify({ type: "session.close" })); } catch { /* Closing. */ }
    }
    if (session.id) void endRemote(session.id);
    session.peer?.close();
    void session.audioContext?.close().catch(() => {});
    session.stream?.getTracks().forEach(track => track.stop());
    audio.pause();
    audio.srcObject = null;
    onState("idle", message);
  }

  async function poll(session) {
    if (session.polling) return;
    session.polling = true;
    try {
      const response = await fetch(sessionUrl(session.id), {
        cache: "no-store", redirect: "error", signal: AbortSignal.timeout(5000),
      });
      if (active !== session) return;
      if ([401, 403, 404].includes(response.status)) {
        stop("Voice session is no longer available.");
        return;
      }
      if (!response.ok) return;
      const info = await response.json();
      if (active !== session) return;
      if (!info.active) {
        stop(info.ended_reason === "idle" ? "Conversation ended after a quiet period." : "Conversation ended.");
      } else {
        onActivity(info);
      }
    } catch { /* The peer state also detects a lost connection. */ }
    finally { session.polling = false; }
  }

  async function negotiate(session, offer) {
    const talk = globalThis.document?.getElementById("talk");
    const checkin = talk?.dataset?.checkin;
    if (checkin) delete talk.dataset.checkin;
    const response = await fetch("/api/live/start", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ sdp: offer.sdp, checkin }),
      redirect: "error",
      signal: AbortSignal.timeout(45000),
    });
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      throw new Error(
        response.status === 401 ? "Sign in to NOVA again to talk." :
        response.status === 403 ? "This device doesn’t have NOVA voice access." :
        typeof data?.detail === "string" ? data.detail : "NOVA voice is unavailable. Try again.",
      );
    }
    if (!data?.conversation_id || !data.sdp) throw new Error("NOVA returned an incomplete voice session.");
    if (active !== session) {
      await endRemote(data.conversation_id);
      return;
    }
    session.id = data.conversation_id;
    await session.peer.setRemoteDescription({ type: "answer", sdp: data.sdp });
    if (active === session) session.poll = setInterval(() => void poll(session), 1200);
  }

  async function start() {
    if (active) return;
    if (!navigator.mediaDevices?.getUserMedia || !window.RTCPeerConnection) {
      onState("idle", "Open NOVA over HTTPS in a browser with microphone access.");
      return;
    }
    const session = { userSpeaking: false, novaSpeaking: false };
    try {
      const AudioContext = window.AudioContext ?? window.webkitAudioContext;
      session.audioContext = new AudioContext();
      void session.audioContext.resume().catch(() => {});
    } catch { /* Voice events can drive the animation if metering is unavailable. */ }
    active = session;
    onState("connecting", "Connecting… Tap to cancel");
    // Make the initial playback request during the microphone button gesture.
    void audio.play().catch(() => {});
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (active !== session) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      session.stream = stream;
      try { session.inputLevel = meter(session.audioContext, stream); } catch { /* Use speech events. */ }
      const peer = session.peer = new RTCPeerConnection();
      peer.ontrack = event => {
        if (active !== session) return;
        const output = event.streams[0] ?? new MediaStream([event.track]);
        audio.srcObject = output;
        try { session.outputLevel = meter(session.audioContext, output); } catch { /* Use speech events. */ }
        void audio.play().catch(() => {
          if (active === session) onState("audio-blocked", "Tap to hear NOVA");
        });
      };
      audio.onplaying = () => {
        if (active === session && peer.connectionState === "connected") onState("live", "Live · Tap to end");
      };
      peer.onconnectionstatechange = () => {
        if (active !== session) return;
        clearTimeout(session.disconnectTimeout);
        if (peer.connectionState === "connected") {
          clearTimeout(session.connectTimeout);
          if (!audio.srcObject || !audio.paused) onState("live", "Live · Tap to end");
        } else if (peer.connectionState === "disconnected") {
          session.disconnectTimeout = setTimeout(() => stop("The voice connection dropped. Tap to retry."), 8000);
        } else if (["closed", "failed"].includes(peer.connectionState)) {
          stop("The voice connection dropped. Tap to retry.");
        }
      };
      stream.getTracks().forEach(track => peer.addTrack(track, stream));
      session.channel = peer.createDataChannel("oai-events");
      session.channel.onmessage = event => {
        if (active !== session) return;
        let message;
        try { message = JSON.parse(event.data); } catch { return; }
        switch (message?.type) {
          case "input_audio_buffer.speech_started": session.userSpeaking = true; break;
          case "input_audio_buffer.speech_stopped": session.userSpeaking = false; break;
          case "output_audio_buffer.started": session.novaSpeaking = true; break;
          case "output_audio_buffer.cleared":
          case "output_audio_buffer.stopped": session.novaSpeaking = false; break;
        }
        if (message?.type === "session.closed") stop("Conversation ended. Tap to talk again.");
        if (message?.type === "session.input_transcript.delta") onCaption("user", message.delta);
        if (message?.type === "session.output_transcript.delta") onCaption("assistant", message.delta);
      };
      session.connectTimeout = setTimeout(() => stop("Connecting took too long. Tap to retry."), 45000);
      const offer = await peer.createOffer();
      await peer.setLocalDescription(offer);
      // A cancelled request can still create a session. Let it finish and
      // clean up before sending a new offer for the same device.
      const send = Promise.resolve(pendingOffer).catch(() => {}).then(() => {
        if (active === session) return negotiate(session, offer);
      });
      pendingOffer = send;
      try { await send; } finally { if (pendingOffer === send) pendingOffer = null; }
    } catch (error) {
      if (active === session) {
        stop(error.name === "NotAllowedError" ? "Allow microphone access to talk to NOVA." : error.message);
      }
    }
  }

  function speech() {
    if (!active || active.peer?.connectionState !== "connected") return { mode: "idle", level: 0 };
    const output = audio.paused ? 0 : (active.outputLevel?.() ?? (active.novaSpeaking ? 0.35 : 0));
    const input = active.inputLevel?.() ?? (active.userSpeaking ? 0.35 : 0);
    if (output >= 0.085 && !active.userSpeaking) return { mode: "speak", level: output };
    if (input >= 0.085) return { mode: "listen", level: input };
    if (output >= 0.085) return { mode: "speak", level: output };
    return { mode: "idle", level: 0 };
  }

  return { start, stop, speech, resumeAudio: () => audio.play() };
}
