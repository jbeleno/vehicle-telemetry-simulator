// Keeps one WebSocket open, retrying with growing pauses until it is told to stop.
const LONGEST_PAUSE_S = 15;

export class Stream {
  #socket = null;
  #timer = null;
  #pause = 1;

  constructor(url, { onPacket, onState }) {
    this.url = url;
    this.onPacket = onPacket;
    this.onState = onState;
  }

  get wanted() {
    return this.#socket !== null || this.#timer !== null;
  }

  start() {
    this.#timer = null;
    const socket = (this.#socket = new WebSocket(this.url));
    this.onState("connecting");
    socket.onopen = () => {
      this.#pause = 1;
      this.onState("open");
    };
    socket.onmessage = (event) => this.onPacket(event.data);
    socket.onclose = () => {
      if (socket !== this.#socket) return;
      this.#socket = null;
      this.#timer = setTimeout(() => this.start(), this.#pause * 1000);
      this.onState("lost", this.#pause);
      this.#pause = Math.min(this.#pause * 2, LONGEST_PAUSE_S);
    };
  }

  stop() {
    clearTimeout(this.#timer);
    this.#timer = null;
    const socket = this.#socket;
    this.#socket = null;
    socket?.close();
    this.onState("closed");
  }
}
