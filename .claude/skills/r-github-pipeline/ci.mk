# The targets that read CI: ci-status and ci-log print the result of a run,
# and ci-scope says which jobs a run needs. sdlc.mk includes this file, and
# so does a Makefile without the rest of the pipeline, such as the Makefile
# of the skill collection. Include it after gh.mk, which sets GH, GH_REPO,
# and the wait times.
#
# ci-scope reads CI_BOARD_FILES, the board files of a push. A path that ends
# in / is a directory. The default is BOARD_FILES of tools.mk.

ifndef CI_MK
CI_MK := 1

CI_BOARD_FILES ?= $(BOARD_FILES)

.PHONY: ci-status ci-log ci-scope

# CI_EVENT=push counts only the run of a push. A run that a person started
# for one job can pass without a test.
# help-group: Delivery
ci-status: ## Print the CI result of HEAD (SHA=<sha>). WAIT=1 waits for the end. Fails unless the run passed
	@set -eu; \
	$(SDLC_GH_REPO); \
	sha="$${SHA:-}"; \
	if [ -z "$$sha" ]; then sha=$$(git rev-parse HEAD); fi; \
	$(THIS_MAKE) --no-print-directory gh-image; \
	tab=$$(printf '\t'); tries=0; \
	while :; do \
	  row=$$($(GH) run list -R "$$repo" --workflow ci.yml --commit "$$sha" $${CI_EVENT:+--event "$$CI_EVENT"} --limit 1 --json workflowName,status,conclusion,url --jq '.[] | [.workflowName, .status, (.conclusion // ""), .url] | @tsv'); \
	  name=$$(printf '%s\n' "$$row" | awk -F "$$tab" '{ print $$1 }'); \
	  state=$$(printf '%s\n' "$$row" | awk -F "$$tab" '{ print $$2 }'); \
	  result=$$(printf '%s\n' "$$row" | awk -F "$$tab" '{ print $$3 }'); \
	  url=$$(printf '%s\n' "$$row" | awk -F "$$tab" '{ print $$4 }'); \
	  if [ "$$state" = completed ] || [ "$${WAIT:-}" != 1 ]; then break; fi; \
	  tries=$$((tries + 1)); \
	  if [ "$$tries" -ge "$(CI_WAIT_TRIES)" ]; then break; fi; \
	  sleep "$(CI_WAIT_SECONDS)"; \
	done; \
	if [ -z "$$state" ]; then echo "ci-status: no CI run for commit $$sha." >&2; exit 1; fi; \
	if [ "$$state" != completed ]; then echo "ci-status: $$name is $$state for commit $$sha. It is not finished. $$url" >&2; exit 1; fi; \
	echo "ci-status: $$name $$result for commit $$sha. $$url"; \
	if [ "$$result" != success ]; then echo "ci-status: make ci-log SHA=$$sha writes the logs of the failed jobs to build/logs/." >&2; exit 1; fi

# Keeps the output of the Make steps of a GitHub job log. It removes the
# time stamps, the header of each step (command, shell:, env:), the steps
# of actions, and the post-job cleanup after "Post job cleanup.".
define CI_LOG_FILTER
{ sub(/^[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9:.]*Z /, "") }
/^Post job cleanup\./ { exit }
/^##\[group\]Run / { keep = ($$0 ~ /^##\[group\]Run make /); head = 1; if (keep) { sub(/^##\[group\]/, "== "); print }; next }
head && /^##\[endgroup\]/ { head = 0; next }
head { next }
keep { print }
endef
export CI_LOG_FILTER

ci-log: ## Write the log of each failed job of the CI run of HEAD (SHA=<sha> or RUN=<id>) to build/logs/ci-<job>.log without GitHub lines, and print its last 40 lines
	@set -eu; \
	$(SDLC_GH_REPO); \
	$(THIS_MAKE) --no-print-directory gh-image; \
	run="$${RUN:-}"; \
	if [ -z "$$run" ]; then \
	  sha="$${SHA:-}"; \
	  if [ -z "$$sha" ]; then sha=$$(git rev-parse HEAD); fi; \
	  run=$$($(GH) api "repos/$$repo/actions/workflows/ci.yml/runs?head_sha=$$sha&per_page=1" --jq '.workflow_runs[0].id // empty'); \
	fi; \
	if [ -z "$$run" ]; then echo "ci-log: no CI run for this commit." >&2; exit 1; fi; \
	mkdir -p build/logs; \
	$(GH) api "repos/$$repo/actions/runs/$$run/jobs?per_page=100" --jq '.jobs[] | select(.conclusion == "failure") | "\(.id) \(.name)"' > build/logs/ci-jobs.txt; \
	if [ ! -s build/logs/ci-jobs.txt ]; then echo "ci-log: run $$run has no failed job."; exit 0; fi; \
	while read -r id name; do \
	  file="build/logs/ci-$$(printf '%s' "$$name" | tr -c 'A-Za-z0-9_.-' '-').log"; \
	  $(GH) api "repos/$$repo/actions/jobs/$$id/logs" | awk "$$CI_LOG_FILTER" > "$$file"; \
	  echo "ci-log: job $$name failed. Log: $$file ($$(wc -l < "$$file" | tr -d ' ') lines). Its last 40 lines:"; \
	  tail -n 40 "$$file"; \
	done < build/logs/ci-jobs.txt

# Sets tested=true and the reason when HEAD is a merge commit on the default
# branch that holds exactly the files of the merged branch, and the push run
# of that branch passed. The same files then pass again, so no job repeats
# them. With AUTO_PUBLISH=true the run publishes an image and needs the
# output of build, so it runs every job.
define CI_TESTED_MERGE
branch_head=$$(git rev-parse -q --verify 'HEAD^2' || true); \
if [ "$${GITHUB_EVENT_NAME:-push}" = push ] && [ -n "$$branch_head" ] && [ "$${AUTO_PUBLISH:-}" != true ] \
  && [ "$${GITHUB_REF_NAME:-$$(git rev-parse --abbrev-ref HEAD)}" = "$${SDLC_DEFAULT_BRANCH:-$(DEFAULT_BRANCH)}" ] \
  && [ "$$(git rev-parse 'HEAD^{tree}')" = "$$(git rev-parse 'HEAD^2^{tree}')" ] \
  && $(THIS_MAKE) --no-print-directory ci-status SHA="$$branch_head" CI_EVENT=push; then \
  tested=true; reason="the merge commit has the same files as $$branch_head, and the CI run of that commit passed"; \
fi
endef

# board-only=true also gives tested=true: build, test, and docs read tested,
# and setup reads board-only. After a tested merge, setup runs, because a
# cache that the default branch saves is the only one that each branch reads.
ci-scope: ## Match CI: print board-only=true when the push changes only board files and the CI run of its base passed, tested=true also for a merge of a branch whose CI run passed with the same files, docs=true when the project renders docs, and release-tag=true when it sets TAG_VERSION_FILE
	@set -eu; \
	mkdir -p build/logs build/summaries; \
	scope=false; base="$${CI_BEFORE:-}"; \
	case "$$base" in *[!0]*) ;; *) base="" ;; esac; \
	if [ -z "$$base" ]; then base=$$(git merge-base HEAD "origin/$(DEFAULT_BRANCH)" 2>/dev/null || true); fi; \
	if [ "$${GITHUB_EVENT_NAME:-push}" != push ]; then \
	  reason="the event is $${GITHUB_EVENT_NAME}, not push"; \
	elif [ -z "$$base" ] || ! git cat-file -e "$$base^{commit}" 2>/dev/null; then \
	  reason="the base commit is not in the clone"; \
	else \
	  other=$$(git diff --name-only "$$base" HEAD | while IFS= read -r file; do \
	    board=0; \
	    for path in $(CI_BOARD_FILES); do \
	      case "$$path" in */) case "$$file" in "$$path"*) board=1 ;; esac ;; *) if [ "$$file" = "$$path" ]; then board=1; fi ;; esac; \
	    done; \
	    if [ "$$board" = 0 ]; then printf '%s\n' "$$file"; fi; \
	  done); \
	  if [ -n "$$other" ]; then \
	    reason="the push changes $$(printf '%s\n' "$$other" | head -n 1), which is not a board file"; \
	  elif ! $(THIS_MAKE) --no-print-directory ci-status SHA="$$base" CI_EVENT=push; then \
	    reason="the CI run of the base commit $$base did not pass"; \
	  else \
	    scope=true; reason="the push changes only board files since $$base, and the CI run of that commit passed"; \
	  fi; \
	fi; \
	tested=$$scope; \
	if [ "$$scope" != true ]; then $(CI_TESTED_MERGE); fi; \
	if [ "$$scope" = true ]; then line="ci-scope: setup, build, and test skip, because $$reason."; \
	elif [ "$$tested" = true ]; then line="ci-scope: build and test skip, because $$reason."; \
	else line="ci-scope: setup, build, and test run, because $$reason."; fi; \
	echo "$$line" | tee build/logs/ci-scope.log; \
	printf '# ci-scope\n\n%s\n' "$$line" > build/summaries/ci-scope.md; \
	echo "board-only=$$scope"; echo "tested=$$tested"; \
	docs=false; if [ "$(RENDER_DOCS)" = 1 ]; then docs=true; fi; echo "docs=$$docs"; \
	tags=false; if [ -n "$(TAG_VERSION_FILE)" ]; then tags=true; fi; echo "release-tag=$$tags"; \
	if [ -n "$${GITHUB_OUTPUT:-}" ]; then printf 'board-only=%s\ntested=%s\ndocs=%s\nrelease-tag=%s\n' "$$scope" "$$tested" "$$docs" "$$tags" >> "$$GITHUB_OUTPUT"; fi

endif
