#!/usr/bin/env python3
"""Convert the .tex resume source to markdown.

Handles the custom macros defined in the .tex file (\\experienceSubsection,
\\mklink, \\mkBlog, etc.) and standard LaTeX text-formatting commands.
\\iftoggle conditionals are evaluated using the toggle states declared in
the preamble. Visual-only commands (icons, horizontal rules, color, font
sizing) are dropped.

Usage: tex_to_md.py <input.tex> [output.md]
"""

import re
import sys
from pathlib import Path


# ---------- Brace-balanced argument extraction ----------

def consume_arg(s, pos):
    """Expect '{' at pos (possibly after whitespace); return (content, end_pos)
    where end_pos is right after the matching '}'. Returns (None, pos) if no
    arg here."""
    while pos < len(s) and s[pos] in " \t\n":
        pos += 1
    if pos >= len(s) or s[pos] != "{":
        return None, pos
    depth, start, i = 1, pos + 1, pos + 1
    while i < len(s) and depth > 0:
        if s[i] == "\\" and i + 1 < len(s):
            i += 2
            continue
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return s[start:i], i + 1
        i += 1
    return None, pos


def consume_n_args(s, pos, n):
    args, p = [], pos
    for _ in range(n):
        a, p2 = consume_arg(s, p)
        if a is None:
            return None, pos
        args.append(a)
        p = p2
    return args, p


# ---------- Toggle state ----------

def extract_toggles(source):
    """Return {name: bool} based on the last uncommented \\toggletrue/false."""
    toggles = {}
    for m in re.finditer(r"\\newtoggle\{(\w+)\}", source):
        toggles[m.group(1)] = False
    for m in re.finditer(r"\\(toggletrue|togglefalse)\{(\w+)\}", source):
        line_start = source.rfind("\n", 0, m.start()) + 1
        if "%" in source[line_start:m.start()]:
            continue
        toggles[m.group(2)] = m.group(1) == "toggletrue"
    return toggles


def extract_newcommands(source):
    """Return {name: value} for simple \\newcommand definitions without args.
    Supports \\newcommand{\\name}{value} and \\newcommand\\name{value}, plus
    \\renewcommand and \\providecommand. Definitions with [n] arg specifiers
    are skipped."""
    commands = {}
    for m in re.finditer(r"\\(?:new|renew|provide)command\*?", source):
        pos = m.end()
        # Read name: either {\name} or \name
        while pos < len(source) and source[pos] in " \t":
            pos += 1
        if pos >= len(source):
            continue
        if source[pos] == "{":
            name_arg, pos = consume_arg(source, pos)
            if name_arg is None:
                continue
            nm = re.match(r"\\(\w+)", name_arg.strip())
        elif source[pos] == "\\":
            nm = re.match(r"\\(\w+)", source[pos:])
            if nm:
                pos += nm.end()
        else:
            continue
        if not nm:
            continue
        name = nm.group(1)
        while pos < len(source) and source[pos] in " \t":
            pos += 1
        # Skip definitions that take arguments
        if pos < len(source) and source[pos] == "[":
            continue
        value, _ = consume_arg(source, pos)
        if value is not None:
            commands[name] = value
    return commands


# ---------- Macro handlers ----------
# (arity, handler) — handler takes list of arg strings, returns markdown.
# Special arities: "subsubsec" = optional 2nd arg (experienceSubsubsection).

def _link(text, url):
    return f"[{process(text)}]({url})"


MACROS = {
    "section":    (1, lambda a: f"\n\n## {process(a[0])}\n"),
    "subsection": (1, lambda a: f"\n\n### {process(a[0])}\n"),
    "subsubsection": (1, lambda a: f"\n\n#### {process(a[0])}\n"),

    # \experienceSubsection{Company}{URL}{Role}{Location}{StartMonth}{StartYear}{EndMonth}{EndYear}
    "experienceSubsection": (8, lambda a:
        f"\n\n### [{process(a[0])}]({a[1]}) — {process(a[2])}\n"
        f"*{process(a[3])} ({process(a[5])}–{process(a[7])})*\n"
    ),
    "experienceSubsubsection": ("subsubsec", None),
    "experienceSubsectionBase": (1, lambda a: f"\n\n### {process(a[0])}\n"),

    # Icon+text+link macros — drop icon, keep semantic info
    "mklink":      (2, lambda a: _link(a[1], a[0])),
    "mkBlog":      (2, lambda a: _link(a[1], a[0])),
    "mkEmail":     (1, lambda a: _link(a[0], f"mailto:{a[0]}")),
    "mkTel":       (1, lambda a: _link(a[0], f"tel:{a[0]}")),
    "mkGithub":    (2, lambda a: _link(a[1] or a[0], f"https://github.com/{a[0]}")),
    "mkLinkedin":  (2, lambda a: _link(a[1] or a[0], f"https://www.linkedin.com/in/{a[0]}")),
    "mkLocation":  (1, lambda a: process(a[0])),
    "mkBirth":     (1, lambda a: f"DoB: {process(a[0])}"),
    "mkNationality": (1, lambda a: f"Nationality: {process(a[0])}"),

    # Standard LaTeX text formatting
    "href":     (2, lambda a: _link(a[1], a[0])),
    "url":      (1, lambda a: f"<{a[0]}>"),
    "textbf":   (1, lambda a: f"**{process(a[0])}**"),
    "textit":   (1, lambda a: f"*{process(a[0])}*"),
    "emph":     (1, lambda a: f"*{process(a[0])}*"),
    "underline":(1, lambda a: process(a[0])),
    "textcolor":(2, lambda a: process(a[1])),
    "color":    (1, lambda a: ""),
    "textsc":   (1, lambda a: process(a[0])),
    "so":       (1, lambda a: process(a[0])),
    "uline":    (1, lambda a: process(a[0])),
    "ul":       (1, lambda a: process(a[0])),
    "raisebox": (2, lambda a: process(a[1])),

    # Positional content (visual right-alignment in PDF, just inline in markdown)
    "rside":    (1, lambda a: process(a[0])),
    "aux":      (1, lambda a: f" *({process(a[0])})*"),

    # Accessibility wrappers — emit visible content
    "axsilent":     (1, lambda a: process(a[0])),
    "axreplace":    (2, lambda a: process(a[1])),
    "axreplaceUTF": (2, lambda a: process(a[1])),
    "BeginAccSupp": (1, lambda a: ""),
    "EndAccSupp":   (1, lambda a: ""),

    # Drop entirely (visual / formatting)
    "hzrule":      (0, lambda a: ""),
    "expRule":     (0, lambda a: ""),
    "midrule":     (1, lambda a: ""),
    "extlinkicon": (0, lambda a: ""),
    "blogIcon":    (0, lambda a: ""),
    "pagebreak":   (0, lambda a: ""),
    "newpage":     (0, lambda a: "\n"),
    "linebreak":   (0, lambda a: "\n"),
    "noindent":    (0, lambda a: ""),
    "par":         (0, lambda a: "\n\n"),
    "leavevmode":  (0, lambda a: ""),
    "centering":   (0, lambda a: ""),
    "phantom":     (1, lambda a: ""),
    "vspace":      (1, lambda a: ""),
    "hspace":      (1, lambda a: " "),
    "vskip":       (1, lambda a: ""),
    "hskip":       (1, lambda a: " "),
    "addvspace":   (1, lambda a: ""),
    "medskip":     (0, lambda a: ""),
    "smallskip":   (0, lambda a: ""),
    "bigskip":     (0, lambda a: ""),
    "noindent":    (0, lambda a: ""),
    "selectfont":  (0, lambda a: ""),
    "scriptsize":  (0, lambda a: ""),
    "footnotesize":(0, lambda a: ""),
    "small":       (0, lambda a: ""),
    "normalsize":  (0, lambda a: ""),
    "large":       (0, lambda a: ""),
    "Large":       (0, lambda a: ""),
    "LARGE":       (0, lambda a: ""),
    "huge":        (0, lambda a: ""),
    "bfseries":    (0, lambda a: ""),
    "itshape":     (0, lambda a: ""),
    "scshape":     (0, lambda a: ""),
    "rmfamily":    (0, lambda a: ""),
    "sffamily":    (0, lambda a: ""),
    "ttfamily":    (0, lambda a: ""),
    "normalfont":  (0, lambda a: ""),
    "fontseries":  (1, lambda a: ""),
    "fontsize":    (2, lambda a: ""),
    "fontshape":   (1, lambda a: ""),
    "fontfamily":  (1, lambda a: ""),
    "label":       (1, lambda a: ""),
    "pageref":     (1, lambda a: ""),
    "ref":         (1, lambda a: ""),
    "thepage":     (0, lambda a: ""),
    "faIcon":      (1, lambda a: ""),

    # Pseudo-math (simple superscript like 23$^{rd}$)
    "textsuperscript": (1, lambda a: process(a[0])),
}


# Inline-text substitutions applied before macro walk
INLINE_SUBS = [
    (r"\\\\", "  \n"),       # line break
    (r"\\&", "&"),
    (r"\\%", "%"),
    (r"\\#", "#"),
    (r"\\\$", "$"),
    (r"\\_", "_"),
    (r"\\\{", "{"),
    (r"\\\}", "}"),
    (r"\\textbar(\s|\{\})?", "|"),
    (r"\\textbackslash", "\\\\"),
    (r"~", " "),             # nbsp
    (r"---", "—"),
    (r"--", "–"),
    (r"\\;", " "),
    (r"\\,", " "),
    (r"\\:", " "),
    (r"\\!", ""),
    (r"\\space", " "),
    (r"\\quad", " "),
    (r"\\qquad", "  "),
    (r"``", "“"),
    (r"''", "”"),
    (r"\\@", ""),
    (r"\\slash", "/"),
    (r"\\EUR\{\}", "€"),
    (r"\\EUR", "€"),
    (r"\\rightarrow\b", "→"),
    (r"\\leftarrow\b", "←"),
    (r"\\Rightarrow\b", "⇒"),
    (r"\\Leftarrow\b", "⇐"),
    (r"\\allowbreak", ""),
    (r"\\xspace", ""),
    # \faXxxxx with no args -> drop (FontAwesome glyphs)
    (r"\\fa[A-Z][a-zA-Z]*\b", ""),
    # Math inline: $...$ -> contents (very crude — works for simple superscripts)
    (r"\$\^\{([^}]+)\}\$", r"\1"),
    (r"\$([^$]+)\$", r"\1"),
]

ENVS_TO_STRIP = [
    "document", "center", "itemize", "enumerate", "description",
    "introQuote", "sloppypar", "quote", "quotation",
]


_toggles = {}


def expand_newcommands(text, commands):
    """Repeatedly substitute \\name -> value for each name in commands.
    Iterates until a fixed point so commands defined in terms of other
    commands resolve. Bounded to avoid infinite loops on self-reference."""
    if not commands:
        return text
    # Match \name as a whole macro (not followed by another letter)
    pattern = re.compile(
        r"\\(" + "|".join(re.escape(n) for n in commands) + r")(?![a-zA-Z@])"
    )
    for _ in range(16):
        new_text = pattern.sub(lambda m: commands[m.group(1)], text)
        if new_text == text:
            break
        text = new_text
    return text


def handle_iftoggle(s, pos):
    # 3-arg form: \iftoggle{name}{then}{else}
    args, p = consume_n_args(s, pos, 3)
    if args is not None:
        name, then_b, else_b = args
        branch = then_b if _toggles.get(name, False) else else_b
        return process(branch), p
    # 2-arg form (sloppy in source but works in LaTeX): missing else == empty
    args, p = consume_n_args(s, pos, 2)
    if args is not None:
        name, then_b = args
        branch = then_b if _toggles.get(name, False) else ""
        return process(branch), p
    return None, pos


def process(text):
    # Apply inline substitutions
    for pat, repl in INLINE_SUBS:
        text = re.sub(pat, repl, text)

    out, i = [], 0
    while i < len(text):
        ch = text[i]
        # Bare brace groups: process inner content transparently (handles
        # trailing {} after arity-0 macros like \hzrule{}, and grouping).
        if ch == "{":
            depth, start, j = 1, i + 1, i + 1
            while j < len(text) and depth > 0:
                if text[j] == "\\" and j + 1 < len(text):
                    j += 2
                    continue
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            out.append(process(text[start:j]))
            i = j + 1
            continue
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        m = re.match(r"\\([a-zA-Z@]+)\*?", text[i:])
        if not m:
            out.append(ch)
            i += 1
            continue
        macro = m.group(1)
        macro_end = i + m.end()

        if macro == "iftoggle":
            result, new_i = handle_iftoggle(text, macro_end)
            if result is not None:
                out.append(result)
                i = new_i
                continue

        if macro == "item":
            out.append("\n- ")
            i = macro_end
            continue

        if macro == "begin" or macro == "end":
            # \begin{env} or \end{env}; consume and skip
            args, new_i = consume_n_args(text, macro_end, 1)
            if args is not None:
                i = new_i
                # Optional bracket args for some envs
                while i < len(text) and text[i] == "[":
                    j = text.find("]", i)
                    if j < 0: break
                    i = j + 1
                continue
            i = macro_end
            continue

        if macro in MACROS:
            arity, handler = MACROS[macro]
            if arity == 0:
                out.append(handler([]))
                i = macro_end
                continue
            if arity == "subsubsec":
                args, new_i = consume_n_args(text, macro_end, 1)
                if args is None:
                    i = macro_end
                    continue
                opt, new_i2 = consume_arg(text, new_i)
                if opt is not None:
                    out.append(f"\n\n#### {process(args[0])} — *{process(opt)}*\n")
                    i = new_i2
                else:
                    out.append(f"\n\n#### {process(args[0])}\n")
                    i = new_i
                continue
            args, new_i = consume_n_args(text, macro_end, arity)
            if args is None:
                i = macro_end
                continue
            out.append(handler(args))
            i = new_i
            continue

        # Unknown macro — drop the macro name only, keep following text
        i = macro_end

    return "".join(out)


def merge_bullet_continuations(md):
    """Within a bulleted list, merge continuation lines into the bullet line.
    Stops at blank line, new bullet, or heading."""
    lines = md.split("\n")
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith("- "):
            parts = [line.rstrip()]
            j = i + 1
            while j < len(lines):
                s = lines[j].strip()
                if not s or s.startswith("- ") or s.startswith("#"):
                    break
                parts.append(s)
                j += 1
            out.append(" ".join(parts))
            i = j
        else:
            out.append(line)
            i += 1
    return "\n".join(out)


def strip_comments(source):
    """Strip LaTeX comments (% to EOL, but not \\%)."""
    lines = []
    for line in source.split("\n"):
        out, i, n = [], 0, len(line)
        while i < n:
            if line[i] == "%" and (i == 0 or line[i - 1] != "\\"):
                break
            out.append(line[i])
            i += 1
        lines.append("".join(out))
    return "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        sys.exit(1)
    in_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else in_path.with_suffix(".md")

    source = in_path.read_text()

    global _toggles
    _toggles = extract_toggles(source)

    source = strip_comments(source)
    user_commands = extract_newcommands(source)

    # Restrict to document body
    s, e = source.find("\\begin{document}"), source.find("\\end{document}")
    if s >= 0:
        s += len("\\begin{document}")
    else:
        s = 0
    if e < 0:
        e = len(source)
    body = source[s:e]

    # Strip uninteresting environment delimiters
    for env in ENVS_TO_STRIP:
        body = re.sub(rf"\\begin\{{{env}\}}", "", body)
        body = re.sub(rf"\\end\{{{env}\}}", "", body)

    body = expand_newcommands(body, user_commands)

    md = process(body)

    # Cleanup: collapse whitespace
    md = re.sub(r"[ \t]+", " ", md)
    md = re.sub(r" *\n *", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)

    # Merge bullet continuation lines onto the bullet line so each item is
    # one logical line (more portable across markdown parsers than relying on
    # CommonMark's lazy-continuation rule).
    md = merge_bullet_continuations(md)
    # Tight lists: drop blank lines between consecutive bullets.
    md = re.sub(r"\n\n(?=- )", "\n", md)
    md = md.strip() + "\n"

    # If the first non-empty line looks like a title (short, no heading marker),
    # promote it to an H1.
    lines = md.split("\n")
    for idx, line in enumerate(lines):
        if not line.strip():
            continue
        if not line.lstrip().startswith("#") and len(line.split()) < 10:
            lines[idx] = "# " + line.lstrip()
        break
    md = "\n".join(lines)

    out_path.write_text(md)
    print(f"Wrote {out_path} ({len(md)} chars)", file=sys.stderr)


if __name__ == "__main__":
    main()
