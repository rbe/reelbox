# The version tag of a project. sdlc.mk includes this file, and so does a
# Makefile that needs the tag without the pipeline, such as the Makefile
# of the skill collection. Include it after project.mk of r-project-setup.
#
# The project sets
#   TAG_VERSION_FILE  the file whose version becomes the tag vX.Y.Z, such
#                     as package.json, pyproject.toml, or apm.yml. Empty
#                     by default: then the owner tags by hand.
#
# The CI job release-tag runs release-tag on a push to the default branch,
# after the other jobs passed. So the merge of a pull request that raises
# the version creates the tag. A tag pushed with the token of the workflow
# starts no other workflow. When CI does not run, the owner runs the same
# target on the tip of the default branch.

ifndef TAG_MK
TAG_MK := 1

TAG_VERSION_FILE ?=
# The remote that receives the tag.
RELEASE_REMOTE ?= origin

# Prints the version of a file: the first line whose key is version, as
# YAML, TOML, or JSON writes it. Prints nothing when that value is not
# MAJOR.MINOR.PATCH.
TAG_READ_VERSION = sed -n '/^[[:space:]]*"\{0,1\}version"\{0,1\}[[:space:]]*[:=]/{s/^[^:=]*[:=][[:space:]]*"\{0,1\}\([0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\)"\{0,1\}[[:space:]]*,\{0,1\}[[:space:]]*$$/\1/p;q;}'

.PHONY: check-tag release-tag

# help-group: Delivery
check-tag: ## Fail when TAG is not a new vMAJOR.MINOR.PATCH at the tip of the default branch. Run it before the tag is pushed
	@set -eu; \
	tag="$${TAG:-}"; \
	if [ -z "$$tag" ]; then echo "check-tag: set TAG=vMAJOR.MINOR.PATCH." >&2; exit 1; fi; \
	printf '%s\n' "$$tag" | grep -Eq '$(SEMVER_RE)' \
	  || { echo "check-tag: '$$tag' is not vMAJOR.MINOR.PATCH." >&2; exit 1; }; \
	pushed="$${PUSHED:-}"; \
	strict=$$(git tag -l 'v[0-9]*' | grep -E '$(SEMVER_RE)' || true); \
	if printf '%s\n' "$$strict" | grep -qx "$$tag"; then \
	  if [ -z "$$pushed" ] || [ "$$(git rev-parse "$$tag^{commit}")" != "$$(git rev-parse "$$pushed^{commit}")" ]; then echo "check-tag: the tag $$tag exists." >&2; exit 1; fi; \
	fi; \
	newest=$$(printf '%s\n%s\n' "$$strict" "$$tag" | grep . | sed 's/^v//' | $(SEMVER_MAX)); \
	if [ "v$$newest" != "$$tag" ]; then echo "check-tag: $$tag is not newer than v$$newest." >&2; exit 1; fi; \
	tip=$$(git rev-parse -q --verify "origin/$(DEFAULT_BRANCH)" || git rev-parse -q --verify "$(DEFAULT_BRANCH)" || true); \
	if [ -n "$$pushed" ]; then \
	  if [ -z "$$tip" ] || [ "$$(git rev-parse "$$pushed^{commit}")" != "$$tip" ]; then \
	    echo "check-tag: the tag $$tag does not point to the tip of $(DEFAULT_BRANCH)." >&2; exit 1; \
	  fi; \
	else \
	  branch=$$(git rev-parse --abbrev-ref HEAD); \
	  if [ "$$branch" != "$(DEFAULT_BRANCH)" ] || [ -z "$$tip" ] || [ "$$(git rev-parse HEAD)" != "$$tip" ]; then \
	    echo "check-tag: check out the tip of $(DEFAULT_BRANCH) before the tag. HEAD is on '$$branch'. If $(DEFAULT_BRANCH) is not the default branch on GitHub, run git remote set-head origin --auto." >&2; exit 1; \
	  fi; \
	fi; \
	printf '%s\n' "check-tag: $$tag is a new tag at the tip of $(DEFAULT_BRANCH)."

release-tag: ## Tag HEAD with the version of TAG_VERSION_FILE when it is higher than the newest v* tag, and push the tag
	@set -eu; \
	file="$(TAG_VERSION_FILE)"; \
	if [ -z "$$file" ]; then printf '%s\n' "release-tag: TAG_VERSION_FILE is empty, so the owner tags by hand. Nothing tagged."; exit 0; fi; \
	if [ ! -f "$$file" ]; then printf '%s\n' "release-tag: the file $$file of TAG_VERSION_FILE is missing." >&2; exit 1; fi; \
	version=$$($(TAG_READ_VERSION) "$$file"); \
	if ! printf '%s\n' "v$$version" | grep -Eq '$(SEMVER_RE)'; then printf '%s\n' "release-tag: $$file has no version of the form MAJOR.MINOR.PATCH." >&2; exit 1; fi; \
	tag="v$$version"; \
	if git rev-parse -q --verify "refs/tags/$$tag" >/dev/null; then \
	  if [ "$${CI:-}" = true ]; then found="$$tag"; \
	  else found=$$(git ls-remote --tags "$(RELEASE_REMOTE)" "refs/tags/$$tag") || { printf '%s\n' "release-tag: cannot read the tags of $(RELEASE_REMOTE)." >&2; exit 1; }; fi; \
	  if [ -z "$$found" ]; then \
	    printf '%s\n' "release-tag: the tag $$tag exists only on this machine. Check it, then run git push $(RELEASE_REMOTE) $$tag." >&2; exit 1; \
	  fi; \
	  printf '%s\n' "release-tag: the tag $$tag exists. Nothing tagged."; exit 0; \
	fi; \
	newest=$$(git tag -l 'v[0-9]*' | sed -n 's/^v\([0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\)$$/\1/p' | $(SEMVER_MAX)); \
	if [ -n "$$newest" ]; then \
	  top=$$(printf '%s\n%s\n' "$$newest" "$$version" | $(SEMVER_MAX)); \
	  if [ "$$top" != "$$version" ]; then printf '%s\n' "release-tag: version $$version of $$file is not higher than the newest tag v$$newest. Nothing tagged."; exit 0; fi; \
	fi; \
	if [ "$${CI:-}" != true ]; then $(THIS_MAKE) --no-print-directory check-tag TAG="$$tag"; fi; \
	name=$$(git config user.name || printf '%s' '$(BOT_NAME)'); email=$$(git config user.email || printf '%s' '$(BOT_EMAIL)'); \
	git -c user.name="$$name" -c user.email="$$email" tag -a "$$tag" -m "Release $$tag" HEAD; \
	if ! git push "$(RELEASE_REMOTE)" "refs/tags/$$tag"; then \
	  git tag -d "$$tag" >/dev/null; \
	  printf '%s\n' "release-tag: the push of $$tag failed, so the local tag is removed. Run git fetch --tags, then make release-tag again." >&2; exit 1; \
	fi; \
	printf '%s\n' "release-tag: created and pushed $$tag."

endif
