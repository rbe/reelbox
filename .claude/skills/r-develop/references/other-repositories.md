# Changes that depend on another repository or on the merge order

- If code and a document must differ for a short time because of the merge order, the document gets a block `Temporary (until #NNN)`. The block names the gap, the reason, and the condition that removes it. The change that closes the gap removes the block.
- If the change must pin a commit of a pull request that is not merged, the pin gets a block `Temporary (until <owner/repo>#NNN)`, and `r-review` opens the pull request as a draft.
  After the merge and the tag, a closing pull request moves the pin to the tag.
