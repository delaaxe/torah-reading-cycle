# Torah Reading Cycle 5787

The weekly Torah portions for 5787 (October 2026 – October 2027, Diaspora schedule), each with a page of commentary on Golden Dawn symbolism, Kabbalah, Freemasonry and comparative myth. Read alongside the King James Version and the Names of God Bible.

- [`Torah_Reading_Cycle_5787.md`](Torah_Reading_Cycle_5787.md): the source text (schedule and commentary)
- [`build_pdf.py`](build_pdf.py): typesets it as an A5 PDF (cover, linked schedule, bookmarks, running heads)

**Download the PDF:** [Torah_Reading_Cycle_5787.pdf](https://github.com/delaaxe/torah-reading-cycle/releases/latest/download/Torah_Reading_Cycle_5787.pdf) (rebuilt automatically on every change to the source or the script).

## Building the PDF

Requires Python 3.10+ and [pandoc](https://pandoc.org/installing.html).

```sh
pip install -r requirements.txt
python -m playwright install chromium
python build_pdf.py
```

This writes `Torah_Reading_Cycle_5787.pdf` next to the source. Pass paths to use other files:

```sh
python build_pdf.py SOURCE.md OUTPUT.pdf
```

Fonts (EB Garamond, Cormorant Garamond) are downloaded from jsDelivr on the first run and cached in `.fonts/`.

### Source conventions the script relies on

- `# Commentary` separates the front matter (intro and schedule table) from the commentary.
- `## Book` headings group the entries; each entry is `### N · Portion — Reference`, followed by an italic date line and a `**Names (NOG):**` line.
- A `**KJV relevance: High|Medium|Low.**` paragraph after the Names line is set under it; a fourth schedule column `KJV` carries the same level.
- A paragraph starting with `**Science and archaeology.**` is set as a boxed note.
- Schedule rows whose portion name matches an entry are linked to it; other rows (festivals) are set in italics.
