"""Independent Tk counter app with fixed JSON test interface. No general OS input."""

import json
import os
import queue
import sys
import threading
import tkinter as tk


def main():
    root = tk.Tk()
    root.title("GENESIS | Laboratório de contagem")
    root.geometry("420x205")
    root.configure(bg="#091526")
    value = tk.IntVar(value=0)
    tk.Label(
        root,
        text="GENESIS    /    BANCADA LOCAL",
        font=("Segoe UI", 11, "bold"),
        bg="#091526",
        fg="#69efce",
    ).pack(pady=(12, 1))
    display = tk.Label(
        root, textvariable=value, font=("Consolas", 36, "bold"), bg="#091526", fg="white"
    )
    display.pack()
    button = tk.Button(
        root,
        text="Adicionar",
        command=lambda: value.set(value.get() + 1),
        bg="#63eac9",
        fg="#091526",
        font=("Segoe UI", 13, "bold"),
        width=19,
        bd=0,
    )
    button.pack(pady=9)
    commands = queue.Queue()

    def reader():
        for line in sys.stdin:
            commands.put(line.strip())
        commands.put("exit")

    def poll():
        try:
            cmd = commands.get_nowait()
        except queue.Empty:
            root.after(20, poll)
            return
        if cmd == "exit":
            root.destroy()
            return
        if cmd == "press":
            button.invoke()
        elif cmd == "undo":
            value.set(max(0, value.get() - 1))
        elif cmd != "read":
            root.destroy()
            return
        root.update_idletasks()
        print(
            json.dumps(
                dict(
                    app="GENESIS LAB",
                    pid=os.getpid(),
                    count=int(display.cget("text")),
                    focused=root.focus_displayof() is not None,
                    dpi=round(root.winfo_fpixels("1i")),
                    bounds=dict(
                        x=root.winfo_rootx(),
                        y=root.winfo_rooty(),
                        width=root.winfo_width(),
                        height=root.winfo_height(),
                    ),
                    elements=[
                        dict(
                            id="add",
                            name=button.cget("text"),
                            role="button",
                            enabled=button.cget("state") == "normal",
                        )
                    ],
                )
            ),
            flush=True,
        )
        root.after(20, poll)

    threading.Thread(target=reader, daemon=True).start()
    root.after(150, poll)
    root.after(120000, root.destroy)
    root.mainloop()


if __name__ == "__main__":
    main()
