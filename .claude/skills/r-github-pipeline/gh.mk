# The GitHub CLI of the pipeline. sdlc.mk includes this file, and so
# does a Makefile that needs gh without the pipeline, such as the
# Makefile of the skill collection. Include it after project.mk of
# r-project-setup, which sets TOOLS, PODMAN_NET_ARGS, and help.
#
# The GitHub CLI runs in a local image. `make gh-image` builds it once:
# the base image plus the release binary of GH_VERSION. A cleanup
# target builds it first when it is missing. gh reads GH_TOKEN or
# GITHUB_TOKEN from the environment. The work tree is /work, so a
# release asset is a path under the project.
#
# pull-request opens the pull request of the branch. It sits here, so
# the Makefile of the skill collection has it too. When r-record is
# installed, it first runs history-close, commits the files that the
# close deleted by name, and pushes the branch, so the pull request holds
# the closed task before the owner can merge it (R-162). The text of the
# deleted history file goes into the description of the pull request, after
# the list of the rules that the branch adds, changes, or removes.
#
# pull-request-merge merges it without the owner when merge-check finds no
# reason to wait. OWNER_OK=1 says that the owner approved this merge, and
# then merge-check does not run. The checks on GitHub must pass in both
# cases. A project sets before the include:
#   MERGE_HOLD_FILES    Git pathspecs. A change of such a file waits for
#                       the owner, except an OpenAPI file with only a new
#                       version. Add the contract files of the project.
#   MERGE_COVERAGE_MIN  the percentage of the changed lines that tests must
#                       run. Default 80.
#   MERGE_UNMEASURED_FILES  Git pathspecs of files that no coverage report
#                       of the project can name. A new file there needs no
#                       report. Default: none.
#   MERGE_WITHOUT_CI    1 accepts a failed check only when GitHub did not
#                       start its job because of the billing of the account.

ifndef GH_MK
GH_MK := 1

GH_VERSION ?= 2.89.0
GH_BASE_IMAGE ?= docker.io/library/alpine:3.22
GH_IMAGE ?= localhost/sdlc-gh:$(GH_VERSION)
GH = podman run --rm --quiet -e GH_TOKEN -e GITHUB_TOKEN -e GH_HOST -e GITHUB_RUN_ID $(GITHUB_API_NETWORK) $(PODMAN_NET_ARGS) -v "$(CURDIR)":/work:Z -w /work $(GH_IMAGE)
# Host mode (TOOLS=host of r-project-setup): gh runs from PATH, and
# gh-image builds nothing.
ifeq ($(value TOOLS),host)
GH = gh
endif

GH_MK_DIR := $(dir $(lastword $(MAKEFILE_LIST)))
MERGE_HOLD_FILES ?= .github/workflows/ *openapi*.json *openapi*.yaml *openapi*.yml
MERGE_COVERAGE_MIN ?= 80
MERGE_UNMEASURED_FILES ?=
MERGE_WITHOUT_CI ?=
CI_WAIT_SECONDS ?= 15
CI_WAIT_TRIES ?= 240

.PHONY: gh-image pull-request merge-check pull-request-merge

GH_REPO ?= $(OWNER)/$(NAME)

# Sets repo to owner/name. Stops when OWNER or NAME is empty.
define SDLC_GH_REPO
repo="$(GH_REPO)"; \
case "$$repo" in \
  ""|/*|*/) echo "Set OWNER and NAME, the GitHub owner and the repository name." >&2; exit 1 ;; \
esac; \
if [ -z "$${GH_TOKEN:-}$${GITHUB_TOKEN:-}" ]; then echo "Set GH_TOKEN or GITHUB_TOKEN. gh reads no other login." >&2; exit 1; fi
endef

# Sets branch to the current branch. Stops on a detached HEAD and on the default branch.
define SDLC_BRANCH
branch=$$(git rev-parse --abbrev-ref HEAD); \
if [ "$$branch" = HEAD ] || [ "$$branch" = "$(DEFAULT_BRANCH)" ]; then \
  echo "Check out the branch of the slice. The branch is '$$branch', and the default branch is $(DEFAULT_BRANCH)." >&2; exit 1; \
fi
endef

# $(call SDLC_OPEN_PULL,base) lists the open pull request from $branch to
# the branch base. The caller adds --jq. Needs repo and branch.
SDLC_OPEN_PULL = $(GH) api "repos/$$repo/pulls?head=$${repo%%/*}:$$branch&base=$(1)&state=open"

# Runs history-close of r-record and commits the paths that it deleted,
# which build/history-closed.txt names. Does nothing when r-record is not
# installed.
define SDLC_CLOSE_HISTORY
$(if $(RECORD_INDEX_MK),$(THIS_MAKE) --no-print-directory history-close; \
closed=$$(cat build/history-closed.txt); \
if [ -n "$$closed" ]; then \
  ids=$$(printf '%s\n' $$closed | sed -n 's|^docs/history/\(.*\)\.md$$|\1|p' | paste -sd ' ' -); \
  git commit -q -m "Close the task of $$ids" -- $$closed; \
fi,:)
endef

# SDLC_PUSH_BRANCH pushes the branch to origin, with or without a close
# commit, so that GitHub knows the head of the pull request.
define SDLC_PUSH_BRANCH
if git remote get-url origin >/dev/null 2>&1; then git push -q -u origin "$$branch"; fi
endef

# Sets $1, $2, ... to the tab-separated fields of $row. No field may be
# empty, because a tab in IFS joins empty fields. Needs tab.
define SDLC_SPLIT_ROW
set -f; old_ifs=$$IFS; IFS=$$tab; set -- $$row; IFS=$$old_ifs; set +f
endef

# Sets total, pending, and failed: the number of check runs of the commit
# $sha in $repo, those not completed, and those completed with a result
# other than success, skipped, or neutral. Only the newest run of each
# check name counts, so a new run replaces a failed run of the same job.
# Needs $repo, $sha, and tab.
define SDLC_CHECK_COUNTS
raw=$$($(GH) api --paginate "repos/$$repo/commits/$$sha/check-runs?per_page=100" --jq '.check_runs[] | [.name, (.started_at // ""), .status, (.conclusion // ""), (.id | tostring)] | @tsv'); \
counts=$$(printf '%s\n' "$$raw" | sort -t "$$tab" -k1,1 -k2,2r | awk -F "$$tab" 'NF && !seen[$$1]++ { t++; if ($$3 != "completed") p++; else if ($$4 != "success" && $$4 != "skipped" && $$4 != "neutral") f++ } END { print t + 0, p + 0, f + 0 }'); \
set -- $$counts; total=$$1; pending=$$2; failed=$$3
endef

# Sets failed to 0 when GitHub started no job of a failed check run of $sha
# because of the billing of the account, and all six gates passed here for
# $sha. Any other failed check keeps failed as it is. A job that ran has
# another annotation, such as its exit code. Needs $repo, $raw, $sha, and
# tab.
define SDLC_ACCEPT_BILLING_STOP
if [ "$(MERGE_WITHOUT_CI)" = 1 ] && [ "$$failed" -gt 0 ] && [ ! -s build/gates.skipped ] \
  && printf 'HEAD %s refs/heads/branch 0\n' "$$sha" | BOARD_FILES='$(BOARD_FILES)' sh $(CONTRACT_DIR)/scripts/pre-push.sh; then \
  other=0; \
  ids=$$(printf '%s\n' "$$raw" | sort -t "$$tab" -k1,1 -k2,2r | awk -F "$$tab" 'NF && !seen[$$1]++ && $$3 == "completed" && $$4 != "success" && $$4 != "skipped" && $$4 != "neutral" { print $$5 }'); \
  for id in $$ids; do \
    message=$$($(GH) api "repos/$$repo/check-runs/$$id/annotations" --jq '.[].message'); \
    if [ -z "$$message" ] || printf '%s\n' "$$message" | grep -qv '^The job was not started because recent account payments have failed'; then other=1; fi; \
  done; \
  if [ "$$other" -eq 0 ]; then echo "pull-request-merge: GitHub started no job because of the billing of the account. make gates replaces CI."; failed=0; fi; \
fi
endef

# The description of the pull request, as a file that gh reads.
PULL_BODY = build/pull-request-body.md

# Sets text to the text of each history file that the branch closed and
# that PULL_BODY does not hold yet, and adds it to PULL_BODY. Needs repo.
define SDLC_ADD_HISTORY_TEXT
text=""; \
$(if $(RECORD_INDEX_MK),text=$$(sh "$(RECORD_DIR)scripts/history-text.sh" "$$($(DIFF_BASE))" "https://$${GH_HOST:-github.com}/$$repo/blob" $(PULL_BODY)); )\
if [ -n "$$text" ]; then printf '\n%s\n' "$$text" >> $(PULL_BODY); fi
endef

# Puts the current list of the changed rules into PULL_BODY.
define SDLC_ADD_RULE_CHANGES
$(if $(RECORD_INDEX_MK),sh "$(RECORD_DIR)scripts/rule-changes.sh" "$$($(DIFF_BASE))" body $(PULL_BODY) > $(PULL_BODY).new; mv $(PULL_BODY).new $(PULL_BODY),:)
endef

# help-group: Tools
gh-image: ## Build the image of the GitHub CLI, once
	@set -eu; \
	if [ "$(TOOLS)" = host ]; then exit 0; fi; \
	if podman image exists "$(GH_IMAGE)"; then exit 0; fi; \
	mkdir -p build/logs; \
	printf '%s\n' \
	  'FROM $(GH_BASE_IMAGE)' \
	  'ARG GH_VERSION' \
	  'RUN set -eu; case "$$(uname -m)" in x86_64) arch=amd64 ;; aarch64|arm64) arch=arm64 ;; *) echo "gh-image: no GitHub CLI for $$(uname -m)" >&2; exit 1 ;; esac; name="gh_$${GH_VERSION}_linux_$${arch}"; wget -q -O /tmp/gh.tar.gz "https://github.com/cli/cli/releases/download/v$${GH_VERSION}/$${name}.tar.gz"; tar -xzf /tmp/gh.tar.gz -C /tmp; mv "/tmp/$${name}/bin/gh" /usr/local/bin/gh; rm -r /tmp/gh.tar.gz "/tmp/$${name}"' \
	  'ENTRYPOINT ["gh"]' \
	| podman build $(PODMAN_NET_ARGS) --build-arg GH_VERSION="$(GH_VERSION)" -t "$(GH_IMAGE)" -f - . \
	  $(if $(filter 1,$(LOG_QUIET)),$(GH_IMAGE_TO_LOG),>&2)

# Outside CI, the build of gh-image writes its output to
# build/logs/gh-image.log and prints one line. A failure prints the end of
# that log.
GH_IMAGE_TO_LOG = > build/logs/gh-image.log 2>&1 || { tail -n $(or $(LOG_TAIL),40) build/logs/gh-image.log >&2; printf '%s\n' "gh-image: the build failed. Log: build/logs/gh-image.log" >&2; exit 1; }; printf '%s\n' "gh-image: $(GH_IMAGE) built. Log: build/logs/gh-image.log" >&2


# help-group: Delivery
pull-request: ## Close the task of the branch and open its pull request. The description is the text of the history file and the list of the changed rules. TITLE and BODY are optional
	@set -eu; \
	$(SDLC_GH_REPO); \
	$(SDLC_BRANCH); \
	$(SDLC_CLOSE_HISTORY); \
	$(SDLC_PUSH_BRANCH); \
	$(THIS_MAKE) --no-print-directory gh-image; \
	mkdir -p build; \
	open=$$($(call SDLC_OPEN_PULL,$(DEFAULT_BRANCH)) --jq '.[0] | select(. != null) | "\(.number) \(.html_url)"'); \
	if [ -n "$$open" ]; then \
	  $(GH) api "repos/$$repo/pulls/$${open%% *}" --jq '.body // ""' > $(PULL_BODY); \
	  cp $(PULL_BODY) $(PULL_BODY).old; \
	  $(SDLC_ADD_HISTORY_TEXT); \
	  $(SDLC_ADD_RULE_CHANGES); \
	  if ! cmp -s $(PULL_BODY) $(PULL_BODY).old; then $(GH) api -X PATCH "repos/$$repo/pulls/$${open%% *}" -F body=@$(PULL_BODY) --jq .html_url; else echo "$${open#* }"; fi; \
	  exit 0; \
	fi; \
	printf '%s\n' "$${BODY:-}" > $(PULL_BODY); \
	$(SDLC_ADD_HISTORY_TEXT); \
	if ! grep -q '[^[:space:]]' $(PULL_BODY); then git log --format='- %s' "origin/$(DEFAULT_BRANCH)..HEAD" > $(PULL_BODY) 2>/dev/null || true; fi; \
	$(SDLC_ADD_RULE_CHANGES); \
	title="$${TITLE:-}"; \
	if [ -z "$$title" ]; then title=$$(printf '%s\n' "$$text" | sed -n 's/^# //p' | head -n 1); fi; \
	if [ -z "$$title" ]; then title=$$(git log -1 --format=%s); fi; \
	$(GH) api -X POST "repos/$$repo/pulls" -f title="$$title" -f head="$$branch" -f base="$(DEFAULT_BRANCH)" -F body=@$(PULL_BODY) --jq .html_url

merge-check: ## Say whether an agent may merge the branch without the owner. Fails with each reason to wait
	@MERGE_HOLD_FILES='$(MERGE_HOLD_FILES)' MERGE_COVERAGE_MIN='$(MERGE_COVERAGE_MIN)' MERGE_UNMEASURED_FILES='$(MERGE_UNMEASURED_FILES)' BOARD_FILES='$(BOARD_FILES)' PRE_PUSH='$(CONTRACT_DIR)/scripts/pre-push.sh' RULE_CHANGES='$(if $(RECORD_INDEX_MK),$(RECORD_DIR)scripts/rule-changes.sh)' \
	  sh $(GH_MK_DIR)scripts/merge-check.sh "$$($(DIFF_BASE))"

pull-request-merge: ## Merge the pull request of this branch when its checks passed and merge-check finds no reason to wait. OWNER_OK=1 skips merge-check, WAIT=1 waits for the checks
	@set -eu; \
	$(SDLC_GH_REPO); \
	$(SDLC_BRANCH); \
	if [ "$${OWNER_OK:-}" != 1 ]; then $(THIS_MAKE) --no-print-directory merge-check; fi; \
	$(THIS_MAKE) --no-print-directory gh-image; \
	tab=$$(printf '\t'); tries=0; \
	row=$$($(call SDLC_OPEN_PULL,$(DEFAULT_BRANCH)) --jq '.[0] | select(. != null) | [(.number | tostring), .head.sha] | @tsv'); \
	$(SDLC_SPLIT_ROW); number=$${1:-}; sha=$${2:-}; \
	if [ -z "$$number" ]; then echo "pull-request-merge: no open pull request from $$branch. Run make pull-request first." >&2; exit 1; fi; \
	if [ "$$sha" != "$$(git rev-parse HEAD)" ]; then echo "pull-request-merge: the head of pull request $$number is $$sha, and HEAD is another commit. Pull or push first. Nothing merged." >&2; exit 1; fi; \
	while :; do \
	  $(SDLC_CHECK_COUNTS); \
	  if [ "$$failed" -gt 0 ] || [ "$$pending" -eq 0 ] || [ "$${WAIT:-}" != 1 ]; then break; fi; \
	  tries=$$((tries + 1)); \
	  if [ "$$tries" -ge "$(CI_WAIT_TRIES)" ]; then break; fi; \
	  sleep "$(CI_WAIT_SECONDS)"; \
	done; \
	$(SDLC_ACCEPT_BILLING_STOP); \
	if [ "$$total" -eq 0 ]; then echo "pull-request-merge: pull request $$number has no checks. Nothing merged." >&2; exit 1; fi; \
	if [ "$$failed" -gt 0 ] || [ "$$pending" -gt 0 ]; then echo "pull-request-merge: the checks of pull request $$number did not pass. Nothing merged." >&2; exit 1; fi; \
	$(GH) api -X PUT "repos/$$repo/pulls/$$number/merge" -f merge_method=merge -f sha="$$sha" --jq .message

# branch-protection, which needs GH and gh-image.
include $(GH_MK_DIR)protect.mk

endif
