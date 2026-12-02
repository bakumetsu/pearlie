import type { LogLine, LogPage } from "../../api/client";

export type FollowState = "off" | "live" | "paused";

const BACKOFF = [2000, 4000, 8000, 15000];
const LOST_AFTER = 3;
const ANNOUNCE_EVERY = 5000;
export const NEAR_BOTTOM = 48;

type Opts = {
  /** One poll: lines after byte offset `after`, with the card's current filters. */
  poll: (after: number) => Promise<LogPage>;
  /** New lines; the card dedupes by pos. */
  onLines: (lines: LogLine[]) => void;
  /** The file shrank: the card reloads the newest page and calls start() again. */
  onReset: () => void;
  interval?: number;
  /** Page size of poll(); a full page means more is waiting. */
  limit?: number;
  hidden?: () => boolean;
};

/** Polling loop for the Follow toggle. Pure state; the card owns the list and the scroll box. */
export class LogFollow {
  state = $state<FollowState>("off");
  unseen = $state(0);
  /** Throttled copy of `unseen` for the screen reader (one update per 5 s). */
  announced = $state(0);
  lost = $state(false);
  nextDay = $state<string | null>(null);

  #opts: Opts;
  #tail: number | null = null;
  #timer: ReturnType<typeof setTimeout> | undefined;
  #gen = 0;
  #fails = 0;
  #lastAnnounce = 0;

  constructor(opts: Opts) {
    this.#opts = opts;
  }

  get on(): boolean {
    return this.state !== "off";
  }

  /** Turn Follow on; `tail` comes from the newest page. */
  start(tail: number | null) {
    this.stop(false);
    this.state = "live";
    this.#tail = tail;
    this.#schedule(this.#opts.interval ?? 2000);
  }

  /** The list was reloaded: follow from the new tail. */
  setTail(tail: number) {
    this.#tail = tail;
    if (this.on) {
      this.#gen++;
      this.#schedule(this.#opts.interval ?? 2000);
    }
  }

  stop(clear = true) {
    this.#gen++;
    clearTimeout(this.#timer);
    this.#timer = undefined;
    this.#fails = 0;
    this.lost = false;
    this.nextDay = null;
    this.unseen = 0;
    this.announced = 0;
    if (clear) this.state = "off";
  }

  /** Retry button: poll now. */
  retry() {
    if (!this.on) return;
    this.#gen++;
    this.#schedule(0);
  }

  /** Scroll position: distance from the bottom of the box in px. */
  scrolled(distance: number) {
    if (!this.on) return;
    if (distance > NEAR_BOTTOM) {
      this.state = "paused";
    } else {
      this.state = "live";
      this.unseen = 0;
      this.announced = 0;
    }
  }

  /** "Back to live" button. */
  resume() {
    if (!this.on) return;
    this.state = "live";
    this.unseen = 0;
    this.announced = 0;
  }

  /** The card added `n` new lines below the view. */
  added(n: number) {
    if (this.state !== "paused" || n <= 0) return;
    this.unseen += n;
    const now = Date.now();
    if (now - this.#lastAnnounce >= ANNOUNCE_EVERY) {
      this.#lastAnnounce = now;
      this.announced = this.unseen;
    }
  }

  #schedule(ms: number) {
    clearTimeout(this.#timer);
    const gen = this.#gen;
    this.#timer = setTimeout(() => void this.#tick(gen), ms);
  }

  async #tick(gen: number) {
    if (gen !== this.#gen || !this.on) return;
    const every = this.#opts.interval ?? 2000;
    if (this.#tail === null || this.#opts.hidden?.()) {
      this.#schedule(every);
      return;
    }
    try {
      const page = await this.#opts.poll(this.#tail);
      if (gen !== this.#gen) return;
      this.#fails = 0;
      this.lost = false;
      if (page.reset) {
        this.#tail = null;
        this.#opts.onReset();
        return;
      }
      this.#tail = page.tail;
      this.nextDay = page.next_day;
      if (page.lines.length) this.#opts.onLines(page.lines);
      // A full page means more is waiting: poll again at once.
      this.#schedule(page.lines.length >= (this.#opts.limit ?? 200) ? 0 : every);
    } catch {
      if (gen !== this.#gen) return;
      this.#fails++;
      if (this.#fails >= LOST_AFTER) this.lost = true;
      this.#schedule(BACKOFF[Math.min(this.#fails - 1, BACKOFF.length - 1)]);
    }
  }
}
