// The player of the podcast: the large one of an episode, and the buttons in the lists. Each
// [data-player] has its own <audio>, which loads nothing before "play". Only one of them plays.
// Without this script, the page shows the player of the browser.
(() => {
  // After this time without sound, the visitor also gets a link to the file.
  const SLOW_AFTER = 20_000;
  // A file that opens at once should not make the text appear and go.
  const TEXT_AFTER = 400;
  const SPEEDS = [1, 1.25, 1.5, 2];
  const ARROW_SECONDS = 5;

  const language = document.documentElement.lang;
  const number = new Intl.NumberFormat(language, { maximumFractionDigits: 2 });
  const twoDigits = new Intl.NumberFormat(language, { minimumIntegerDigits: 2 });
  let current = null;

  // Like format_clock in core/formatting.py.
  function clock(time) {
    const seconds = Math.floor(time);
    const hours = Math.floor(seconds / 3600);
    const minutes = twoDigits.format(Math.floor(seconds / 60) % 60);
    const rest = `${minutes}:${twoDigits.format(seconds % 60)}`;
    return hours ? `${number.format(hours)}:${rest}` : rest;
  }

  class Player {
    constructor(root) {
      const find = (name) => root.querySelector(`[data-${name}]`);
      this.root = root;
      this.audio = root.querySelector("audio");
      this.button = find("toggle");
      this.slider = find("position");
      this.elapsed = find("elapsed");
      this.total = find("total");
      // One place for both: the whole time, and from the first sound on the elapsed one.
      this.time = find("time");
      this.hasPlayed = false;
      this.message = find("message");
      this.fileLink = find("file-link");
      // From the database, until the file tells its real one.
      this.duration = Number(this.audio.dataset.duration);
      this.position = 0;
      this.isDragging = false;
      this.timers = [];

      this.audio.controls = false;
      this.listenToAudio();
      this.button.addEventListener("click", () => this.toggle());
      for (const button of root.querySelectorAll("[data-skip]")) {
        button.addEventListener("click", () => this.seek(this.position + Number(button.dataset.skip)));
      }
      if (this.slider) this.listenToSlider();
      this.listenToSpeed(find("speed"));
      this.listenToVolume(find("volume"));
      this.show(0);
      root.dataset.ready = "";
    }

    listenToAudio() {
      const listen = (name, action) => this.audio.addEventListener(name, action);
      listen("playing", () => {
        this.hasPlayed = true;
        this.setState("playing");
        this.show(this.audio.currentTime);
      });
      listen("waiting", () => this.audio.paused || this.setState("loading"));
      listen("pause", () => this.state === "error" || this.setState("paused"));
      listen("ended", () => {
        this.setState("paused");
        this.show(this.duration);
      });
      listen("error", () => this.setState("error"));
      listen("durationchange", () => this.readDuration());
      listen("timeupdate", () => {
        // While a broken file is opened again, its time is 0 for a moment.
        if (!this.isDragging && this.audio.readyState) this.show(this.audio.currentTime);
      });
    }

    listenToSlider() {
      const { slider } = this;
      // The file is asked for a new place only at the end of the movement.
      slider.addEventListener("input", () => {
        this.isDragging = true;
        this.show(Number(slider.value));
      });
      slider.addEventListener("change", () => {
        this.isDragging = false;
        this.seek(Number(slider.value));
      });
      slider.addEventListener("keydown", (event) => {
        const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[event.key];
        if (!step) return;
        event.preventDefault();
        this.seek(this.position + step * ARROW_SECONDS);
      });
    }

    listenToSpeed(button) {
      button?.addEventListener("click", () => {
        const speed = SPEEDS[(SPEEDS.indexOf(this.audio.playbackRate) + 1) % SPEEDS.length];
        // The default one stays when the file is opened again.
        this.audio.defaultPlaybackRate = speed;
        this.audio.playbackRate = speed;
        button.firstElementChild.textContent = `${number.format(speed)}×`;
        button.setAttribute("aria-label", `${button.dataset.label}: ${number.format(speed)}`);
      });
    }

    listenToVolume(slider) {
      slider?.addEventListener("input", () => {
        this.audio.volume = slider.value / 100;
        slider.style.setProperty("--level", `${slider.value}%`);
      });
    }

    get state() {
      return this.root.dataset.state;
    }

    toggle() {
      // After an error the browser still says that it plays.
      if (this.state === "error" || this.audio.paused) this.play();
      else this.audio.pause();
    }

    play() {
      if (current !== this) current?.audio.pause();
      current = this;
      // From the end, the episode starts again.
      if (this.position >= this.duration) this.seek(0);
      if (this.state === "error") {
        this.audio.load();
        this.audio.currentTime = this.position;
      }
      this.setState("loading");
      this.audio.play().catch((error) => {
        // A broken file has its own event, and a pause while it loads is not a problem.
        if (error.name === "NotAllowedError") this.setState("paused");
      });
    }

    seek(time) {
      const position = Math.min(Math.max(time, 0), this.duration);
      // Before the file is open, the browser remembers this place for the start.
      this.audio.currentTime = position;
      this.show(position);
    }

    readDuration() {
      const { duration } = this.audio;
      if (!Number.isFinite(duration) || duration <= 0) return;
      this.duration = duration;
      if (this.total) this.total.textContent = clock(Math.round(duration));
      this.show(this.position);
    }

    show(position) {
      this.position = position;
      // A file is never a whole number of seconds long. At its end, both times are the same.
      const total = clock(Math.round(this.duration));
      const elapsed = position < this.duration ? clock(position) : total;
      if (this.elapsed) this.elapsed.textContent = elapsed;
      if (this.time) this.time.textContent = this.hasPlayed ? elapsed : total;
      const { slider } = this;
      if (!slider) return;
      slider.max = this.duration;
      slider.value = position;
      slider.toggleAttribute("data-started", position > 0);
      slider.parentElement.style.setProperty("--played", Math.min(position / this.duration, 1));
      const text = slider.dataset.text.replace("{position}", elapsed);
      slider.setAttribute("aria-valuetext", text.replace("{total}", total));
    }

    setState(state) {
      // A file that loads for a long time must not start its timers again.
      if (state === "loading" && this.state === "loading") return;
      this.timers.forEach(clearTimeout);
      this.timers = [];
      this.root.dataset.state = state;
      delete this.root.dataset.slow;
      this.message.textContent = "";
      this.fileLink.hidden = state !== "error";
      const isOn = state === "playing" || state === "loading";
      this.button.setAttribute("aria-label", isOn ? this.button.dataset.pause : this.button.dataset.play);
      if (state === "error") this.message.textContent = this.message.dataset.error;
      if (state !== "loading") return;
      this.timers = [
        setTimeout(() => (this.message.textContent = this.message.dataset.loading), TEXT_AFTER),
        // Slow is not broken: the file goes on loading.
        setTimeout(() => {
          this.root.dataset.slow = "";
          this.fileLink.hidden = false;
        }, SLOW_AFTER),
      ];
    }
  }

  function start() {
    // A list that changed takes its players away, and the browser then stops their sound.
    if (current && !current.root.isConnected) current = null;
    for (const root of document.querySelectorAll("[data-player]:not([data-ready])")) new Player(root);
  }

  document.addEventListener("live-list-changed", start);
  start();
})();
