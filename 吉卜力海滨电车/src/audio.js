/* =====================================================================
   Saltlight Audio Engine — 100% Procedural Web Audio API Synthesis
   Surf & breeze, speed-synced wooden-sleeper rail clack, brass bell,
   harbor bronze bell, Sky-Whale song, pentatonic wind chimes, waterfall
   mist roar, cat purr, lantern whoosh, rain patter, shutter click.
   ===================================================================== */
(function () {
  'use strict';

  const CHIME_NOTES = [523.25, 587.33, 659.25, 783.99, 880.0]; // C5 D5 E5 G5 A5

  class SaltlightAudio {
    constructor() {
      this.ctx = null;
      this.enabled = true;
      this.master = null;
      this.windGain = null;
      this.oceanGain = null;
      this.rainGain = null;
      this.fallGain = null;
      this.motorGain = null;
      this.motorOsc = null;
      this.clackAccum = 0;
      this.chimeTimer = 6;
      this.harborTimer = 18;
    }

    unlock() {
      if (this.ctx) {
        if (this.ctx.state === 'suspended') this.ctx.resume().catch(() => {});
        return;
      }
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      try {
        const ctx = new AC();
        this.ctx = ctx;
        this.master = ctx.createGain();
        this.master.gain.value = this.enabled ? 0.55 : 0.0;
        this.master.connect(ctx.destination);

        // Build looping soft pink/brown noise buffer
        const sr = ctx.sampleRate;
        const len = sr * 4;
        const buf = ctx.createBuffer(1, len, sr);
        const data = buf.getChannelData(0);
        let last = 0;
        for (let i = 0; i < len; i++) {
          const white = Math.random() * 2 - 1;
          last = (last + 0.025 * white) / 1.025;
          data[i] = last * 3.1;
        }

        // High-altitude breeze
        const windSrc = ctx.createBufferSource();
        windSrc.buffer = buf; windSrc.loop = true;
        const windFilt = ctx.createBiquadFilter();
        windFilt.type = 'bandpass'; windFilt.frequency.value = 480; windFilt.Q.value = 0.7;
        this.windGain = ctx.createGain(); this.windGain.gain.value = 0.14;
        windSrc.connect(windFilt).connect(this.windGain).connect(this.master);
        windSrc.start();

        // Ocean surf swell
        const oceanSrc = ctx.createBufferSource();
        oceanSrc.buffer = buf; oceanSrc.loop = true;
        const oceanFilt = ctx.createBiquadFilter();
        oceanFilt.type = 'lowpass'; oceanFilt.frequency.value = 260;
        this.oceanGain = ctx.createGain(); this.oceanGain.gain.value = 0.22;
        const lfo = ctx.createOscillator(); lfo.frequency.value = 0.11;
        const lfoG = ctx.createGain(); lfoG.gain.value = 0.09;
        lfo.connect(lfoG).connect(this.oceanGain.gain);
        oceanSrc.connect(oceanFilt).connect(this.oceanGain).connect(this.master);
        oceanSrc.start(); lfo.start();

        // Soft sunshower rain patter
        const rainBuf = ctx.createBuffer(1, sr * 2, sr);
        const rData = rainBuf.getChannelData(0);
        for (let i = 0; i < rData.length; i++) rData[i] = (Math.random() * 2 - 1) * (Math.random() > 0.92 ? 0.65 : 0.18);
        const rainSrc = ctx.createBufferSource();
        rainSrc.buffer = rainBuf; rainSrc.loop = true;
        const rainFilt = ctx.createBiquadFilter();
        rainFilt.type = 'highpass'; rainFilt.frequency.value = 1400;
        this.rainGain = ctx.createGain(); this.rainGain.gain.value = 0.0;
        rainSrc.connect(rainFilt).connect(this.rainGain).connect(this.master);
        rainSrc.start();

        // Waterfall mist roar (proximity-modulated)
        const fallSrc = ctx.createBufferSource();
        fallSrc.buffer = buf; fallSrc.loop = true;
        const fallFilt = ctx.createBiquadFilter();
        fallFilt.type = 'lowpass'; fallFilt.frequency.value = 720;
        this.fallGain = ctx.createGain(); this.fallGain.gain.value = 0.0;
        fallSrc.connect(fallFilt).connect(this.fallGain).connect(this.master);
        fallSrc.start();

        // Whisper-soft vintage electric tram hum
        this.motorOsc = ctx.createOscillator();
        this.motorOsc.type = 'triangle';
        this.motorOsc.frequency.value = 68;
        const mFilt = ctx.createBiquadFilter(); mFilt.type = 'lowpass'; mFilt.frequency.value = 190;
        this.motorGain = ctx.createGain(); this.motorGain.gain.value = 0.0;
        this.motorOsc.connect(mFilt).connect(this.motorGain).connect(this.master);
        this.motorOsc.start();
      } catch (e) {
        // Audio gracefully disabled if blocked
      }
    }

    setEnabled(flag) {
      this.enabled = !!flag;
      if (this.master && this.ctx) {
        this.master.gain.setTargetAtTime(this.enabled ? 0.55 : 0.0, this.ctx.currentTime, 0.08);
      }
    }

    update(dt, state) {
      if (!this.ctx || !this.enabled || this.ctx.state !== 'running') return;
      const now = this.ctx.currentTime;
      const absSpd = Math.abs(state.speed || 0);
      // Gentle motor hum
      this.motorOsc.frequency.setTargetAtTime(58 + absSpd * 3.8, now, 0.12);
      this.motorGain.gain.setTargetAtTime(state.onFoot ? 0.0 : Math.min(0.055, absSpd * 0.0055), now, 0.15);
      // Breeze slightly louder with speed
      this.windGain.gain.setTargetAtTime(0.11 + Math.min(0.18, absSpd * 0.014), now, 0.2);
      // Rain & waterfall
      this.rainGain.gain.setTargetAtTime((state.rain || 0) * 0.16, now, 0.35);
      this.fallGain.gain.setTargetAtTime((state.waterfall || 0) * 0.30, now, 0.25);

      // Soft wooden-sleeper rail rhythm ("ka-thunk ... ka-thunk")
      if (!state.onFoot && absSpd > 0.35) {
        this.clackAccum += absSpd * dt;
        if (this.clackAccum > 5.8) {
          this.clackAccum -= 5.8;
          this.playRailClack(0.045 + Math.min(0.04, absSpd * 0.003));
        }
      }

      // Occasional soft station wind chime
      this.chimeTimer -= dt;
      if (this.chimeTimer <= 0) {
        this.chimeTimer = state.nearStation ? 4.5 + Math.random() * 6 : 12 + Math.random() * 14;
        this.playChime(Math.floor(Math.random() * 5), 0.12);
      }
      // Occasional distant harbor bronze bell
      this.harborTimer -= dt;
      if (this.harborTimer <= 0) {
        this.harborTimer = 26 + Math.random() * 20;
        this.playHarborBell(0.14);
      }
    }

    playRailClack(vol = 0.06) {
      if (!this.ctx || !this.enabled) return;
      const now = this.ctx.currentTime;
      for (const offset of [0, 0.14]) {
        const osc = this.ctx.createOscillator();
        const g = this.ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(offset === 0 ? 96 : 82, now + offset);
        osc.frequency.exponentialRampToValueAtTime(38, now + offset + 0.06);
        g.gain.setValueAtTime(vol, now + offset);
        g.gain.exponentialRampToValueAtTime(0.001, now + offset + 0.09);
        osc.connect(g).connect(this.master);
        osc.start(now + offset);
        osc.stop(now + offset + 0.1);
      }
    }

    playBrassBell(vol = 0.28) {
      this.unlock();
      if (!this.ctx || !this.enabled) return;
      const now = this.ctx.currentTime;
      const partials = [[880, 1.0, 1.8], [1760, 0.42, 1.2], [2637, 0.26, 0.9], [3520, 0.14, 0.6]];
      for (const [freq, amp, dur] of partials) {
        const o = this.ctx.createOscillator();
        const g = this.ctx.createGain();
        o.type = 'sine'; o.frequency.value = freq;
        g.gain.setValueAtTime(0.001, now);
        g.gain.linearRampToValueAtTime(vol * amp, now + 0.01);
        g.gain.exponentialRampToValueAtTime(0.0008, now + dur);
        o.connect(g).connect(this.master);
        o.start(now); o.stop(now + dur + 0.05);
      }
    }

    playHarborBell(vol = 0.26) {
      this.unlock();
      if (!this.ctx || !this.enabled) return;
      const now = this.ctx.currentTime;
      for (const [freq, amp, dur] of [[220, 1.0, 3.6], [442, 0.45, 2.8], [659, 0.28, 2.2], [932, 0.14, 1.4]]) {
        const o = this.ctx.createOscillator();
        const g = this.ctx.createGain();
        o.type = 'sine'; o.frequency.value = freq;
        g.gain.setValueAtTime(0.001, now);
        g.gain.linearRampToValueAtTime(vol * amp, now + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0008, now + dur);
        o.connect(g).connect(this.master);
        o.start(now); o.stop(now + dur + 0.05);
      }
    }

    playWhaleSong() {
      if (!this.ctx || !this.enabled) return;
      const now = this.ctx.currentTime;
      const o = this.ctx.createOscillator();
      const o2 = this.ctx.createOscillator();
      const filt = this.ctx.createBiquadFilter();
      const g = this.ctx.createGain();
      o.type = 'sine'; o2.type = 'triangle';
      o.frequency.setValueAtTime(146.8, now);
      o.frequency.exponentialRampToValueAtTime(220.0, now + 1.1);
      o.frequency.exponentialRampToValueAtTime(196.0, now + 2.4);
      o.frequency.exponentialRampToValueAtTime(130.8, now + 3.4);
      o2.frequency.setValueAtTime(293.6, now);
      o2.frequency.exponentialRampToValueAtTime(329.6, now + 1.8);
      o2.frequency.exponentialRampToValueAtTime(196.0, now + 3.4);
      filt.type = 'lowpass'; filt.frequency.value = 520;
      g.gain.setValueAtTime(0.001, now);
      g.gain.linearRampToValueAtTime(0.18, now + 0.65);
      g.gain.exponentialRampToValueAtTime(0.001, now + 3.6);
      o.connect(filt); o2.connect(filt); filt.connect(g).connect(this.master);
      o.start(now); o2.start(now);
      o.stop(now + 3.7); o2.stop(now + 3.7);
    }

    playChime(idx, vol = 0.22) {
      this.unlock();
      if (!this.ctx || !this.enabled) return;
      const freq = CHIME_NOTES[((idx % 5) + 5) % 5];
      const now = this.ctx.currentTime;
      const o = this.ctx.createOscillator();
      const o2 = this.ctx.createOscillator();
      const g = this.ctx.createGain();
      o.type = 'sine'; o.frequency.value = freq;
      o2.type = 'sine'; o2.frequency.value = freq * 2.01;
      g.gain.setValueAtTime(0.001, now);
      g.gain.linearRampToValueAtTime(vol, now + 0.008);
      g.gain.exponentialRampToValueAtTime(0.0008, now + 2.1);
      const g2 = this.ctx.createGain(); g2.gain.value = 0.25;
      o.connect(g); o2.connect(g2).connect(g); g.connect(this.master);
      o.start(now); o2.start(now);
      o.stop(now + 2.2); o2.stop(now + 2.2);
    }

    playPurr() {
      this.unlock();
      if (!this.ctx || !this.enabled) return;
      const now = this.ctx.currentTime;
      const o = this.ctx.createOscillator();
      const lfo = this.ctx.createOscillator();
      const lfoG = this.ctx.createGain();
      const g = this.ctx.createGain();
      o.type = 'sawtooth'; o.frequency.value = 26;
      const filt = this.ctx.createBiquadFilter(); filt.type = 'lowpass'; filt.frequency.value = 115;
      lfo.frequency.value = 4.2; lfoG.gain.value = 0.06;
      g.gain.setValueAtTime(0.001, now);
      g.gain.linearRampToValueAtTime(0.16, now + 0.22);
      g.gain.linearRampToValueAtTime(0.001, now + 1.45);
      lfo.connect(lfoG).connect(g.gain);
      o.connect(filt).connect(g).connect(this.master);
      o.start(now); lfo.start(now);
      o.stop(now + 1.5); lfo.stop(now + 1.5);
    }

    playLanternWhoosh() {
      this.unlock();
      if (!this.ctx || !this.enabled) return;
      const now = this.ctx.currentTime;
      const o = this.ctx.createOscillator();
      const g = this.ctx.createGain();
      o.type = 'sine';
      o.frequency.setValueAtTime(210, now);
      o.frequency.exponentialRampToValueAtTime(420, now + 0.55);
      g.gain.setValueAtTime(0.001, now);
      g.gain.linearRampToValueAtTime(0.09, now + 0.14);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.65);
      o.connect(g).connect(this.master);
      o.start(now); o.stop(now + 0.7);
    }

    playShardChime() {
      this.unlock();
      if (!this.ctx || !this.enabled) return;
      [0, 2, 4, 5].forEach((n, i) => {
        setTimeout(() => this.playChime(n % 5, 0.24 + (i === 3 ? 0.05 : 0)), i * 85);
      });
    }

    playShutter() {
      this.unlock();
      if (!this.ctx || !this.enabled) return;
      const now = this.ctx.currentTime;
      const o = this.ctx.createOscillator();
      const g = this.ctx.createGain();
      o.type = 'triangle';
      o.frequency.setValueAtTime(920, now);
      o.frequency.exponentialRampToValueAtTime(160, now + 0.06);
      g.gain.setValueAtTime(0.22, now);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.08);
      o.connect(g).connect(this.master);
      o.start(now); o.stop(now + 0.09);
    }
  }

  window.SaltlightAudio = SaltlightAudio;
})();
