## Summary

<!-- 1-3 bullet points describing what this PR does -->

-

## Motivation

<!-- Why is this change needed? Link to issue if applicable -->

Closes #

## Changes

<!-- Detailed list of changes made -->

-

## Test Plan

<!-- How was this tested? Checklist of verification steps -->

- [ ] `python3 tests/test_gradient.py` passes
- [ ] Daemon starts and finds the UPS: `systemctl --user status ups-shutdown`
- [ ] Status JSON is written: `cat ~/.config/ups-shutdown/status.json`
- [ ] Cinnamon settings page shows the gradient bar (if cinnamon)
- [ ] Ladder dry-run logs correctly: `tail -f ~/.config/ups-shutdown/ups-shutdown.log`
- [ ] No regressions in existing behavior

## Screenshots / Examples

<!-- If UI changes or new output, show before/after -->

## Notes for Reviewers

<!-- Anything reviewers should pay special attention to -->