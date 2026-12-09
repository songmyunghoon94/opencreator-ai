"""Local Tkinter front end for the OpenCreator AI production CLI."""
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading


def build_command(visuals, values):
    """Build argument list without shell interpolation."""
    if not visuals or not values.get("narration") or not values.get("output_dir"):
        raise ValueError("Select visual files, narration and a new output directory.")
    if values.get("auto_align") and (values.get("subtitles") or values.get("word_times")):
        raise ValueError("Choose automatic alignment or existing subtitles, not both.")
    if not values.get("auto_align") and values.get("reference"):
        raise ValueError("Reference text requires automatic alignment.")
    if values.get("word_times") and not values.get("subtitles"):
        raise ValueError("Word times require subtitles.")
    args = [sys.executable, str(Path(__file__).with_name("produce.py")),
            "--visuals", *[str(Path(p).resolve()) for p in visuals],
            "--narration", str(Path(values["narration"]).resolve()),
            "--output-dir", str(Path(values["output_dir"]).resolve())]
    for key in ("preset", "scene_seconds", "fit", "short_video", "font_size",
                "subtitle_position", "outline", "font", "target_lufs", "music_db"):
        if values.get(key) not in (None, ""):
            args += ["--" + key.replace("_", "-"), str(values[key])]
    for key in ("subtitles", "word_times", "reference", "music"):
        if values.get(key):
            args += ["--" + key.replace("_", "-"), str(Path(values[key]).resolve())]
    if values.get("normalize"):
        args.append("--normalize")
    if values.get("auto_align"):
        args.append("--auto-align")
        for key in ("language", "model", "retry_model", "device", "batch_size"):
            if values.get(key) not in (None, "", "auto"):
                args += ["--" + key.replace("_", "-"), str(values[key])]
    return args


def main(smoke=False):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    root = tk.Tk()
    root.title("OpenCreator AI — Local Video Production")
    root.geometry("880x820")
    smoke_exit = []
    panel = ttk.Frame(root, padding=12)
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(1, weight=1)
    variables = {}
    messages = queue.Queue()
    running = False

    ttk.Label(panel, text="Visual clips — order matters").grid(row=0, column=0, sticky="w")
    clips = tk.Listbox(panel, height=6, exportselection=False)
    clips.grid(row=1, column=0, columnspan=2, sticky="ew")

    def add():
        for path in filedialog.askopenfilenames(filetypes=[
            ("Media", "*.png *.jpg *.jpeg *.ppm *.bmp *.mp4 *.mov *.mkv *.webm *.avi *.m4v"),
            ("All files", "*")]):
            clips.insert("end", path)

    def remove():
        for index in reversed(clips.curselection()):
            clips.delete(index)

    def move(delta):
        selected = clips.curselection()
        if len(selected) != 1:
            return
        i = selected[0]
        j = i + delta
        if 0 <= j < clips.size():
            value = clips.get(i)
            clips.delete(i)
            clips.insert(j, value)
            clips.selection_set(j)

    bar = ttk.Frame(panel)
    bar.grid(row=2, column=0, columnspan=2, sticky="w")
    for text, action in (("Add clips", add), ("Remove", remove),
                         ("Move up", lambda: move(-1)), ("Move down", lambda: move(1))):
        ttk.Button(bar, text=text, command=action).pack(side="left", padx=2)
    row = 3

    def field(key, label, default="", choices=None, file=False, output=False):
        nonlocal row
        value = tk.StringVar(value=default)
        variables[key] = value
        ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8))
        holder = ttk.Frame(panel)
        holder.grid(row=row, column=1, sticky="ew", pady=1)
        holder.columnconfigure(0, weight=1)
        if choices:
            widget = ttk.Combobox(holder, textvariable=value, values=choices, state="readonly")
        else:
            widget = ttk.Entry(holder, textvariable=value)
        widget.grid(row=0, column=0, sticky="ew")
        if file or output:
            def browse():
                if output:
                    parent = filedialog.askdirectory(title="Choose parent folder")
                    path = str(Path(parent) / "opencreator-output") if parent else ""
                else:
                    path = filedialog.askopenfilename()
                if path:
                    value.set(path)
            ttk.Button(holder, text="Browse", command=browse).grid(row=0, column=1, padx=3)
        row += 1

    for key, label in (("narration", "Narration audio"), ("music", "Background music (optional)"),
                       ("subtitles", "Existing SRT (optional)"), ("word_times", "Word times CSV (optional)"),
                       ("reference", "Original narration TXT (auto-align only)")):
        field(key, label, file=True)
    field("output_dir", "New output directory", output=True)
    field("preset", "Video preset", "shorts", ["shorts", "landscape"])
    field("scene_seconds", "Scene seconds (blank = equal)", "10")
    field("fit", "Image fit", "contain", ["contain", "cover"])
    field("short_video", "Short clips", "freeze", ["freeze", "loop"])
    field("font_size", "Subtitle size", "70")
    field("subtitle_position", "Subtitle vertical percent", "60")
    field("outline", "Subtitle outline", "3")
    field("font", "Subtitle font", "Malgun Gothic" if os.name == "nt" else "sans-serif")
    field("target_lufs", "Narration target LUFS", "-21")
    field("music_db", "Music relative target dB", "-20")
    field("language", "Speech language", "ko", ["auto", "ko", "en", "es"])
    field("model", "WhisperX model", "small", ["tiny", "base", "small", "medium", "large-v3"])
    field("retry_model", "Retry model (optional)", "medium", ["", "medium", "large-v3"])
    field("device", "Speech device", "cpu", ["cpu", "cuda"])
    field("batch_size", "WhisperX batch size", "4")
    opts = ttk.Frame(panel)
    opts.grid(row=row, column=0, columnspan=2, sticky="w")
    row += 1
    for key, label in (("normalize", "Normalize narration"), ("auto_align", "Generate captions with WhisperX")):
        variables[key] = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text=label, variable=variables[key]).pack(side="left", padx=4)

    log = tk.Text(panel, height=8, wrap="word")
    log.grid(row=row + 1, column=0, columnspan=2, sticky="nsew")
    panel.rowconfigure(row + 1, weight=1)

    def worker(command):
        try:
            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding="utf-8", errors="replace", env=env) as proc:
                for line in proc.stdout:
                    messages.put(("log", line))
                messages.put(("done", proc.wait()))
        except Exception as exc:
            messages.put(("log", str(exc) + "\n"))
            messages.put(("done", 2))

    def run():
        nonlocal running
        try:
            command = build_command(clips.get(0, "end"), {k: v.get() for k, v in variables.items()})
            if Path(variables["output_dir"].get()).exists():
                raise ValueError("Choose an output directory that does not exist yet.")
        except ValueError as exc:
            messagebox.showerror("Input error", str(exc))
            return
        running = True
        start.configure(state="disabled")
        log.delete("1.0", "end")
        log.insert("end", "Production started; final visual/audio review is required.\n")
        threading.Thread(target=worker, args=(command,), daemon=True).start()

    def poll():
        nonlocal running
        try:
            while True:
                kind, value = messages.get_nowait()
                if kind == "log":
                    log.insert("end", value)
                    log.see("end")
                else:
                    running = False
                    start.configure(state="normal")
                    log.insert("end", f"\nExit code: {value}. Check production_report.json.\n")
                    log.see("end")
        except queue.Empty:
            pass
        root.after(100, poll)

    def close():
        if running:
            messagebox.showinfo("Production running", "Close after the current production finishes.")
        else:
            root.destroy()

    start = ttk.Button(panel, text="Produce video", command=run)
    start.grid(row=row, column=0, columnspan=2, sticky="ew", pady=4)
    root.protocol("WM_DELETE_WINDOW", close)
    root.after(100, poll)
    if smoke:
        # Exercise actual Tk widgets and event loop; no media or display interaction required.
        def exercise():
            try:
                clips.insert('end', 'first.png', 'second.mp4')
                clips.selection_set(1)
                move(-1)
                assert clips.get(0, 'end') == ('second.mp4', 'first.png')
                remove()
                assert clips.get(0, 'end') == ('first.png',)
                variables['narration'].set('voice.wav')
                variables['output_dir'].set('smoke-output')
                variables['auto_align'].set(True)
                args = build_command(clips.get(0, 'end'), {k: v.get() for k, v in variables.items()})
                assert '--auto-align' in args and '--retry-model' in args
                root.update_idletasks()
                assert root.winfo_exists() and start.winfo_ismapped()
                smoke_exit.append(0)
            except Exception as exc:
                print(f'GUI smoke test failed: {exc}', file=sys.stderr)
                smoke_exit.append(1)
            finally:
                root.destroy()
        root.after(200, exercise)
    root.mainloop()
    if smoke:
        if smoke_exit == [0]:
            print('GUI_SMOKE_PASS')
            return 0
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(smoke="--smoke-test" in sys.argv))
