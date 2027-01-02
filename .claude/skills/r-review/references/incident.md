# Incident

Run these steps only after a suspected loss of data, or after a wrong number that users saw. They add to the steps of `r-review`.

1. Stop every write. Find out whether the fault is a wrong display or a destructive write.
2. Copy the data folder before anything else touches it.
3. Reproduce the fault on the copy, never on the original.
4. After the fix, record the impact, the root cause, the fix, and the prevention. The prevention is a test, or a rule that `r-record` writes.
5. Tell the owner whether a re-import or a restore from backup is needed.
6. Claim no legal or accounting compliance. State what the software does.
