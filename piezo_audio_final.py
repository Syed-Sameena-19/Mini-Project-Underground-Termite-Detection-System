import serial, sounddevice as sd, numpy as np
import threading, collections, wave, time, os, csv
from scipy import signal
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

# ================== SETTINGS ==================
PORT = "COM3"          # change to your Arduino port
BAUD = 115200
RATE = 8000            # must match the Arduino sample rate (SAMPLE_US = 125)
VOLUME = 2.0           # playback gain (change live with Up/Down arrow keys)
PLOT_SECONDS = 2       # time span shown on the waveform graph

# --- noise cancellation: only this frequency band is kept ---
BAND_LOW = 100         # Hz  - vibrations below this are removed (table rumble, footsteps)
BAND_HIGH = 2000       # Hz  - vibrations above this are removed (voices, hiss). Must be < 4000
MAINS_HZ = 50          # India mains hum; it and its harmonics are notched out (0 = off)
GATE_LEVEL = 3         # sound below this level is muted (0 = off). Raise to mute more noise
GATE_HOLD = 0.05       # seconds the gate stays open after a vibration
FILTER_ON = True       # start with the filter on (toggle with the H key)

EVENT_THRESHOLD = 40   # burst detection level (0-127)
EVENT_GAP = 0.3        # seconds of quiet that end a burst
# ==============================================

START = time.strftime("%Y%m%d_%H%M%S")
RAW_WAV = f"piezo_{START}_raw.wav"
FILT_WAV = f"piezo_{START}_filtered.wav"
PNG_FILE = f"piezo_{START}_graph.png"
CSV_FILE = f"piezo_{START}_events.csv"

# Stop matplotlib's default shortcuts from clashing with ours
plt.rcParams["keymap.save"] = []
plt.rcParams["keymap.home"] = []

ser = serial.Serial(PORT, BAUD)
buf = collections.deque(maxlen=RATE * 2)                          # playback buffer
plot_buf = collections.deque([0.0] * (RATE * PLOT_SECONDS),
                             maxlen=RATE * PLOT_SECONDS)          # graph buffer
recorded = bytearray()                                            # raw data for the raw WAV
filtered_rec = []                                                 # filtered data for the filtered WAV

# ---------- Band-pass + mains-hum notch filter ----------
def make_filter():
    parts = [signal.butter(4, [BAND_LOW, BAND_HIGH], btype="band", fs=RATE, output="sos")]
    if MAINS_HZ:
        for k in (1, 2, 3):              # 50, 100, 150 Hz (the strong hum components)
            f = MAINS_HZ * k
            if f < RATE / 2 - 100:
                b, a = signal.iirnotch(f, 30, fs=RATE)
                parts.append(signal.tf2sos(b, a))
    return np.vstack(parts)

SOS = make_filter()
zi = np.zeros((SOS.shape[0], 2))
reset_filter = False
gate_open_until = 0.0

def clean(x):
    """band-pass + notch + noise gate on a block of samples"""
    global zi, reset_filter, gate_open_until
    if reset_filter:
        zi = np.zeros((SOS.shape[0], 2))
        reset_filter = False
    y, zi = signal.sosfilt(SOS, x, zi=zi)
    if GATE_LEVEL > 0:
        now = time.time()
        if np.max(np.abs(y)) >= GATE_LEVEL:
            gate_open_until = now + GATE_HOLD
        if now > gate_open_until:
            y = np.zeros_like(y)
    return y

# ---------- Event logging ----------
csv_file = open(CSV_FILE, "w", newline="")
csv_writer = csv.writer(csv_file)
csv_writer.writerow(["date_time", "duration_s", "peak"])
csv_file.flush()

event_times = []       # timestamps of finished events
in_event = False
event_start = 0.0
event_peak = 0.0
last_loud = 0.0

def reader():
    global in_event, event_start, event_peak, last_loud
    while True:
        data = ser.read(ser.in_waiting or 1)
        recorded.extend(data)
        x = np.frombuffer(data, dtype=np.uint8).astype(np.float64) - 128
        y = clean(x) if FILTER_ON else x
        filtered_rec.append(np.asarray(y, dtype=np.float32))
        yl = y.tolist()
        buf.extend(yl)
        plot_buf.extend(yl)

        now = time.time()
        peak = float(np.max(np.abs(y)))
        if peak > EVENT_THRESHOLD:
            if not in_event:
                in_event = True
                event_start = now
                event_peak = peak
            else:
                event_peak = max(event_peak, peak)
            last_loud = now
        elif in_event and now - last_loud > EVENT_GAP:
            in_event = False
            event_times.append(event_start)
            csv_writer.writerow([
                time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(event_start)),
                round(last_loud - event_start, 2),
                round(event_peak, 1),
            ])
            csv_file.flush()

def callback(outdata, frames, time_info, status):
    n = min(frames, len(buf))
    samples = np.array([buf.popleft() for _ in range(n)], dtype=np.float32)
    outdata[:, 0] = 0
    outdata[:n, 0] = np.clip(samples / 128 * VOLUME, -1, 1)

threading.Thread(target=reader, daemon=True).start()

print("Buffering...")
while len(buf) < RATE // 4:
    time.sleep(0.01)

# ---------- Graph setup ----------
fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(10, 8))
t = np.linspace(-PLOT_SECONDS, 0, RATE * PLOT_SECONDS)
(line1,) = ax1.plot(t, np.zeros_like(t), lw=0.7)
ax1.set_ylim(-130, 130)
ax1.set_xlim(-PLOT_SECONDS, 0)
ax1.set_xlabel("Seconds")
ax1.set_ylabel("Amplitude")

N = 1024
freqs = np.fft.rfftfreq(N, 1 / RATE)
(line2,) = ax2.plot(freqs, np.zeros_like(freqs), lw=0.8, color="tab:orange")
ax2.axvspan(BAND_LOW, BAND_HIGH, color="green", alpha=0.12)     # kept frequency band
ax2.set_xlim(0, RATE / 2)
ax2.set_ylim(0, 2)
ax2.set_title(f"Frequency spectrum (green = kept band {BAND_LOW}-{BAND_HIGH} Hz)")
ax2.set_xlabel("Frequency (Hz)")
ax2.set_ylabel("Strength")

LEVEL_POINTS = 400                         # 400 x 50 ms = last 20 seconds
level_hist = collections.deque([0.0] * LEVEL_POINTS, maxlen=LEVEL_POINTS)
level_t = np.linspace(-LEVEL_POINTS * 0.05, 0, LEVEL_POINTS)
(line3,) = ax3.plot(level_t, np.zeros(LEVEL_POINTS), lw=0.8, color="tab:blue", label="signal level")
ax3.axhline(EVENT_THRESHOLD, color="red", ls="--", label="event threshold")
noise_line = ax3.axhline(0, color="gray", ls=":", label="room noise")
ax3.set_xlim(level_t[0], 0)
ax3.set_ylim(0, EVENT_THRESHOLD * 1.5)
ax3.set_title("Signal vs room noise (events count when the line crosses red)")
ax3.set_xlabel("Seconds")
ax3.set_ylabel("Peak level")
ax3.legend(loc="upper left", fontsize=8)
fig.tight_layout()

def update(_):
    try:
        data = np.array(plot_buf, dtype=np.float32)
    except RuntimeError:          # buffer changed while copying, skip this frame
        return line1, line2
    line1.set_ydata(data)
    seg = data[-N:] * np.hanning(N)
    spec = np.abs(np.fft.rfft(seg)) / N * 20
    line2.set_ydata(spec)
    ax2.set_ylim(0, max(2, spec.max() * 1.2))       # rescales itself every frame

    level_hist.append(float(np.max(np.abs(data[-RATE // 20:]))))
    lv = np.array(level_hist)
    line3.set_ydata(lv)
    noise = float(np.median(lv))
    noise_line.set_ydata([noise, noise])
    ax3.set_ylim(0, max(EVENT_THRESHOLD * 1.5, lv.max() * 1.1))

    now = time.time()
    last_min = sum(1 for e in list(event_times) if now - e <= 60)
    status = "EVENT" if in_event else "LISTENING"
    ax1.set_title(
        f"{status} | Noise filter {'ON' if FILTER_ON else 'OFF'} | Volume x{VOLUME:.1f} | "
        f"Events last minute: {last_min} | Total: {len(event_times)}",
        fontsize=10,
        color="red" if in_event else "black",
    )
    return line1, line2, line3

def on_key(event):
    global VOLUME, FILTER_ON, reset_filter
    if event.key == "up":
        VOLUME = min(VOLUME * 1.25, 20)
    elif event.key == "down":
        VOLUME = max(VOLUME / 1.25, 0.1)
    elif event.key == "h":
        FILTER_ON = not FILTER_ON
        reset_filter = True
    elif event.key == "s":
        name = time.strftime("piezo_snapshot_%H%M%S.png")
        fig.savefig(name, dpi=150)
        print("Snapshot saved:", os.path.abspath(name))

def on_close(event):
    fig.savefig(PNG_FILE, dpi=150)
    print("Graph saved to:", os.path.abspath(PNG_FILE))

fig.canvas.mpl_connect("key_press_event", on_key)
fig.canvas.mpl_connect("close_event", on_close)

ani = FuncAnimation(fig, update, interval=50, blit=False, cache_frame_data=False)

print("Playing and plotting. Close the graph window to stop and save.")
print("Keys: Up/Down = volume | H = noise filter on/off | S = save graph snapshot")
with sd.OutputStream(samplerate=RATE, channels=1, callback=callback, blocksize=512):
    plt.show()

# ---------- Save everything after the window is closed ----------
csv_file.close()
with wave.open(RAW_WAV, "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(1)            # 8-bit unsigned
    w.setframerate(RATE)
    w.writeframes(bytes(recorded))   # raw (unfiltered) recording

if filtered_rec:
    f = np.concatenate(filtered_rec)
    f16 = np.clip(f * 256 * 2, -32767, 32767).astype(np.int16)   # x2 louder so quiet vibrations are audible
    with wave.open(FILT_WAV, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)        # 16-bit
        w.setframerate(RATE)
        w.writeframes(f16.tobytes())

print("Raw recording saved to:     ", os.path.abspath(RAW_WAV))
print("Filtered recording saved to:", os.path.abspath(FILT_WAV))
print("Events saved to:            ", os.path.abspath(CSV_FILE))
print("Total events detected:", len(event_times))
