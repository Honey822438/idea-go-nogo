"""History, comparison, challenge and what-if."""

from typing import Any

from fastapi import HTTPException

from common.schemas import DIMENSIONS, Dimension, Objection, Verdict, VerdictCard
from src.db import Idea
from src.repositories.store import Store, new_id
from src.services.upstream import Upstream


class IdeaService:
    def __init__(self, store: Store, upstream: Upstream) -> None:
        self.store, self.upstream = store, upstream

    def _owned(self, user_id: str, idea_id: str) -> Idea:
        idea = self.store.idea(user_id, idea_id)
        if idea is None:
            raise HTTPException(404, "idea not found")
        return idea

    def _latest_card(self, user_id: str, idea_id: str) -> VerdictCard:
        self._owned(user_id, idea_id)
        card = self.store.card(idea_id)
        if card is None:
            raise HTTPException(409, "this idea has no verdict yet")
        return card

    def list_ideas(self, user_id: str) -> list[dict[str, Any]]:
        result = []
        for idea in self.store.ideas(user_id):
            card = self.store.card(idea.id)
            result.append(
                {
                    "idea_id": idea.id,
                    "title": idea.title,
                    "source": idea.source,
                    "verdict": card.verdict.verdict if card else None,
                    "score": card.verdict.score if card else None,
                    "reason": card.reason if card else None,
                }
            )
        return result

    def versions(self, user_id: str, idea_id: str) -> list[dict[str, Any]]:
        self._owned(user_id, idea_id)
        result = []
        for item in self.store.versions(idea_id):
            card = self.store.card(idea_id, item.version)
            result.append(
                {
                    "version": item.version,
                    "text": item.text,
                    "card": card.model_dump(mode="json") if card else None,
                }
            )
        return result

    def compare(self, user_id: str, first: str, second: str) -> dict[str, Any]:
        cards = [self._latest_card(user_id, first), self._latest_card(user_id, second)]
        by_dimension = [{s.dimension: s.score for s in c.verdict.scores} for c in cards]
        return {
            "ideas": [
                {
                    "idea_id": c.verdict.idea_id,
                    "title": c.title,
                    "verdict": c.verdict.verdict,
                    "score": c.verdict.score,
                }
                for c in cards
            ],
            "dimensions": {d: [scores.get(d) for scores in by_dimension] for d in DIMENSIONS},
        }

    def what_if(self, user_id: str, idea_id: str, changes: dict[Dimension, float]) -> VerdictCard:
        card = self._latest_card(user_id, idea_id)
        body = {"base": card.request.model_dump(mode="json"), "changes": changes}
        verdict = Verdict.model_validate(self.upstream.verdict("POST", "/whatif", body))
        scores = [
            s.model_copy(update={"score": changes[s.dimension]}) if s.dimension in changes else s
            for s in card.request.scores
        ]
        summary = ", ".join(f"{d} to {v:g}" for d, v in changes.items())
        return self._new_version(card, verdict, scores, card.request.challenges, f"What-if: {summary}")

    def challenge(self, user_id: str, idea_id: str, dimension: Dimension) -> dict[str, Any]:
        card = self._latest_card(user_id, idea_id)
        score = next(s for s in card.request.scores if s.dimension == dimension)
        if score.score is None:
            raise HTTPException(409, "this scorer abstained, so there is no claim to challenge")
        evidence = [
            e.model_dump(mode="json") for e in card.evidence if e.evidence_id in score.evidence_ids
        ]
        claim = {"claim": score.reason, "evidence_ids": score.evidence_ids, "evidence": evidence}
        result = self.upstream.critic("/check", {"claims": [claim]})["results"][0]
        if result["supported"]:
            return {"action": "defended", "why": result["why"], "card": card.model_dump(mode="json")}

        objection = Objection(
            dimension=dimension,
            claim=score.reason or dimension,
            accepted=True,
            evidence_ids=score.evidence_ids,
        )
        challenges = [*card.request.challenges, objection]
        request = card.request.model_copy(
            update={"challenges": challenges, "version": card.request.version + 1}
        )
        verdict = Verdict.model_validate(
            self.upstream.verdict("POST", "/verdict", request.model_dump(mode="json"))
        )
        scores = [
            s.model_copy(update={"reason": "Claim removed after challenge"})
            if s.dimension == dimension
            else s
            for s in card.request.scores
        ]
        updated = self._new_version(card, verdict, scores, challenges, "Claim removed")
        return {"action": "removed", "why": result["why"], "card": updated.model_dump(mode="json")}

    def _new_version(
        self, card: VerdictCard, verdict: Verdict, scores: Any, challenges: Any, reason: str
    ) -> VerdictCard:
        idea_id = card.verdict.idea_id
        latest = self.store.latest_version(idea_id)
        ids = {"version": latest.version + 1, "run_id": new_id("run")}
        reasons = {s.dimension: s.reason for s in scores}
        verdict = verdict.model_copy(
            update={
                **ids,
                "scores": [
                    s.model_copy(update={"reason": reasons[s.dimension]}) for s in verdict.scores
                ],
            }
        )
        request = card.request.model_copy(
            update={**ids, "scores": scores, "challenges": challenges}
        )
        updated = card.model_copy(update={"verdict": verdict, "request": request, "reason": reason})
        self.store.add_version(idea_id, latest.version + 1, latest.text)
        self.store.save_card(updated)
        return updated
