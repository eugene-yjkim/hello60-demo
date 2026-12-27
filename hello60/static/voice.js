"use strict";
// 60세의 나의 목소리. 서버가 만든 소리를 틀고, 실패하면 기기에 있는 한국어 목소리로 읽는다.
const Voice = (() => {
  let audio = null;
  let playing = null;
  let run = 0;

  function stop() {
    run++;
    if (playing) { playing.onended = null; playing.stop(); playing = null; }
    if ("speechSynthesis" in window) speechSynthesis.cancel();
    Living.hush();
  }

  function device(text) {
    if (!("speechSynthesis" in window)) return;
    const line = new SpeechSynthesisUtterance(text);
    line.lang = "ko-KR";
    line.rate = 0.95;
    line.onend = line.onerror = () => Living.hush();
    Living.follow(() => { // 소리 크기를 알 수 없어서 말하는 박자만 흉내 낸다
      const s = performance.now() / 1000;
      return Math.max(0, 0.35 + 0.35 * Math.sin(s * 13) + 0.2 * Math.sin(s * 4.7));
    });
    speechSynthesis.speak(line);
  }

  return {
    stop,
    // 브라우저는 사용자가 누른 순간에만 소리를 허락한다. 버튼을 누를 때 불러둔다.
    unlock() {
      audio ??= new AudioContext();
      if (audio.state === "suspended") audio.resume();
    },
    async say(text, who, voice) {
      stop();
      const mine = run;
      let sound;
      try {
        const response = await fetch("/api/voice", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, who, voice }),
        });
        if (!response.ok) throw new Error("voice");
        sound = await audio.decodeAudioData(await response.arrayBuffer());
      } catch {
        if (mine === run) device(text);
        return;
      }
      if (mine !== run) return;
      const meter = audio.createAnalyser();
      meter.fftSize = 512;
      const samples = new Float32Array(meter.fftSize);
      playing = audio.createBufferSource();
      playing.buffer = sound;
      playing.connect(meter);
      meter.connect(audio.destination);
      playing.onended = () => { playing = null; Living.hush(); };
      Living.follow(() => {
        meter.getFloatTimeDomainData(samples);
        const power = samples.reduce((sum, x) => sum + x * x, 0) / samples.length;
        return Math.min(1, Math.sqrt(power) * 7);
      });
      playing.start();
    },
  };
})();
