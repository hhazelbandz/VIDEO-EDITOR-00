"""Chicago Beats Studio theme: dark panels, crimson accent. Pure ttk 'clam' styling (Python 3.8 / Windows 7-8 safe)."""
from tkinter import ttk

BG = "#0B0B0F"
PANEL = "#1A1A1A"
BORDER = "#2A2A2A"
ACCENT = "#DC143C"
ACCENT_HI = "#F0284F"
CYAN = "#00E5FF"
ORANGE = "#FF8C00"
GOLD = "#FFD700"
GREEN = "#2ECC55"
TEXT = "#FFFFFF"
MUTED = "#9A9A9A"

FONT = ("Segoe UI", 11)
FONT_BOLD = ("Segoe UI", 11, "bold")
FONT_HEAD = ("Segoe UI", 14, "bold")
FONT_TITLE = ("Segoe UI", 16, "bold italic")
FONT_SMALL = ("Segoe UI", 9)


def apply_theme(root):
    root.configure(bg=BG)
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except Exception:
        pass
    st.configure(".", background=BG, foreground=TEXT, fieldbackground=PANEL, font=FONT,
                 bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, troughcolor=PANEL,
                 focuscolor=BG)
    st.configure("TFrame", background=BG)
    st.configure("Panel.TFrame", background=PANEL)
    st.configure("TLabel", background=BG, foreground=TEXT)
    st.configure("Muted.TLabel", foreground=MUTED)
    st.configure("Head.TLabel", font=FONT_HEAD)
    st.configure("Brand.TLabel", font=FONT_TITLE, foreground=TEXT)
    st.configure("BrandRed.TLabel", font=FONT_TITLE, foreground=ACCENT)
    st.configure("Status.TLabel", foreground=MUTED, font=FONT_SMALL)
    st.configure("TLabelframe", background=PANEL, bordercolor=ACCENT, relief="solid")
    st.configure("TLabelframe.Label", background=PANEL, foreground=TEXT, font=FONT_HEAD)
    st.configure("TButton", background=PANEL, foreground=TEXT, padding=(10, 5), borderwidth=1, relief="flat")
    st.map("TButton", background=[("active", BORDER), ("pressed", ACCENT)])
    st.configure("Accent.TButton", background=ACCENT, foreground=TEXT, font=FONT_BOLD, padding=(14, 6))
    st.map("Accent.TButton", background=[("active", ACCENT_HI), ("pressed", "#A50F2E")])
    st.configure("TEntry", fieldbackground=PANEL, foreground=TEXT, insertcolor=TEXT, padding=4)
    st.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=TEXT,
                 arrowcolor=TEXT, padding=4)
    st.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)])
    st.configure("TCheckbutton", background=PANEL, foreground=TEXT)
    st.configure("Horizontal.TScale", background=PANEL, troughcolor=BORDER)
    st.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=PANEL, bordercolor=BORDER)
    st.configure("Horizontal.TScrollbar", background=BORDER, troughcolor=BG, arrowcolor=TEXT)
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.font", FONT)
    return st
