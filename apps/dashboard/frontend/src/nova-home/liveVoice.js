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
export function createLiveVoice(audio, { onState, onCaption, onActivity, onSessionClosed }) {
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
    const closed = session.id ? endRemote(session.id) : pendingOffer;
    session.capture?.port.postMessage("cancel");
    session.destination?.stream.getTracks().forEach(track => track.stop());
    session.peer?.close();
    void session.audioContext?.close().catch(() => {});
    session.stream?.getTracks().forEach(track => track.stop());
    audio.pause();
    audio.srcObject = null;
    onState("idle", message);
    return closed;
  }

  function endSession(session, message, completed = false) {
    if (active !== session) return;
    const closeWindow = completed || Boolean(session.checkin);
    stop(message);
    if (closeWindow) onSessionClosed();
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
        const message = info.ended_reason === "checkin_completed" ? "Check-in complete."
          : info.ended_reason === "idle" ? "Conversation ended after a quiet period." : "Conversation ended.";
        endSession(session, message, ["idle", "assistant_closed", "checkin_completed"].includes(info.ended_reason));
      } else if (info.closing && !session.novaSpeaking) {
        endSession(session, "Conversation ended.", true);
      } else if (info.checkin_closing ||
                 (session.playbackFinished && info.checkin_finishing && info.checkin_replied)) {
        endSession(session, "Check-in complete.", true);
      } else {
        onActivity(info);
      }
    } catch { /* The peer state also detects a lost connection. */ }
    finally { session.polling = false; }
  }

  function startCheckinOpening(session) {
    if (active !== session || !session.checkinOpening || session.openingRequested ||
        session.peer.connectionState !== "connected" || session.channel.readyState !== "open" ||
        session.userSpeaking || session.hasSpoken) return;
    session.openingRequested = true;
    void fetch(`${sessionUrl(session.id)}/opening`, {
      method: "POST", redirect: "error", signal: AbortSignal.timeout(5000),
    }).catch(() => {});
  }

  async function negotiate(session, offer) {
    const talk = globalThis.document?.getElementById("talk");
    const checkin = talk?.dataset?.checkin;
    const thread_id = talk?.dataset?.thread;
    if (thread_id) delete talk.dataset.thread;
    if (checkin) delete talk.dataset.checkin;
    const response = await fetch("/api/live/start", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ sdp: offer.sdp, checkin, thread_id }),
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
    session.thread = data.thread_id;
    session.checkin = checkin;
    session.checkinOpening = data.checkin_opening;
    await session.peer.setRemoteDescription({ type: "answer", sdp: data.sdp });
    startCheckinOpening(session);
    if (active === session) session.poll = setInterval(() => void poll(session), 1200);
  }

  async function start() {
    if (active) return;
    if (!navigator.mediaDevices?.getUserMedia || !window.RTCPeerConnection) {
      onState("idle", "Open NOVA over HTTPS in a browser with microphone access.");
      return;
    }
    performance.mark("nova-tap");
    const session = { userSpeaking: false, novaSpeaking: false };
    try {
      const AudioContext = window.AudioContext ?? window.webkitAudioContext;
      session.audioContext = new AudioContext();
      void session.audioContext.resume().catch(() => {});
      if (session.audioContext.audioWorklet && localStorage.getItem("nova-direct-audio") !== "1") {
        session.loaded = session.audioContext.audioWorklet.addModule(
          new URL("./capture.worklet.js", import.meta.url)
        ).then(() => true, () => false);
      }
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
      performance.mark("nova-microphone");
      session.stream = stream;
      let outgoing = stream;
      if (await session.loaded) {
        if (active !== session) return;
        const context = session.audioContext;
        try {
          const capture = session.capture = new AudioWorkletNode(context, "nova-capture", {outputChannelCount:[1]});
          const destination = session.destination = context.createMediaStreamDestination();
          capture.port.onmessage = () => {
            if (active === session) stop("Connection took too long to send your first words. Tap to retry.");
          };
          context.createMediaStreamSource(stream).connect(capture).connect(destination);
          outgoing = destination.stream;
        } catch { /* Keep the original direct microphone track on unsupported clients. */ }
      }
      if (active !== session) return;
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
          performance.mark("nova-connected");
          session.capture?.port.postMessage("connected");
          clearTimeout(session.connectTimeout);
          startCheckinOpening(session);
          if (!audio.srcObject || !audio.paused) onState("live", "Live · Tap to end");
        } else if (peer.connectionState === "disconnected") {
          session.disconnectTimeout = setTimeout(() => stop("The voice connection dropped. Tap to retry."), 8000);
        } else if (["closed", "failed"].includes(peer.connectionState)) {
          endSession(session, "The voice connection dropped. Tap to retry.");
        }
      };
      outgoing.getTracks().forEach(track => peer.addTrack(track, outgoing));
      session.channel = peer.createDataChannel("oai-events");
      session.channel.onopen = () => startCheckinOpening(session);
      session.channel.onmessage = event => {
        if (active !== session) return;
        let message;
        try { message = JSON.parse(event.data); } catch { return; }
        // Local, session-relative timing only. Never include captions or SDP.
        if (["input_audio_buffer.speech_stopped", "session.delegation.created",
             "session.commentary.appended", "output_audio_buffer.stopped",
             "output_audio_buffer.cleared"].includes(message?.type)) {
          performance.mark("nova-" + message.type, { detail: {
            conversation: session.id, offset: message.offset_ms ?? message.end_ms,
          } });
        }
        switch (message?.type) {
          case "input_audio_buffer.speech_started":
            session.hasSpoken = session.userSpeaking = true;
            session.replyPlaybackStarted = session.playbackFinished = false;
            break;
          case "input_audio_buffer.speech_stopped": session.userSpeaking = false; break;
          case "output_audio_buffer.started":
            performance.mark("nova-speaking");
            session.novaSpeaking = true;
            session.replyPlaybackStarted = session.hasSpoken;
            session.playbackFinished = false;
            break;
          case "output_audio_buffer.cleared":
            session.novaSpeaking = false;
            session.playbackFinished = false;
            break;
          case "output_audio_buffer.stopped":
            session.novaSpeaking = false;
            session.playbackFinished = session.replyPlaybackStarted;
            session.replyPlaybackStarted = false;
            if (session.checkin && session.id) void poll(session);
            break;
        }
        if (message?.type === "session.closed") endSession(session, "Conversation ended.", true);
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

  return { start, stop, speech, current: () => ({id:active?.thread, checkin:active?.checkin}), resumeAudio: () => audio.play() };
}
