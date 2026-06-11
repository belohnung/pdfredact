# pdfredact

A simple GUI tool for selectively redacting text and images in PDFs.

True redaction — marked content is **permanently removed** from the PDF, not just covered with a black box. Only the areas you select are redacted; all other text and images remain intact.

![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

## Features

- **Text Select mode** — hover to preview a text span, click to mark it for redaction
- **Rectangle Draw mode** — click and drag to redact any area (images, partial text, etc.)
- **Selective** — only redact what you choose; everything else stays
- **True removal** — uses PyMuPDF's redaction API to permanently delete underlying content
- **Toggle marks** — click a marked text span again to un-mark it
- **Undo** — remove the last mark on the current page (`Ctrl+Z`)
- **Multi-page** — navigate pages, marks are tracked per page
- **Zoom** — adjust zoom level for precision

## Usage

```bash
pdfredact                    # open empty, then File → Open
pdfredact document.pdf       # open a file directly
```

### Workflow

1. **Open** a PDF (File → Open, or pass it as an argument)
2. **Switch mode** — use the toolbar buttons:
   - **Aa Text** — hover over text to preview, click to mark for redaction
   - **▭ Rect** — click and drag to draw a redaction rectangle
3. **Review** — redaction marks appear as semi-transparent black rectangles with red borders
4. **Apply** — click Apply Redactions to permanently remove the marked content
5. **Save** — File → Save As to write the redacted PDF

### Keyboard shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl+O` | Open PDF |
| `Ctrl+S` | Save PDF |
| `Ctrl+Z` | Undo last mark on current page |
| `← / →` | Previous / next page |
| `PgUp / PgDn` | Previous / next page |

## How it works

pdfredact uses [PyMuPDF](https://pymupdf.readthedocs.io/) (fitz) to:

1. Render PDF pages as images for display in the Tkinter canvas
2. Extract text span bounding boxes for click-to-redact
3. Apply true redactions via `page.add_redact_annot()` + `page.apply_redactions()`, which permanently removes the text/image data underneath the marked rectangles

This is **not** the same as drawing a black rectangle on top — the underlying content is irrecoverably deleted.

## License

[MIT](LICENSE)
