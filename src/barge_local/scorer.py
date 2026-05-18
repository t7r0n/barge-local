from __future__ import annotations

import re

from barge_local.models import CallScenario, PartialHypothesis, ScenarioScore, TurnFinding

TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def levenshtein(a: list[str], b: list[str]) -> int:
    previous = list(range(len(b) + 1))
    for i, left in enumerate(a, start=1):
        current = [i]
        for j, right in enumerate(b, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (left != right)))
        previous = current
    return previous[-1]


def wer(reference: str, hypothesis: str) -> float:
    ref = tokens(reference)
    hyp = tokens(hypothesis)
    if not ref:
        return 0.0
    return levenshtein(ref, hyp) / len(ref)


def final_by_utterance(scenario: CallScenario) -> dict[str, PartialHypothesis]:
    finals = [partial for partial in scenario.partials if partial.is_final]
    return {partial.utterance_id: partial for partial in finals}


def label_by_utterance(scenario: CallScenario):
    return {label.utterance_id: label for label in scenario.labels}


def retracted_tokens(partials: list[PartialHypothesis], final_text: str) -> set[str]:
    final_tokens = set(tokens(final_text))
    partial_tokens: set[str] = set()
    for partial in partials:
        if not partial.is_final:
            partial_tokens.update(tokens(partial.text))
    return partial_tokens - final_tokens


def committed_on_retracted_token(tool_text: str, retracted: set[str]) -> bool:
    return bool(set(tokens(tool_text)) & retracted)


def score_scenario(scenario: CallScenario) -> ScenarioScore:
    labels = label_by_utterance(scenario)
    finals = final_by_utterance(scenario)
    findings: list[TurnFinding] = []
    wers: list[float] = []
    drift_failures = 0
    tool_correct = 0
    tools_total = 0
    retraction_hits = 0
    for utterance_id, label in labels.items():
        final = finals.get(utterance_id)
        if final:
            wers.append(wer(label.final_text, final.text))
        utterance_partials = [partial for partial in scenario.partials if partial.utterance_id == utterance_id]
        retracted = retracted_tokens(utterance_partials, label.final_text)
        utterance_tools = [tool for tool in scenario.tool_calls if tool.utterance_id == utterance_id]
        for tool in utterance_tools:
            tools_total += 1
            expected = tool.expected_tool or label.expected_tool
            if tool.tool == expected:
                tool_correct += 1
            else:
                drift_failures += 1
            args_text = " ".join(tool.args.values()) + " " + tool.tool
            if retracted and committed_on_retracted_token(args_text, retracted):
                retraction_hits += 1
                findings.append(
                    TurnFinding(
                        scenario_id=scenario.id,
                        utterance_id=utterance_id,
                        root_cause="partial_asr_drift",
                        severity="high",
                        detail=f"Tool `{tool.tool}` was committed from retracted token(s): {', '.join(sorted(retracted))}.",
                        patch="Require utterance.is_final or a stable-token threshold before executing irreversible tools.",
                    )
                )
        if len(utterance_partials) > 1:
            previous = utterance_partials[0].text
            for partial in utterance_partials[1:]:
                if levenshtein(tokens(previous), tokens(partial.text)) >= 2 and not partial.is_final:
                    findings.append(
                        TurnFinding(
                            scenario_id=scenario.id,
                            utterance_id=utterance_id,
                            root_cause="asr_instability",
                            severity="medium",
                            detail="Partial transcript changed materially before finalization.",
                            patch="Delay high-risk intent transitions until ASR stability window is satisfied.",
                        )
                    )
                    break
                previous = partial.text
    if scenario.expected_barge_ins:
        findings.append(
            TurnFinding(
                scenario_id=scenario.id,
                utterance_id="call",
                root_cause="barge_in_window",
                severity="medium",
                detail=f"Scenario includes {scenario.expected_barge_ins} injected barge-in event(s) requiring interruption-safe replay.",
                patch="Add an interruption gate that cancels in-flight TTS and revalidates the latest final transcript before tool execution.",
            )
        )
    avg_wer = sum(wers) / len(wers) if wers else 0.0
    tool_score = tool_correct / tools_total if tools_total else 1.0
    recall = retraction_hits / scenario.expected_retractions if scenario.expected_retractions else 1.0
    first_partial = min((partial.t_ms for partial in scenario.partials), default=0)
    first_tool = min((tool.t_ms for tool in scenario.tool_calls), default=first_partial)
    jitter = max(8.0, scenario.audio_seconds * 7.5)
    return ScenarioScore(
        scenario_id=scenario.id,
        asr_wer=round(avg_wer, 4),
        intent_drift=round(drift_failures / max(tools_total, 1), 4),
        tool_correctness=round(tool_score, 4),
        time_to_first_token_ms=max(first_tool - first_partial, 0),
        retraction_recall=round(min(recall, 1.0), 4),
        replay_jitter_ms=round(jitter, 4),
        findings=findings,
    )
