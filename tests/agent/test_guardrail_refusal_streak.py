"""A harness refusal with a RISING counter must still count as a repeated call.

`read_file`/`search_files` refuse a redundant re-read after the second dedup stub, and the refusal
body carries the call count ("this exact region 5 times", ``already_read=5``). Hashing that body
verbatim made every refusal differ from the previous one, so the identical-call streak never formed
and the model could loop on refusals until the turn budget ran out — cron job caf271c06f48 made 74
refused `read_file` calls in a single fire on Dec 11 2026, then degenerated its final answer.

On `origin/main` the 4th and 5th refusals never raise a notice (each result hash is unique). On this
head every refusal for one call signature shares one fingerprint, so the streak reaches its
threshold and the steer fires.
"""
from agent.tool_guardrails import (
    STALL_GUARD_IDENTICAL_CALL_THRESHOLD,
    ToolCallGuardrailController,
)


def _blocked_refusal(count: int) -> str:
    """The exact shape `tools.file_tools._dedup_stub_or_block` returns for a redundant read."""
    return (
        '{"error": "BLOCKED: You have called read_file on this exact region '
        f'{count} times and the file has NOT changed. STOP calling read_file for this path.", '
        f'"path": "/a", "already_read": {count}, "guardrail_refusal": true}}'
    )


def test_rising_counter_refusals_still_form_an_identical_call_streak():
    """On `origin/main` no notice ever fires here: each refusal's counter changes the hash. Head:
    the streak is visible and the steer fires at the threshold."""
    controller = ToolCallGuardrailController()
    args = {"path": "/a"}

    notices = [
        controller.observe_call("read_file", args, _blocked_refusal(count)).notice
        for count in range(2, 2 + STALL_GUARD_IDENTICAL_CALL_THRESHOLD + 2)
    ]

    assert notices[0] is None
    assert any(n is not None for n in notices), (
        "refusals differing only by their counter must still count as repeats"
    )


def test_a_different_refusal_target_starts_a_new_streak():
    """The fingerprint must not be so coarse that unrelated refusals merge: the call signature is
    what identifies a refusal, so a different path is a different streak."""
    controller = ToolCallGuardrailController()
    for count in range(2, 4):
        controller.observe_call("read_file", {"path": "/a"}, _blocked_refusal(count))
    # A refusal for another path must not extend /a's streak.
    notice = controller.observe_call("read_file", {"path": "/b"}, _blocked_refusal(2)).notice
    assert notice is None
