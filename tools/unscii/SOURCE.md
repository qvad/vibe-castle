# Unscii

- By Viznut, http://viznut.fi/unscii/. In the public domain: the page says that "unscii-16-full" falls under the GPL and that the other variants are in the public domain. That variant is not used here.
- `unscii-16.hex`, sha256 `2642c8b748fa81f24d76772d70c55faa720d98fadfec8133daf89136c5c8bfb1`, and `unscii-8.hex`, sha256 `03094f7fbab7085cf6a6b624cee61e47e71ce5d0c2f308c2f4436afdc17f776c`, both unchanged and fetched from that page on 2026-12-26.
- `tools/make_font.py` reads them and draws the characters that they lack: `⌐ ∙ ⌂ ☼ № ∈` and the Cyrillic letters `Є Ґ Ў Ѓ Ќ Џ Ћ Ђ Њ` with their small forms, and `љ`. Curly quotation marks are drawn straight.
