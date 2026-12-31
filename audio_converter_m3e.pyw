import os
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

# Audio Converter — Material 3 Expressive inspired UI
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG = "#111318"
SURFACE = "#1B1F27"
SURFACE_HIGH = "#252B35"
TEXT = "#E3E7F0"
MUTED = "#AAB2C0"
OUTLINE = "#3B424F"
SUCCESS = "#A6D8B0"

ACCENTS = {
    "Windows (по умолчанию)": "#0078D4",
    "Синий": "#8AB4F8",
    "Фиолетовый": "#D0BCFF",
    "Зелёный": "#A8DAB5",
    "Розовый": "#F2B8D5",
    "Оранжевый": "#FFB787",
    "Бирюзовый": "#80D8D0",
}

# FFmpeg encoder, muxer, output extension, bitrate support
FORMATS = {
    "MP3":  ("libmp3lame", "mp3",  ".mp3", True),
    "AAC":  ("aac",        "adts", ".aac", True),
    "M4A":  ("aac",        "ipod", ".m4a", True),
    "WAV":  ("pcm_s16le",  "wav",  ".wav", False),
    "FLAC": ("flac",       "flac", ".flac", False),
    "OGG":  ("libvorbis",  "ogg",  ".ogg", True),
    "OPUS": ("libopus",    "ogg",  ".opus", True),
    "AIFF": ("pcm_s16be",  "aiff", ".aiff", False),
    "WMA":  ("wmav2",      "asf",  ".wma", True),
}

INPUT_FORMATS = (
    "M4A, MP3, AAC, WAV, FLAC, OGG, OPUS, WMA, AIFF, "
    "MP4, M4B, CAF, AC3, AMR и другие форматы FFmpeg"
)
BITRATES = [96, 128, 160, 192, 256, 320]

input_files = []
output_folder = ""
is_converting = False
ui_queue = queue.Queue()
accent_color = ACCENTS["Windows (по умолчанию)"]


def get_windows_accent():
    """Read Windows DWM accent colour; use Windows blue if unavailable."""
    if sys.platform != "win32":
        return ACCENTS["Windows (по умолчанию)"]
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\DWM"
        )
        value, _ = winreg.QueryValueEx(key, "ColorizationColor")
        # DWM stores ARGB as 0xAABBGGRR.
        red = value & 0xFF
        green = (value >> 8) & 0xFF
        blue = (value >> 16) & 0xFF
        winreg.CloseKey(key)
        color = f"#{red:02X}{green:02X}{blue:02X}"
        if color.upper() in ("#000000", "#FFFFFF"):
            return ACCENTS["Windows (по умолчанию)"]
        return color
    except Exception:
        return ACCENTS["Windows (по умолчанию)"]


def resource_path(filename):
    """Resolve a bundled resource in both normal Python and PyInstaller builds."""
    root = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, filename)


def find_ffmpeg():
    candidates = []
    base_dir = os.path.dirname(sys.executable if getattr(sys, "frozen", False)
                               else os.path.abspath(__file__))
    candidates.append(os.path.join(base_dir, "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"))
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(getattr(sys, "_MEIPASS", ""), "ffmpeg.exe"))
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return shutil.which("ffmpeg")


def refresh_file_list():
    file_list.delete(0, tk.END)
    for path in input_files:
        file_list.insert(tk.END, os.path.basename(path))
    count_label.configure(text=f"Добавлено файлов: {len(input_files)}")


def add_files():
    selected = filedialog.askopenfilenames(
        title="Выберите аудиофайлы",
        filetypes=[
            ("Аудио и медиа", "*.m4a *.mp3 *.aac *.wav *.flac *.ogg *.opus *.wma *.aiff *.aif *.mp4 *.m4b *.caf *.ac3 *.amr"),
            ("Все файлы", "*.*"),
        ],
    )
    for path in selected:
        if path not in input_files:
            input_files.append(path)
    refresh_file_list()


def remove_selected():
    for index in reversed(file_list.curselection()):
        del input_files[index]
    refresh_file_list()


def clear_files():
    input_files.clear()
    refresh_file_list()


def choose_folder():
    global output_folder
    folder = filedialog.askdirectory(title="Выберите папку для результата")
    if folder:
        output_folder = folder
        folder_label.configure(text=folder, text_color=TEXT)


def set_busy(busy):
    global is_converting
    is_converting = busy
    state = "disabled" if busy else "normal"
    for widget in (add_btn, remove_btn, clear_btn, folder_btn, convert_btn,
                   format_menu, accent_menu):
        widget.configure(state=state)
    # Keep bitrate slider disabled for lossless formats.
    on_format_changed(format_var.get(), preserve_busy=True)
    if busy:
        bitrate_slider.configure(state="disabled")


def start_conversion():
    if is_converting:
        return
    if not input_files:
        messagebox.showwarning("Нет файлов", "Сначала добавьте один или несколько аудиофайлов.")
        return
    if not output_folder:
        messagebox.showwarning("Нет папки", "Выберите папку для сохранения результата.")
        return

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        messagebox.showerror(
            "FFmpeg не найден",
            "Не удалось найти FFmpeg.\n\nУстановите FFmpeg и добавьте его в PATH "
            "или положите ffmpeg.exe рядом с программой."
        )
        return

    selected_files = input_files.copy()
    selected_folder = output_folder
    selected_format = format_var.get()
    selected_bitrate = f"{bitrate_value.get()}k"

    progress.set(0)
    status_label.configure(text="Подготовка к конвертации…", text_color=MUTED)
    set_busy(True)
    threading.Thread(
        target=conversion_worker,
        args=(ffmpeg, selected_files, selected_folder, selected_format, selected_bitrate),
        daemon=True,
    ).start()


def make_unique_output(folder, base, extension, reserved):
    candidate = os.path.join(folder, base + extension)
    number = 2
    while os.path.exists(candidate) or candidate.casefold() in reserved:
        candidate = os.path.join(folder, f"{base}_{number}{extension}")
        number += 1
    reserved.add(candidate.casefold())
    return candidate


def conversion_worker(ffmpeg, sources, folder, format_name, bitrate):
    codec, muxer, extension, uses_bitrate = FORMATS[format_name]
    total = len(sources)
    success = 0
    errors = []
    reserved = set()

    for index, source in enumerate(sources, start=1):
        base = os.path.splitext(os.path.basename(source))[0]
        output_path = make_unique_output(folder, base, extension, reserved)
        ui_queue.put(("status", f"Конвертация {index}/{total}: {os.path.basename(source)}"))

        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-i", source, "-map", "0:a:0", "-vn", "-sn", "-dn",
            "-c:a", codec, "-f", muxer,
        ]
        if uses_bitrate:
            command += ["-b:a", bitrate]
        command.append(output_path)

        try:
            result = subprocess.run(
                command, check=True, stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            success += 1
        except subprocess.CalledProcessError as exc:
            details = exc.stderr.decode("utf-8", errors="replace").strip()
            errors.append(f"{os.path.basename(source)}: {details or 'ошибка FFmpeg'}")
            try:
                if os.path.exists(output_path):
                    os.remove(output_path)
            except OSError:
                pass
        except Exception as exc:
            errors.append(f"{os.path.basename(source)}: {exc}")

        ui_queue.put(("progress", index / total))

    ui_queue.put(("finished", success, total, errors))


def poll_ui_queue():
    try:
        while True:
            item = ui_queue.get_nowait()
            if item[0] == "status":
                status_label.configure(text=item[1], text_color=MUTED)
            elif item[0] == "progress":
                progress.set(item[1])
            elif item[0] == "finished":
                finish_conversion(*item[1:])
    except queue.Empty:
        pass
    app.after(100, poll_ui_queue)


def finish_conversion(success, total, errors):
    set_busy(False)
    progress.set(1)
    status_label.configure(
        text=f"Готово: успешно {success} из {total}",
        text_color=SUCCESS if not errors else MUTED
    )
    summary = f"Успешно конвертировано: {success} из {total}."
    if errors:
        summary += "\n\nОшибки:\n" + "\n\n".join(errors[:5])
        if len(errors) > 5:
            summary += f"\n\nИ ещё ошибок: {len(errors) - 5}."
    messagebox.showinfo("Результат конвертации", summary)


def set_accent(choice):
    global accent_color
    accent_color = get_windows_accent() if choice == "Windows (по умолчанию)" else ACCENTS[choice]
    apply_accent()


def apply_accent():
    # Keep the accent visible and consistent across primary controls.
    for widget in (add_btn, convert_btn):
        widget.configure(fg_color=accent_color, hover_color=accent_color)
    progress.configure(progress_color=accent_color)
    bitrate_slider.configure(progress_color=accent_color, button_color=accent_color,
                             button_hover_color=accent_color)
    format_menu.configure(button_color=accent_color, button_hover_color=accent_color)
    accent_menu.configure(button_color=accent_color, button_hover_color=accent_color)
    file_list.configure(selectbackground=accent_color)


def update_bitrate_label(value=None):
    # Six discrete slider positions, one for each bitrate value.
    index = max(0, min(len(BITRATES) - 1, round(float(bitrate_slider.get()))))
    selected = BITRATES[index]
    bitrate_value.set(selected)
    bitrate_label.configure(text=f"{selected} kbps")


def on_format_changed(choice, preserve_busy=False):
    uses_bitrate = FORMATS[choice][3]
    if uses_bitrate:
        bitrate_slider.configure(state="disabled" if is_converting else "normal")
        bitrate_label.configure(text=f"{bitrate_value.get()} kbps")
        bitrate_hint.configure(text="Битрейт для форматов с потерями.")
    else:
        bitrate_slider.configure(state="disabled")
        bitrate_hint.configure(text="Для WAV / FLAC / AIFF битрейт не применяется.")


# ---------- Main window ----------
app = ctk.CTk()
app.title("Audio Converter")
app.geometry("820x730")
app.minsize(680, 620)
app.configure(fg_color=BG)
try:
    app.iconbitmap(resource_path("AudioConverter.ico"))
except Exception:
    pass
app.grid_columnconfigure(0, weight=1)
app.grid_rowconfigure(2, weight=1)

accent_color = get_windows_accent()

header = ctk.CTkFrame(app, fg_color="transparent")
header.grid(row=0, column=0, sticky="ew", padx=28, pady=(22, 14))
header.grid_columnconfigure(0, weight=1)

ctk.CTkLabel(
    header, text="Audio Converter",
    font=ctk.CTkFont(family="Segoe UI", size=31, weight="bold"),
    text_color=TEXT,
).grid(row=0, column=0, sticky="w")
ctk.CTkLabel(
    header, text="Material 3 Expressive • Конвертация аудио",
    font=ctk.CTkFont(family="Segoe UI", size=13), text_color=MUTED,
).grid(row=1, column=0, sticky="w", pady=(3, 0))

accent_menu = ctk.CTkOptionMenu(
    header, values=list(ACCENTS.keys()), command=set_accent,
    width=190, height=36, corner_radius=18,
    fg_color=accent_color, button_color=accent_color,
    button_hover_color=accent_color, text_color="#101820",
    dropdown_fg_color=SURFACE_HIGH, dropdown_text_color=TEXT,
)
accent_menu.set("Windows (по умолчанию)")
accent_menu.grid(row=0, column=1, rowspan=2, sticky="e")

# Files card
file_card = ctk.CTkFrame(
    app, fg_color=SURFACE, corner_radius=26,
    border_width=1, border_color=OUTLINE,
)
file_card.grid(row=2, column=0, sticky="nsew", padx=28, pady=(0, 14))
file_card.grid_columnconfigure(0, weight=1)
file_card.grid_rowconfigure(1, weight=1)

file_top = ctk.CTkFrame(file_card, fg_color="transparent")
file_top.grid(row=0, column=0, sticky="ew", padx=20, pady=(17, 10))
file_top.grid_columnconfigure(0, weight=1)

heading_box = ctk.CTkFrame(file_top, fg_color="transparent")
heading_box.grid(row=0, column=0, sticky="w")
ctk.CTkLabel(
    heading_box, text="Файлы для конвертации",
    font=ctk.CTkFont(size=16, weight="bold"), text_color=TEXT,
).pack(anchor="w")
ctk.CTkLabel(
    heading_box, text=f"({INPUT_FORMATS})",
    font=ctk.CTkFont(size=10), text_color=MUTED,
    wraplength=560, justify="left",
).pack(anchor="w", pady=(2, 0))

count_label = ctk.CTkLabel(file_top, text="Добавлено файлов: 0", text_color=MUTED)
count_label.grid(row=0, column=1, sticky="e", padx=(8, 0))

list_holder = ctk.CTkFrame(file_card, fg_color=SURFACE_HIGH, corner_radius=18)
list_holder.grid(row=1, column=0, sticky="nsew", padx=20, pady=(0, 12))
list_holder.grid_columnconfigure(0, weight=1)
list_holder.grid_rowconfigure(0, weight=1)

file_list = tk.Listbox(
    list_holder, bg=SURFACE_HIGH, fg=TEXT,
    selectbackground=accent_color, selectforeground="#FFFFFF",
    font=("Segoe UI", 11), relief="flat", borderwidth=0,
    highlightthickness=0, activestyle="none", selectmode=tk.EXTENDED,
)
file_list.grid(row=0, column=0, sticky="nsew", padx=(12, 0), pady=12)
list_scroll = ctk.CTkScrollbar(list_holder, command=file_list.yview)
list_scroll.grid(row=0, column=1, sticky="ns", padx=9, pady=12)
file_list.configure(yscrollcommand=list_scroll.set)

file_actions = ctk.CTkFrame(file_card, fg_color="transparent")
file_actions.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 17))

add_btn = ctk.CTkButton(
    file_actions, text="＋  Добавить файлы", command=add_files,
    height=40, corner_radius=20, fg_color=accent_color,
    hover_color=accent_color, text_color="#101820",
    font=ctk.CTkFont(size=12, weight="bold"),
)
add_btn.pack(side="left")
remove_btn = ctk.CTkButton(
    file_actions, text="Удалить выбранные", command=remove_selected,
    height=40, corner_radius=20, fg_color=SURFACE_HIGH,
    hover_color="#343C49", text_color=TEXT,
    border_width=1, border_color=OUTLINE,
)
remove_btn.pack(side="left", padx=(9, 0))
clear_btn = ctk.CTkButton(
    file_actions, text="Очистить", command=clear_files,
    height=40, corner_radius=20, fg_color="transparent",
    hover_color="#343C49", text_color=MUTED,
)
clear_btn.pack(side="left", padx=(9, 0))

# Output settings: format selector on the left, bitrate slider on the right.
settings_card = ctk.CTkFrame(
    app, fg_color=SURFACE, corner_radius=26,
    border_width=1, border_color=OUTLINE,
)
settings_card.grid(row=3, column=0, sticky="ew", padx=28, pady=(0, 14))
settings_card.grid_columnconfigure((0, 1), weight=1)

ctk.CTkLabel(
    settings_card, text="Параметры вывода",
    font=ctk.CTkFont(size=16, weight="bold"), text_color=TEXT,
).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(16, 12))

format_box = ctk.CTkFrame(settings_card, fg_color="transparent")
format_box.grid(row=1, column=0, sticky="ew", padx=(20, 12), pady=(0, 12))
ctk.CTkLabel(format_box, text="Выходной формат", text_color=MUTED).pack(anchor="w", pady=(0, 6))
format_var = tk.StringVar(value="MP3")
format_menu = ctk.CTkOptionMenu(
    format_box, variable=format_var, values=list(FORMATS.keys()),
    command=on_format_changed, width=150, height=40, corner_radius=20,
    fg_color=SURFACE_HIGH, button_color=accent_color,
    button_hover_color=accent_color, text_color=TEXT,
    dropdown_fg_color=SURFACE_HIGH, dropdown_text_color=TEXT,
)
format_menu.pack(anchor="w")

bitrate_box = ctk.CTkFrame(settings_card, fg_color="transparent")
bitrate_box.grid(row=1, column=1, sticky="ew", padx=(12, 20), pady=(0, 12))
bitrate_box.grid_columnconfigure(0, weight=1)
bitrate_header = ctk.CTkFrame(bitrate_box, fg_color="transparent")
bitrate_header.grid(row=0, column=0, sticky="ew")
ctk.CTkLabel(bitrate_header, text="Битрейт", text_color=MUTED).pack(side="left")
bitrate_value = tk.IntVar(value=192)
bitrate_label = ctk.CTkLabel(
    bitrate_header, text="192 kbps", text_color=TEXT,
    font=ctk.CTkFont(size=13, weight="bold"),
)
bitrate_label.pack(side="right")

bitrate_slider = ctk.CTkSlider(
    bitrate_box, from_=0, to=5, number_of_steps=5,
    command=update_bitrate_label, height=20,
    progress_color=accent_color, button_color=accent_color,
    button_hover_color=accent_color,
)
bitrate_slider.grid(row=1, column=0, sticky="ew", padx=10, pady=(9, 0))
bitrate_slider.set(3)

# Each bitrate caption has its own equal-width cell, aligned with a slider stop.
bitrate_ticks = ctk.CTkFrame(bitrate_box, fg_color="transparent")
bitrate_ticks.grid(row=2, column=0, sticky="ew", padx=10, pady=(3, 0))
for tick_index, tick_value in enumerate(BITRATES):
    bitrate_ticks.grid_columnconfigure(tick_index, weight=1, uniform="bitrate_ticks")
    ctk.CTkLabel(
        bitrate_ticks, text=str(tick_value),
        text_color=MUTED, font=ctk.CTkFont(size=10),
        anchor="center",
    ).grid(row=0, column=tick_index, sticky="ew")
bitrate_hint = ctk.CTkLabel(
    settings_card, text="Битрейт для форматов с потерями.",
    text_color=MUTED, font=ctk.CTkFont(size=10),
)
bitrate_hint.grid(row=2, column=0, columnspan=2, sticky="w", padx=20, pady=(0, 8))

folder_row = ctk.CTkFrame(settings_card, fg_color="transparent")
folder_row.grid(row=3, column=0, columnspan=2, sticky="ew", padx=20, pady=(0, 16))
folder_row.grid_columnconfigure(1, weight=1)
folder_btn = ctk.CTkButton(
    folder_row, text="Папка сохранения", command=choose_folder,
    height=38, corner_radius=19, fg_color=SURFACE_HIGH,
    hover_color="#343C49", text_color=TEXT,
    border_width=1, border_color=OUTLINE, width=160,
)
folder_btn.grid(row=0, column=0, sticky="w")
folder_label = ctk.CTkLabel(
    folder_row, text="Папка не выбрана", text_color=MUTED, anchor="w",
)
folder_label.grid(row=0, column=1, sticky="ew", padx=(12, 0))

# Fixed bottom action area.
bottom = ctk.CTkFrame(app, fg_color="transparent")
bottom.grid(row=4, column=0, sticky="ew", padx=28, pady=(0, 22))
bottom.grid_columnconfigure(0, weight=1)
status_label = ctk.CTkLabel(
    bottom, text="Готов к конвертации", text_color=MUTED, anchor="w",
)
status_label.grid(row=0, column=0, sticky="ew", pady=(0, 6))
progress = ctk.CTkProgressBar(
    bottom, height=8, corner_radius=4,
    fg_color=SURFACE_HIGH, progress_color=accent_color,
)
progress.grid(row=1, column=0, sticky="ew", pady=(0, 14))
progress.set(0)
convert_btn = ctk.CTkButton(
    bottom, text="Конвертировать",
    command=start_conversion, height=50, corner_radius=25,
    fg_color=accent_color, hover_color=accent_color,
    text_color="#101820",
    font=ctk.CTkFont(size=14, weight="bold"),
)
convert_btn.grid(row=2, column=0, sticky="ew")

on_format_changed("MP3")
app.after(100, poll_ui_queue)
app.mainloop()
