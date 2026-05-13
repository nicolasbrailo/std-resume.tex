FNAME=Example_Resume
LATEXFLAGS=-interaction=nonstopmode -halt-on-error

.PHONY: all clean lint format txt md install-deps

txt: $(FNAME).export.txt
md: $(FNAME).export.md

# Two passes so cross-references settle (rerunfilecheck warns otherwise).
$(FNAME).pdf: $(FNAME).tex $(FNAME).export.md
	pdflatex $(LATEXFLAGS) $<
	pdflatex $(LATEXFLAGS) $<

# Plain-text export for LLMs / search / quick preview.
# Default mode (no -layout) reflows paragraphs and bullets naturally. The .tex source uses
# \axsilent on the footer and \axreplace on experience headers so extraction stays clean.
$(FNAME).export.txt: $(FNAME).pdf
	chmod +w $@ || true
	pdftotext -nopgbrk $< $@
	chmod -w $@

# Markdown export — parses the .tex directly (custom macros + \iftoggle evaluated).
$(FNAME).export.md: $(FNAME).tex tex_to_md.py
	chmod +w $@ || true
	python3 tex_to_md.py $< $@
	chmod -w $@

clean:
	rm -f $(FNAME).aux $(FNAME).log $(FNAME).out $(FNAME).pdf $(FNAME).export.txt $(FNAME).export.md \
	      $(FNAME).toc $(FNAME).fls $(FNAME).fdb_latexmk \
	      $(FNAME).synctex.gz $(FNAME).bbl $(FNAME).blg

lint:
	chktex rover.tex

format: $(FNAME).tex
	latexindent -w -m -y "defaultIndent: '  ', modifyLineBreaks: {textWrapOptions: {columns: 120}}" $^

install-deps:
	sudo apt-get install texlive-latex-base texlive-latex-extra texlive-fonts-recommended \
                       texlive-fonts-extra chktex texlive-extra-utils
