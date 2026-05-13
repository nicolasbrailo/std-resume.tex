# std::resume.tex

A TeX resume template.

[![Results look like this](README_files/Example_Resume.png)](README_files/Example_Resume.pdf)

If you use LaTeX for your cv, you probably care about a pleasant-looking document. While that still matters (I hope), today a CV also needs to pass an LLM check before reaching any human eyes. Instead of fighting LaTeX to produce an LLM friendly document, std::resume.tex generates

- a styled pdf,
- a Markdown export of the resume content,
- and a plain-text extraction of the generated PDF for verification.

The Markdown export is embedded directly into the PDF using PDF attachments, allowing downstream tooling to access structured resume content without relying entirely on PDF text extraction. The template also makes a best-effort attempt at improving PDF text extraction quality by:

- providing semantic replacement text for icons,
- reducing decorative glyph noise,
- and using accessibility metadata where possible.

## How to use

Modify Example\_Resume.tex. It's standard LaTeX, only using a few macros (which are optional, too). It only requires a few pieces of metadata, used as PDF metadata. When done, use the makefile to

1. `make install-deps` to ensure you have all required dependencies (Linux only)
1. `make` to build an .md from your tex file, a PDF, and a .txt file from the PDF

You should inspect that the md and txt files are reasonable and ready for an LLM to parse your CV. Good luck!

