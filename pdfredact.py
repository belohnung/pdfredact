#!/usr/bin/env python3
"""
PDF Redactor - A simple GUI tool for selectively redacting text and images in PDFs.

Usage:
    python pdfredact.py [file.pdf]

Modes:
    Text Select  - Click on text spans to toggle redaction. Hover previews the span.
    Rectangle    - Click and drag to draw a redaction box over any area (images, etc).

Redactions are previewed as semi-transparent overlays. Click "Apply Redactions" to
permanently remove the underlying content. Only selected areas are removed — all
other text and images remain intact.

Dependencies:
    pip install PyMuPDF Pillow
"""

__version__ = "0.1.0"

import os
import sys
import fitz  # PyMuPDF
from tkinter import *
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk


def pdf_to_canvas(rect, zoom):
    """Convert a fitz.Rect in PDF coordinates to canvas pixels."""
    return fitz.Rect(
        rect.x0 * zoom,
        rect.y0 * zoom,
        rect.x1 * zoom,
        rect.y1 * zoom,
    )


def canvas_to_pdf(rect, zoom):
    """Convert canvas pixel coordinates to a fitz.Rect in PDF points."""
    return fitz.Rect(
        rect.x0 / zoom,
        rect.y0 / zoom,
        rect.x1 / zoom,
        rect.y1 / zoom,
    )


class PDFRedactorApp:
    """Tkinter application for selective PDF redaction."""

    def __init__(self, root):
        self.root = root
        self.root.title("PDF Redactor")
        self.root.geometry("1100x800")
        self.root.minsize(700, 500)

        self.doc = None
        self.file_path = None
        self.current_page = 0
        self.zoom = 1.5

        # Redaction marks: { page_number: [(fitz.Rect, mark_type), ...] }
        self.redactions = {}

        self.mode = "text"          # "text" or "rect"
        self.rect_start = None
        self.hover_span_idx = None  # index into _current_spans

        self._current_spans = []
        self._photo = None          # prevent GC of PhotoImage

        self._build_menu()
        self._build_toolbar()
        self._build_canvas()
        self._build_status_bar()
        self._bind_keys()

        if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
            self._load_pdf(sys.argv[1])

    def _build_menu(self):
        menubar = Menu(self.root)

        file_menu = Menu(menubar, tearoff=0)
        file_menu.add_command(label="Open…", command=self.open_pdf, accelerator="Ctrl+O")
        file_menu.add_command(label="Save As…", command=self.save_pdf, accelerator="Ctrl+S")
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.quit)
        menubar.add_cascade(label="File", menu=file_menu)

        edit_menu = Menu(menubar, tearoff=0)
        edit_menu.add_command(label="Undo Last on Page", command=self.undo_redaction, accelerator="Ctrl+Z")
        edit_menu.add_command(label="Clear Page Redactions", command=self.clear_page_redactions)
        edit_menu.add_command(label="Clear All Redactions", command=self.clear_all_redactions)
        menubar.add_cascade(label="Edit", menu=edit_menu)

        self.root.config(menu=menubar)

    def _build_toolbar(self):
        bar = Frame(self.root, bd=1, relief=RAISED, bg="#f0f0f0")
        bar.pack(side=TOP, fill=X)

        # --- Mode buttons ---
        self.text_btn = Button(
            bar, text="Aa  Text", width=10, bd=2,
            command=lambda: self.set_mode("text"), relief=SUNKEN,
        )
        self.text_btn.pack(side=LEFT, padx=4, pady=4)

        self.rect_btn = Button(
            bar, text="▭  Rect", width=10, bd=2,
            command=lambda: self.set_mode("rect"), relief=RAISED,
        )
        self.rect_btn.pack(side=LEFT, padx=4, pady=4)

        self._sep(bar)

        # --- Apply ---
        self.apply_btn = Button(
            bar, text="Apply Redactions", bg="#c0392b", fg="white",
            font=("TkDefaultFont", 9, "bold"),
            command=self.apply_redactions, padx=10,
        )
        self.apply_btn.pack(side=LEFT, padx=4, pady=4)

        self._sep(bar)

        # --- Navigation ---
        Button(bar, text="◀", width=3, command=self.prev_page).pack(side=LEFT, padx=2, pady=4)
        self.page_label = Label(bar, text="— / —", width=10, anchor=CENTER)
        self.page_label.pack(side=LEFT, padx=2)
        Button(bar, text="▶", width=3, command=self.next_page).pack(side=LEFT, padx=2, pady=4)

        self._sep(bar)

        # --- Zoom ---
        Button(bar, text="−", width=3, command=lambda: self.change_zoom(-0.25)).pack(side=LEFT, padx=2, pady=4)
        self.zoom_label = Label(bar, text="150%", width=5, anchor=CENTER)
        self.zoom_label.pack(side=LEFT, padx=2)
        Button(bar, text="+", width=3, command=lambda: self.change_zoom(0.25)).pack(side=LEFT, padx=2, pady=4)

    @staticmethod
    def _sep(parent):
        Frame(parent, width=2, bg="#cccccc").pack(side=LEFT, fill=Y, padx=6, pady=5)

    def _build_canvas(self):
        frame = Frame(self.root)
        frame.pack(fill=BOTH, expand=True)

        self.canvas = Canvas(frame, bg="#5a5a5a", highlightthickness=0)
        h_sb = Scrollbar(frame, orient=HORIZONTAL, command=self.canvas.xview)
        v_sb = Scrollbar(frame, orient=VERTICAL, command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=h_sb.set, yscrollcommand=v_sb.set)

        v_sb.pack(side=RIGHT, fill=Y)
        h_sb.pack(side=BOTTOM, fill=X)
        self.canvas.pack(side=LEFT, fill=BOTH, expand=True)

        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Motion>", self.on_motion)

    def _build_status_bar(self):
        self.status_var = StringVar(value="Open a PDF to begin")
        Label(
            self.root, textvariable=self.status_var,
            bd=1, relief=SUNKEN, anchor=W, padx=6,
        ).pack(side=BOTTOM, fill=X)

    def _bind_keys(self):
        self.root.bind("<Control-o>", lambda _: self.open_pdf())
        self.root.bind("<Control-s>", lambda _: self.save_pdf())
        self.root.bind("<Control-z>", lambda _: self.undo_redaction())
        self.root.bind("<Left>", lambda _: self.prev_page())
        self.root.bind("<Right>", lambda _: self.next_page())
        self.root.bind("<Prior>", lambda _: self.prev_page())   # Page Up
        self.root.bind("<Next>", lambda _: self.next_page())    # Page Down

    def open_pdf(self):
        path = filedialog.askopenfilename(
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")],
        )
        if path:
            self._load_pdf(path)

    def _load_pdf(self, path):
        try:
            self.doc = fitz.open(path)
        except Exception as exc:
            messagebox.showerror("Error", f"Cannot open PDF:\n{exc}")
            return
        self.file_path = path
        self.current_page = 0
        self.redactions.clear()
        self._render_page()
        self._update_status()

    def save_pdf(self):
        if not self.doc:
            messagebox.showinfo("Info", "No document open.")
            return

        total = sum(len(v) for v in self.redactions.values())
        if total > 0:
            answer = messagebox.askyesnocancel(
                "Unapplied Redactions",
                f"You have {total} unapplied redaction mark(s).\n\n"
                "Yes — apply redactions, then save\n"
                "No  — save without applying redactions\n"
                "Cancel — abort",
            )
            if answer is None:      # Cancel
                return
            if answer is True:      # Yes
                self._apply_all_redactions()

        default_name = "redacted_" + os.path.basename(self.file_path) if self.file_path else "redacted.pdf"
        path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf")],
            initialfile=default_name,
        )
        if not path:
            return
        try:
            self.doc.save(path, garbage=4, deflate=True)
            self._update_status(f"Saved -> {path}")
        except Exception as exc:
            messagebox.showerror("Error", f"Cannot save PDF:\n{exc}")

    def _render_page(self):
        """Render the current page onto the canvas."""
        if not self.doc:
            return
        self.canvas.delete("all")

        page = self.doc[self.current_page]
        mat = fitz.Matrix(self.zoom, self.zoom)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        self._photo = ImageTk.PhotoImage(img)

        self.canvas.create_image(0, 0, anchor=NW, image=self._photo, tags="page")
        self.canvas.configure(scrollregion=(-15, -15, pix.width + 15, pix.height + 15))

        self._cache_text_spans()
        self._draw_redaction_overlays()

        self.page_label.config(text=f"{self.current_page + 1} / {len(self.doc)}")

    def _cache_text_spans(self):
        """Build a list of text spans with bounding boxes for hit testing."""
        page = self.doc[self.current_page]
        spans = []
        td = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)
        for block in td["blocks"]:
            if block["type"] != 0:
                continue
            for line in block["lines"]:
                for span in line["spans"]:
                    spans.append({
                        "bbox": fitz.Rect(span["bbox"]),
                        "text": span["text"],
                        "size": span["size"],
                        "font": span["font"],
                    })
        self._current_spans = spans

    def _draw_redaction_overlays(self):
        """Redraw all redaction preview rectangles for the current page."""
        self.canvas.delete("redaction")
        for rect, _ in self.redactions.get(self.current_page, []):
            cr = pdf_to_canvas(rect, self.zoom)
            self.canvas.create_rectangle(
                cr.x0, cr.y0, cr.x1, cr.y1,
                fill="black", stipple="gray50",
                outline="#e74c3c", width=2,
                tags="redaction",
            )

    def on_click(self, event):
        if not self.doc:
            return
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)

        if self.mode == "text":
            self._text_click(cx, cy)
        else:
            self.rect_start = (cx, cy)

    def on_drag(self, event):
        if not self.doc or self.mode != "rect" or not self.rect_start:
            return
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        self.canvas.delete("temp_rect")
        self.canvas.create_rectangle(
            self.rect_start[0], self.rect_start[1], cx, cy,
            outline="#e74c3c", width=2, dash=(5, 3),
            tags="temp_rect",
        )

    def on_release(self, event):
        if not self.doc or self.mode != "rect" or not self.rect_start:
            return
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        cr = fitz.Rect(self.rect_start[0], self.rect_start[1], cx, cy)
        pr = canvas_to_pdf(cr, self.zoom)

        if pr.width > 3 and pr.height > 3:
            self.redactions.setdefault(self.current_page, []).append((pr, "rect"))

        self.canvas.delete("temp_rect")
        self.rect_start = None
        self._draw_redaction_overlays()
        self._update_status()

    def on_motion(self, event):
        """Highlight the text span under the cursor (text mode only)."""
        if not self.doc or self.mode != "text":
            self.canvas.delete("hover")
            self.hover_span_idx = None
            return

        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        px, py = cx / self.zoom, cy / self.zoom

        found_idx = None
        for i, sp in enumerate(self._current_spans):
            bb = sp["bbox"]
            padded = fitz.Rect(bb.x0 - 2, bb.y0 - 2, bb.x1 + 2, bb.y1 + 2)
            if padded.contains(fitz.Point(px, py)):
                found_idx = i
                break

        if found_idx == self.hover_span_idx:
            return  # nothing changed

        self.canvas.delete("hover")
        self.hover_span_idx = found_idx

        if found_idx is not None:
            sp = self._current_spans[found_idx]
            cr = pdf_to_canvas(sp["bbox"], self.zoom)
            self.canvas.create_rectangle(
                cr.x0 - 1, cr.y0 - 1, cr.x1 + 1, cr.y1 + 1,
                fill="", outline="#2980b9", width=2, dash=(3, 2),
                tags="hover",
            )
            self._update_status(f"Click to redact: \"{sp['text'][:60]}\"")

    def _text_click(self, cx, cy):
        """Toggle a redaction mark on the text span under the cursor."""
        px, py = cx / self.zoom, cy / self.zoom

        for sp in self._current_spans:
            bb = sp["bbox"]
            padded = fitz.Rect(bb.x0 - 2, bb.y0 - 2, bb.x1 + 2, bb.y1 + 2)
            if padded.contains(fitz.Point(px, py)):
                marks = self.redactions.setdefault(self.current_page, [])
                # Toggle: remove if already present
                for i, (r, t) in enumerate(marks):
                    if t == "text" and self._rects_close(r, bb):
                        marks.pop(i)
                        self._draw_redaction_overlays()
                        self._update_status()
                        return
                # Not present — add it
                marks.append((fitz.Rect(bb), "text"))
                self._draw_redaction_overlays()
                self._update_status()
                return

    @staticmethod
    def _rects_close(a, b, tol=1.0):
        """Check if two fitz.Rects are approximately equal."""
        return (abs(a.x0 - b.x0) < tol and abs(a.y0 - b.y0) < tol
                and abs(a.x1 - b.x1) < tol and abs(a.y1 - b.y1) < tol)

    def set_mode(self, mode):
        self.mode = mode
        if mode == "text":
            self.text_btn.config(relief=SUNKEN)
            self.rect_btn.config(relief=RAISED)
            self.canvas.config(cursor="cross")
        else:
            self.text_btn.config(relief=RAISED)
            self.rect_btn.config(relief=SUNKEN)
            self.canvas.config(cursor="crosshair")
        self.canvas.delete("hover")
        self.hover_span_idx = None
        self._update_status()

    def prev_page(self):
        if self.doc and self.current_page > 0:
            self.current_page -= 1
            self._render_page()
            self._update_status()

    def next_page(self):
        if self.doc and self.current_page < len(self.doc) - 1:
            self.current_page += 1
            self._render_page()
            self._update_status()

    def change_zoom(self, delta):
        new = round((self.zoom + delta) * 4) / 4
        if 0.5 <= new <= 5.0:
            self.zoom = new
            self.zoom_label.config(text=f"{int(new * 100)}%")
            if self.doc:
                self._render_page()

    def apply_redactions(self):
        if not self.doc:
            return
        total = sum(len(v) for v in self.redactions.values())
        if total == 0:
            messagebox.showinfo("Info", "No redaction marks to apply.\nMark text or areas first.")
            return

        if not messagebox.askyesno(
            "Apply Redactions",
            f"Permanently remove content in {total} marked area(s)?\n\n"
            "This truly deletes the underlying text/images — it cannot be undone.",
        ):
            return

        self._apply_all_redactions()

    def _apply_all_redactions(self):
        """Apply all pending redaction marks to the document."""
        for page_num, marks in self.redactions.items():
            page = self.doc[page_num]
            for rect, _ in marks:
                page.add_redact_annot(rect, fill=(0, 0, 0))
            page.apply_redactions()

        self.redactions.clear()
        self._render_page()
        self._update_status("Redactions applied")

    def undo_redaction(self):
        marks = self.redactions.get(self.current_page, [])
        if marks:
            marks.pop()
            self._draw_redaction_overlays()
            self._update_status()

    def clear_page_redactions(self):
        if self.current_page in self.redactions:
            self.redactions[self.current_page] = []
            self._draw_redaction_overlays()
            self._update_status()

    def clear_all_redactions(self):
        if not self.doc:
            return
        total = sum(len(v) for v in self.redactions.values())
        if total == 0:
            return
        if messagebox.askyesno("Clear All", f"Remove all {total} redaction mark(s)?"):
            self.redactions.clear()
            self._draw_redaction_overlays()
            self._update_status()

    def _update_status(self, extra=""):
        mode_name = "Text Select" if self.mode == "text" else "Rectangle Draw"
        total = sum(len(v) for v in self.redactions.values())
        on_page = len(self.redactions.get(self.current_page, []))
        parts = [f"Mode: {mode_name}", f"Marks: {total} total, {on_page} on page"]
        if self.doc:
            parts.append(f"Page {self.current_page + 1}/{len(self.doc)}")
        if extra:
            parts.append(extra)
        self.status_var.set("  |  ".join(parts))


def main():
    root = Tk()
    PDFRedactorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
