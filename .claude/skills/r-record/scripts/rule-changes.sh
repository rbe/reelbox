#!/bin/sh
# Compares the ADRs and the requirement rows of the branch with those of its
# base, by their ids. make rule-changes, make pull-request, and
# make merge-check run it. It reads Git and changes nothing.
#
#   rule-changes.sh BASE list
#   rule-changes.sh BASE held
#   rule-changes.sh BASE body FILE
#
# list prints each added, changed, or removed rule as Markdown, with the old
# and the new sentences. held prints each rule in force that lost a sentence,
# its title, or its status, or that is gone: the reason (text or gone), the
# id, and the ids of the ADRs that supersede it. body prints the description FILE of a pull request with the
# current list in it.
#
# Links, bold text, line breaks, numbers of list items, HTML comments, and the
# order of the sentences in one section do not count. A sentence that moves to
# another heading or below another list introduction is a change. The sections
# Why, Context, and Alternatives of an ADR are listed, and they do not hold.
set -euf
base=$1
# GitHub refuses a description of more than 65536 characters.
body_limit=60000
text_limit=30000
title_limit=10000

# Prints each line of the rule files of a commit as FILE, a tab, and LINE.
rule_lines() {
  status=0
  lines=$(git -c core.quotePath=false grep --text --no-color --no-line-number --no-column -e '' "$1" -- ':(glob)docs/adr/*.md' ':(glob)docs/requirements/*.md') || status=$?
  if [ "$status" -gt 1 ]; then return "$status"; fi
  printf '%s\n' "$lines" | REVISION="$1:" awk '
    index($0, ENVIRON["REVISION"]) == 1 {
      line = substr($0, length(ENVIRON["REVISION"]) + 1)
      end = index(line, ".md:") + 3
      printf "%s\t%s\n", substr(line, 1, end - 1), substr(line, end + 1)
    }'
}

# Reads the output of rule_lines and prints tab-separated records:
#   SIDE H ID STATUS TITLE FILE SUPERSEDED-IDS
#   SIDE S ID PART PLACE SENTENCE   (PART is rule or reason)
# PLACE is the headings and the list introduction above the sentence.
rule_records() {
  awk -F '\t' -v side="$1" '
    function trim(text) { gsub(/[ \t\r]+/, " ", text); sub(/^ /, "", text); sub(/ $/, "", text); return text }
    function unquote(text) { text = trim(text); if (text ~ /^".*"$/ || text ~ /^\047.*\047$/) text = substr(text, 2, length(text) - 2); return text }
    function without_links(text,   link, label) {
      gsub(/<a id="[^"]*"><\/a>/, "", text)
      while (match(text, /\[[^][]*\]\([^()]*\)/)) {
        link = substr(text, RSTART, RLENGTH)
        label = substr(link, 2, index(link, "](") - 2)
        text = substr(text, 1, RSTART - 1) label substr(text, RSTART + RLENGTH)
      }
      return trim(text)
    }
    # Drops HTML comments. A "<!--" in a code span is a text and no comment.
    function without_comments(text,   kept, at) {
      kept = ""
      while (text != "") {
        at = index(text, comment ? "-->" : "<!--")
        if (at == 0) { if (!comment) kept = kept text; break }
        if (comment) { comment = 0; text = substr(text, at + 3); continue }
        kept = kept substr(text, 1, at - 1)
        if (gsub(/`/, "`", kept) % 2) { kept = kept "<!--"; text = substr(text, at + 4) }
        else { comment = 1; text = substr(text, at + 4) }
      }
      return kept
    }
    function first_sentence(text) { text = without_links(text); sub(/[.] .*/, ".", text); return text }
    function last_sentence(text) { text = without_links(text); sub(/^.*[.] /, "", text); return text }
    # The headings above a sentence, and in a list the sentence before the list
    # and the items around it. They can turn the meaning of the sentence.
    function place(   path, i) {
      path = ""
      for (i = 2; i <= 6; i++) if (headings[i] != "") path = path " / " headings[i]
      if (in_list && intro != "") path = path " / " intro
      if (in_list) for (i = 0; i < level; i++) if (items[i] != "") path = path " / " items[i]
      return substr(path, 4)
    }
    function head() {
      print side, "H", id, status, title, file, superseded
    }
    function sentences(text,   parts, count, i) {
      text = without_links(text)
      gsub(/[.] /, ".\001", text)
      count = split(text, parts, "\001")
      for (i = 1; i <= count; i++) if (parts[i] != "") print side, "S", id, part, place(), parts[i]
    }
    function finish() {
      if (paragraph != "") {
        sentences(paragraph)
        if (in_list) items[level] = first_sentence(paragraph)
        else intro = last_sentence(paragraph)
      }
      paragraph = ""
    }
    function row(line,   cells, count, i, text) {
      gsub(/\\[|]/, "\002", line)
      sub(/^[ \t]*[|]/, "", line)
      sub(/[|][ \t\r]*$/, "", line)
      count = split(line, cells, "|")
      for (i = 1; i <= count; i++) { gsub(/\002/, "|", cells[i]); cells[i] = without_links(cells[i]) }
      if (cells[1] == "Id") {
        status_at = 0
        for (i = 2; i <= count; i++) if (tolower(cells[i]) == "status") status_at = i
        return
      }
      if (cells[1] !~ /^[A-Z]+-[0-9]/) return
      id = cells[1]; title = cells[2]; superseded = ""; part = "rule"
      status = status_at ? cells[status_at] : "in force"
      head()
      text = ""
      for (i = 3; i <= count; i++) if (i != status_at) text = text (text == "" ? "" : " | ") cells[i]
      sentences(text)
    }
    # Reads one line of the body of an ADR. The first heading repeats the title.
    function body_line(line,   depth, i) {
      if (line ~ /^[ \t]*(```|~~~)/) { finish(); fence = !fence; return }
      if (fence) { finish(); if (trim(line) != "") print side, "S", id, part, place(), trim(line); return }
      if (line ~ /^# /) { finish(); return }
      if (line ~ /^##/) {
        finish()
        in_list = 0; intro = ""
        if (line ~ /^## /) {
          part = (line ~ /^## (Why|Context|Alternatives.*)[ \t]*$/) ? "reason" : "rule"
        }
        match(line, /^#+/); depth = RLENGTH
        for (i = depth; i <= 6; i++) headings[i] = ""
        headings[depth] = without_links(substr(line, depth + 1))
        return
      }
      if (line ~ /^[ \t]*$/) { finish(); return }
      if (line ~ /^[ \t]*[|]/) { finish(); if (line !~ /^[-|: \t]+$/) sentences(line); return }
      if (paragraph == "" && line !~ /^[ \t]/) in_list = 0
      if (line ~ /^[ \t]*([-*+]|[0-9]+[.)])[ \t]/) {
        finish()
        if (!in_list) split("", items)
        in_list = 1; match(line, /^[ \t]*/); level = RLENGTH
        for (i = level; i < 40; i++) items[i] = ""
        sub(/^[ \t]*([-*+]|[0-9]+[.)])[ \t]+/, "", line)
      }
      paragraph = paragraph (paragraph == "" ? "" : " ") line
    }
    BEGIN { OFS = "\t" }
    { file = $1; line = substr($0, length(file) + 2); sub(/\r$/, "", line) }
    file != last {
      finish()
      last = file; number = 0; front = fence = status_at = comment = in_list = 0
      intro = ""; split("", headings); split("", items)
      id = status = title = superseded = ""; part = "rule"
    }
    { number++ }
    file ~ /(^|\/)template[.]md$/ { next }
    file ~ /^docs\/requirements\// { line = without_comments(line); if (line ~ /^[ \t]*[|]/) row(line); next }
    number == 1 && line == "---" { front = 1; next }
    front && line == "---" { front = 0; if (id != "") head(); next }
    front {
      key = line; sub(/:.*/, "", key); value = line; sub(/^[^:]*:/, "", value)
      if (key == "id") id = unquote(value)
      if (key == "status") status = unquote(value)
      if (key == "title") title = unquote(value)
      if (key == "supersedes") { gsub(/[][,"\047]/, " ", value); superseded = trim(value) }
      next
    }
    id == "" { next }
    !fence && line != "" { line = without_comments(line); if (line == "") next }
    { body_line(line) }
    END { finish() }'
}

# Reads the records of both sides and prints the list or the held rules. $1
# is the mode, list or held, $2 is the limit of the texts in bytes, and $3 is
# the limit of the titles. Without the limits it prints everything.
compare() {
  awk -F '\t' -v mode="$1" -v text_limit="${2:-1000000000}" -v title_limit="${3:-1000000000}" '
    # The text without the marks of bold, italic, and code. The marks in a code
    # span are part of the text, as in `src/**`.
    function key(text,   spans, number, i, span) {
      number = split(text, spans, "`"); text = ""
      for (i = 1; i <= number; i++) {
        span = spans[i]
        if (i % 2) {
          gsub(/[*][*]/, "", span); span = " " span " "
          while (match(span, /[ (][*_][^ *_]/)) span = substr(span, 1, RSTART) substr(span, RSTART + 2)
          while (match(span, /[A-Za-z0-9.,:;!?)][*_][ ).,:;!?]/)) span = substr(span, 1, RSTART) substr(span, RSTART + 2)
          span = substr(span, 2, length(span) - 2)
        }
        text = text span
      }
      sub(/[.,;:]+$/, "", text)
      return text
    }
    function html(text) { gsub(/&/, "\\&amp;", text); gsub(/</, "\\&lt;", text); gsub(/>/, "\\&gt;", text); return text }
    # GitHub notifies no account for a name in a code element.
    function code(text) { return "<code>" html(text) "</code>" }
    function in_force(side, id) { return status[side, id] == "Accepted" || status[side, id] == "in force" }
    # Keeps the sentences of one side that the other side does not have.
    function only_in(side, other, id, sign,   left, there, i, name, text) {
      split("", left); split("", there)
      for (i = 1; i <= count[other, id]; i++) {
        name = key(sentence[other, id, i]); there[name] = 1
        left[key(position[other, id, i]) SUBSEP name]++
      }
      text = ""; lost = 0
      for (i = 1; i <= count[side, id]; i++) {
        name = key(position[side, id, i]) SUBSEP key(sentence[side, id, i])
        if (left[name] > 0) { left[name]--; continue }
        text = text sign " " ((key(sentence[side, id, i]) in there) ? "[" position[side, id, i] "] " : "") sentence[side, id, i] "\n"
        if (part[side, id, i] == "rule") lost++
      }
      return text
    }
    function print_rule(word, id, side, texts,   summary) {
      summary = "<details><summary>" word ": <b>" html(id) "</b> " code(title[side, id]) " (" html(file[side, id]) ")</summary>"
      titles += length(summary) + 100
      if (titles > title_limit) { left_out++; return }
      print summary
      print ""
      if (length(texts) == 0) print "The text is the same."
      else if (used + length(texts) > text_limit) print "The text is too long for this list. `make rule-changes` prints it."
      else { used += length(texts); print "```diff"; printf "%s", texts; print "```" }
      print ""
      print "</details>"
    }
    function report(id,   old_text, new_text, dropped, changed) {
      if (!(("old", id) in status)) {
        if (mode == "list") print_rule("Added" (in_force("new", id) ? "" : ", " code(status["new", id])), id, "new", only_in("new", "old", id, "+"))
        return
      }
      old_text = only_in("old", "new", id, "-"); dropped = lost
      if (!(("new", id) in status)) {
        if (mode == "list") print_rule("Removed", id, "old", old_text)
        else if (in_force("old", id)) print "gone\t" id "\t" successors[id]
        return
      }
      new_text = only_in("new", "old", id, "+")
      if (mode == "held") {
        if (in_force("old", id) && !in_force("new", id)) print "gone\t" id "\t" successors[id]
        else if (in_force("old", id) && (dropped || key(title["old", id]) != key(title["new", id]))) print "text\t" id "\t"
        return
      }
      if (title["old", id] != title["new", id]) {
        old_text = "- Title: " title["old", id] "\n" old_text
        new_text = "+ Title: " title["new", id] "\n" new_text
      }
      changed = "Changed"
      if (status["old", id] != status["new", id]) changed = "Changed from " code(status["old", id]) " to " code(status["new", id])
      else if (old_text new_text == "") return
      print_rule(changed, id, "new", old_text new_text)
    }
    $2 == "H" {
      status[$1, $3] = $4; title[$1, $3] = $5; file[$1, $3] = $6
      if (!($3 in known)) { known[$3] = 1; order[++rules] = $3 }
      if ($1 == "new" && in_force("new", $3)) {
        total = split($7, ids, " ")
        for (i = 1; i <= total; i++) successors[ids[i]] = successors[ids[i]] $3 " "
      }
      next
    }
    $2 == "S" { n = ++count[$1, $3]; part[$1, $3, n] = $4; position[$1, $3, n] = $5; sentence[$1, $3, n] = $6 }
    END {
      for (r = 1; r <= rules; r++) report(order[r])
      if (left_out) print "And " left_out " more rules. `make rule-changes` prints all of them."
    }'
}

# Compares the base with HEAD. The arguments are those of compare.
rule_changes() {
  old=$(rule_lines "$base")
  new=$(rule_lines HEAD)
  if [ "$old" = "$new" ]; then return 0; fi
  old=$(printf '%s\n' "$old" | rule_records old)
  new=$(printf '%s\n' "$new" | rule_records new)
  printf '%s\n%s\n' "$old" "$new" | compare "$@"
}

# Puts the list into the description, in place of an older list, or else
# before the first text of a history file. An older list is the lines from a
# start marker to the next end marker. Without the end marker, no line goes.
body() {
  size=$(put_list '' "$1" | wc -c)
  room=$((body_limit - size))
  if [ "$room" -lt 0 ]; then room=0; fi
  titles=$title_limit
  if [ "$titles" -gt "$room" ]; then titles=$room; fi
  texts=$((room - titles))
  if [ "$texts" -gt "$text_limit" ]; then texts=$text_limit; fi
  list=$(rule_changes list "$texts" "$titles")
  put_list "$list" "$1"
}

# Prints the description $2 with the list $1 in place of the older list.
put_list() {
  LIST=$1 awk '
    function put_list() {
      if (done) return
      done = 1
      if (ENVIRON["LIST"] == "") return
      print start; print "## Changed rules"; print ""; print ENVIRON["LIST"]; print end
      placed = 1
    }
    BEGIN { start = "<!-- rule-changes: start -->"; end = "<!-- rule-changes: end -->" }
    NR == FNR { line = $0; sub(/\r$/, "", line); if (line == start) begin = NR; if (line == end && begin && !last) { first = begin; last = NR }; next }
    FNR == first { put_list() }
    FNR >= first && FNR <= last { next }
    !last && !done && /^<!-- history: / { put_list(); if (placed) print "" }
    { print }
    END { if (!done) { if (ENVIRON["LIST"] != "") print ""; put_list() } }' "$2" "$2"
}

case "$2" in
  list | held) rule_changes "$2" ;;
  body) body "$3" ;;
  *) printf '%s\n' "rule-changes: the mode is list, held, or body, and not '$2'." >&2; exit 2 ;;
esac
