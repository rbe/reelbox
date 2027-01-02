# The protection of the default branch on GitHub. gh.mk includes this
# file, so the Makefile of the skill collection has it too.
#
# branch-protection shows one ruleset for the default branch of each
# repository. APPLY=1 writes it. The ruleset holds these rules:
#   update            only a member pushes to the branch or merges into it
#   pull_request      GitHub asks for an approval of each pull request
#   non_fast_forward  no force push
#   deletion          the branch stays
# A member bypasses all of them, so the merge by a member is the decision.
# GitHub lets no author approve their own pull request, so without the
# bypass the owner could not merge their own. The ruleset names
# ~DEFAULT_BRANCH, so it follows a renamed branch. Tags and other rulesets
# stay as they are.
#
# A project or the command line sets:
#   PROTECT_REPOS      the repositories, as owner/name or as name of OWNER,
#                      separated by spaces. Default GH_REPO.
#   PROTECT_MEMBERS    the GitHub logins that may push and merge. Default the
#                      owner of each repository. An organization is no
#                      login, so its repository needs this variable.
#   PROTECT_APPROVALS  the approvals that GitHub asks for. Default 1.
#
# The token needs the permission Administration write on each repository.

ifndef PROTECT_MK
PROTECT_MK := 1

PROTECT_REPOS ?= $(GH_REPO)
PROTECT_MEMBERS ?=
PROTECT_APPROVALS ?= 1
PROTECT_RULESET = default-branch-protection
PROTECT_BODY = build/branch-protection.json

.PHONY: branch-protection

# $(call PROTECT_QUOTE,text) is the text as one word of the shell.
PROTECT_QUOTE = '$(subst ','\'',$(1))'

# Sets names and logins, and stops on a value that is no name.
define PROTECT_READ_NAMES
repos=$(call PROTECT_QUOTE,$(PROTECT_REPOS)); logins=$(call PROTECT_QUOTE,$(PROTECT_MEMBERS)); \
if printf '%s' "$$repos$$logins" | grep -q '[^A-Za-z0-9._/ -]'; then echo "branch-protection: PROTECT_REPOS and PROTECT_MEMBERS hold only names, separated by spaces." >&2; exit 1; fi; \
names=""; \
for repo in $$repos; do \
  case "$$repo" in */*) ;; *) repo="$(OWNER)/$$repo" ;; esac; \
  if ! printf '%s\n' "$$repo" | grep -q '^[^/][^/]*/[^/][^/]*$$'; then echo "branch-protection: '$$repo' is not owner/name. Set PROTECT_REPOS='owner/one owner/two'." >&2; exit 1; fi; \
  names="$$names $$repo"; \
done; \
if [ -z "$$names" ]; then echo "branch-protection: set PROTECT_REPOS='owner/one owner/two'." >&2; exit 1; fi
endef

# Sets actors to the bypass list of the logins in $members, and ids to
# their ids. Fails when GitHub does not know a login, and when there is no
# member, because then nobody could push or merge.
define PROTECT_ACTORS
actors=""; ids=""; \
for login in $$members; do \
  user_id=$$($(GH) api "users/$$login" --jq 'select(.type == "User") | .id') || return 1; \
  if [ -z "$$user_id" ]; then echo "branch-protection: $$login is no user. Name logins of people in PROTECT_MEMBERS." >&2; return 1; fi; \
  ids="$$ids $$user_id"; \
  actors="$$actors$${actors:+,}{\"actor_id\":$$user_id,\"actor_type\":\"User\",\"bypass_mode\":\"always\"}"; \
done; \
if [ -z "$$actors" ]; then echo "branch-protection: no member for $$full. Set PROTECT_MEMBERS." >&2; return 1; fi
endef

# Writes the ruleset to PROTECT_BODY. Needs actors.
define PROTECT_WRITE_BODY
printf '%s\n' "{\"name\":\"$(PROTECT_RULESET)\",\"target\":\"branch\",\"enforcement\":\"active\",\"bypass_actors\":[$$actors],\"conditions\":{\"ref_name\":{\"include\":[\"~DEFAULT_BRANCH\"],\"exclude\":[]}},\"rules\":[{\"type\":\"update\",\"parameters\":{\"update_allows_fetch_and_merge\":false}},{\"type\":\"pull_request\",\"parameters\":{\"required_approving_review_count\":$(PROTECT_APPROVALS),\"dismiss_stale_reviews_on_push\":true,\"require_code_owner_review\":false,\"require_last_push_approval\":false,\"required_review_thread_resolution\":false}},{\"type\":\"non_fast_forward\"},{\"type\":\"deletion\"}]}" > $(PROTECT_BODY)
endef

# The jq text that describes a ruleset in one line.
PROTECT_DESCRIBE = "ruleset " + .enforcement + ", rules " + ([.rules[].type] | join(" ")) + ", approvals " + ([.rules[] | .parameters.required_approving_review_count // empty | tostring] | join(" ")) + ", member ids " + ([(.bypass_actors // [])[] | .actor_id | tostring] | join(" "))

# protect_repository repo shows the ruleset of one repository, and writes it
# with APPLY=1. GitHub answers the old name of a renamed repository with a
# redirect, so the function reads the current name first. Needs logins.
define PROTECT_FUNCTION
protect_repository() { \
  found=$$($(GH) api "repos/$$1" --jq '[.full_name, .owner.type, .default_branch] | join(" ")') || return 1; \
  full=$${found%% *}; found=$${found#* }; \
  members=$$(echo $$logins); \
  if [ -z "$$members" ] && [ "$${found%% *}" = User ]; then members=$${full%%/*}; fi; \
  $(PROTECT_ACTORS); \
  ruleset=$$($(GH) api "repos/$$full/rulesets?includes_parents=false&per_page=100" --jq '.[] | select(.name == "$(PROTECT_RULESET)") | .id') || return 1; \
  current="no ruleset $(PROTECT_RULESET)"; \
  if [ -n "$$ruleset" ]; then \
    current=$$($(GH) api "repos/$$full/rulesets/$$ruleset" --jq '$(PROTECT_DESCRIBE)') || return 1; \
  fi; \
  printf '%s\n' "$$full, branch $${found#* }" "  now:     $$current" \
    "  planned: only $$members (id$$ids) may push and merge, approvals $(PROTECT_APPROVALS)"; \
  if [ "$${APPLY:-}" != 1 ]; then return 0; fi; \
  $(PROTECT_WRITE_BODY) || return 1; \
  if [ -n "$$ruleset" ]; then set -- PUT "repos/$$full/rulesets/$$ruleset"; else set -- POST "repos/$$full/rulesets"; fi; \
  bypass=$$($(GH) api -X "$$1" "$$2" --input $(PROTECT_BODY) --jq '.current_user_can_bypass // "unknown"') || return 1; \
  printf '%s\n' "  written. Bypass of the login of this token: $$bypass"; \
}
endef

# help-group: Delivery
branch-protection: ## Show the protection of the default branch: only PROTECT_MEMBERS push and merge. APPLY=1 writes it, PROTECT_REPOS= names the repositories
	@set -eu; \
	$(PROTECT_READ_NAMES); \
	if [ -z "$${GH_TOKEN:-}$${GITHUB_TOKEN:-}" ]; then echo "Set GH_TOKEN or GITHUB_TOKEN. gh reads no other login." >&2; exit 1; fi; \
	case $(call PROTECT_QUOTE,$(PROTECT_APPROVALS)) in [0-9]|10) ;; *) echo "branch-protection: PROTECT_APPROVALS is a number from 0 to 10." >&2; exit 1 ;; esac; \
	$(THIS_MAKE) --no-print-directory gh-image; \
	mkdir -p build; \
	$(PROTECT_FUNCTION); \
	failed=""; \
	for repo in $$names; do \
	  protect_repository "$$repo" || failed="$$failed $$repo"; \
	done; \
	if [ -n "$$failed" ]; then echo "branch-protection: failed for$$failed. The message of GitHub stands above." >&2; exit 1; fi; \
	if [ "$${APPLY:-}" != 1 ]; then echo "branch-protection: nothing written. APPLY=1 writes it."; fi

endif
