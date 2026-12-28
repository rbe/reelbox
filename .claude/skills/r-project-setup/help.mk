# What `make help` prints. project.mk includes this file, and the recipe
# of its help target runs $(HELP_LIST). Every project therefore shows the
# same groups in the same order.
#
# `make help` prints an overview that fits on one screen: the targets of
# HELP_COMMANDS that the project has, each with the first sentence of its
# ## comment, and the groups as topics. `make help TOPIC=<group>` prints
# each target of that group with its full ## comment, in upper or lower
# case, and TOPIC=all prints every group. An unknown topic fails and names
# the topics. A line `# help-topic: <Group> <text>` in a makefile is the
# text of the group in the overview.
#
# HELP_LIST reads $(MAKEFILE_LIST) with awk. It reads each target that
# has a ## comment, and the first definition of a target wins. The line
# `# help-group: <Name>` in a makefile puts the targets that follow it,
# up to the next marker, in that group. The first line of each file
# starts in the group Project, so a target of the product Makefile
# lands there. HELP_GROUPS is the order of the groups. A group that
# HELP_GROUPS does not name prints after them, in the order it appears.
# A group with no target prints no heading.
#
# `# help-when: <VARIABLE>` hides the targets that follow when the variable
# is not 1. An `endif` line ends the hiding. The makefile that owns the
# variable adds its name to HELP_FLAGS.
#
# The awk is POSIX awk, so it runs on the awk of macOS and of Debian. In
# a Make variable a # is written \# and a shell $ is $$.
#
# GNU Make 3.81. See project.mk for the rules of a recipe.

ifndef HELP_MK
HELP_MK := 1

HELP_GROUPS ?= Gates Project Board Delivery Tools
# A project that sets HELP_COMMANDS names the whole list, in print order.
HELP_COMMANDS ?= setup build test gates dev run stop install all pull-request doctor
TOPIC ?=
# The names in HELP_FLAGS whose value is 1.
HELP_FLAGS_ON = $(foreach flag,$(HELP_FLAGS),$(if $(filter 1,$($(flag))),$(flag)))

# help-topic: Gates Set up, build, test, and check the code
# help-topic: Project The commands that only this project has
# help-topic: Board Requirements, ADRs, roadmap, and ids
# help-topic: Delivery Image, run, install, pull request, CI, and release
# help-topic: Tools This machine, the tool images, and the skills

HELP_LIST ?= awk -v flags_on=" $(HELP_FLAGS_ON) " \
	-v groups="$(HELP_GROUPS)" -v commands="$(HELP_COMMANDS)" -v topic="$(TOPIC)" \
	'BEGIN { FS = ":.*\#\# "; fixed_count = split(groups, fixed, " "); \
	  command_count = split(commands, command, " "); topic = tolower(topic) } \
	FNR == 1 { group = "Project"; skip = 0 } \
	/^\# help-group: / { group = substr($$0, 15); sub(/ +$$/, "", group); next } \
	/^\# help-topic: / { split($$0, word, " "); text = $$0; sub(/^\# help-topic: [^ ]+ /, "", text); about[word[3]] = text; next } \
	/^\# help-when: / { skip = !index(flags_on, " " substr($$0, 14) " "); next } \
	/^endif$$/ { skip = 0; next } \
	skip { next } \
	/^[a-zA-Z][a-zA-Z0-9_-]*:.*\#\# / && !seen[$$1]++ { \
	  if (!(group in known)) { known[group] = 1; seen_count++; seen_group[seen_count] = group } \
	  summary[$$1] = $$2; sub(/\. .*/, "", summary[$$1]); \
	  rows[group]++; line[group, rows[group]] = sprintf("  %-32s %s", $$1, $$2) } \
	END { \
	  for (i = 1; i <= fixed_count; i++) order[++total] = fixed[i]; \
	  for (i = 1; i <= seen_count; i++) order[++total] = seen_group[i]; \
	  for (i = 1; i <= total; i++) { \
	    name = order[i]; \
	    if (printed[name] || !rows[name]) continue; \
	    printed[name] = 1; names = names " " name; \
	    topics = topics sprintf("  %-14s %s\n", name, about[name]); \
	    if (topic != "all" && topic != tolower(name)) continue; \
	    found = 1; print ""; print name ":"; \
	    for (j = 1; j <= rows[name]; j++) print line[name, j] \
	  } \
	  if (found) exit 0; \
	  if (topic != "") { \
	    print "help: no topic " topic ". The topics are all" names "." | "cat >&2"; \
	    close("cat >&2"); exit 1 \
	  } \
	  print ""; print "Commands:"; \
	  for (i = 1; i <= command_count; i++) \
	    if (command[i] in summary) printf "  %-14s %s\n", command[i], summary[command[i]]; \
	  print ""; print "Topics:"; printf "%s", topics; print ""; \
	  print "make help TOPIC=gates lists the commands of a topic. TOPIC=all lists all." \
	}' $(MAKEFILE_LIST)

# help is the default goal. This fragment does not take it.
.DEFAULT_GOAL := help

endif
