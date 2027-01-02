<!-- Want to talk it over first, or while it is in review? Join our community, channel Realtime-Bench:
     https://realtimeagents.org/join/?from=rtb-pr -->

## Summary

<!-- What changes and why. -->

## Validation

<!-- Commands run and their results. -->

## Checklist

- [ ] No change to task content, scoring, timing or harness behavior, **or** `uv run tide suites`
      output is attached.

New or changed task (delete otherwise; for a new one, `tide submit` writes the description):

- Domain (Work, Life or Play):
- Subdomain:
- Proposal (link to the discussion):

- [ ] Meets RT-Perceive, RT-Deliberate and RT-Act ([task guidelines](../CONTRIBUTING.md#requirements)),
      and reflects a real need rather than a contrived setup.
- [ ] Domain and subdomain are from [the table](../CONTRIBUTING.md#domain-and-subdomain), and the task is
      listed under that domain in `docs/public_tasks.md`.
- [ ] `instruction.md` and `tests/evaluation.py` agree: everything scored is stated.
- [ ] Doing nothing fails; a different seed changes the content.
- [ ] Success cannot be reached through browser chrome, URL changes or hidden state.
- [ ] Preview checked (reset, clock transitions, terminal conditions); one strong-model run
      explained above.
- [ ] Games: upstream URL, revision, local changes and license recorded.
