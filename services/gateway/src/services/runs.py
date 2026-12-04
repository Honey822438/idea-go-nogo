"""Starting runs, caching verdicts and storing results."""

from fastapi import HTTPException

from common.schemas import IdeaInput, RunState, RunType, StartRun, StudentProfile, VerdictCard
from src.db import Idea, Run
from src.repositories.store import Store, new_id
from src.services.cache import Cache, verdict_key
from src.services.upstream import Upstream
from src.settings import Settings

FINISHED = ("completed", "failed")


class RunService:
    def __init__(self, store: Store, cache: Cache, upstream: Upstream, settings: Settings) -> None:
        self.store, self.cache, self.upstream, self.settings = store, cache, upstream, settings
        self.cache_hits = 0

    def _profile(self, user_id: str) -> tuple[StudentProfile, int]:
        row = self.store.profile(user_id)
        if row is None:
            raise HTTPException(409, "save your profile first")
        return StudentProfile.model_validate({**row.data, "user_id": user_id}), row.version

    def _check_input(self, text: str) -> None:
        result = self.upstream.critic("/input-rail", {"text": text})
        if not result.get("allowed"):
            raise HTTPException(422, f"input rejected: {result.get('reason', 'unsafe input')}")

    def _idea(self, user_id: str, title: str, text: str, idea_id: str | None) -> tuple[Idea, int]:
        """Reuse the idea version when the text has not changed, so the cache can hit."""
        if idea_id:
            idea = self.store.idea(user_id, idea_id)
            if idea is None:
                raise HTTPException(404, "idea not found")
        else:
            idea = self.store.idea_with_text(user_id, text)
        if idea is None:
            return self.store.add_idea(user_id, title, "own", text), 1
        latest = self.store.latest_version(idea.id)
        if latest.text == text:
            return idea, latest.version
        self.store.add_version(idea.id, latest.version + 1, text)
        return idea, latest.version + 1

    def validate(self, user_id: str, title: str, text: str, idea_id: str | None) -> RunState:
        profile, profile_version = self._profile(user_id)
        self._check_input(text)
        idea, version = self._idea(user_id, title, text, idea_id)
        engine = self.upstream.verdict("GET", "/ready")
        key = verdict_key(
            idea.id,
            version,
            profile_version,
            self.settings.rubrics_version,
            engine["engine"],
            engine["weights"],
        )
        cached = self.cache.get(key)
        run_id = new_id("run")
        if cached:
            card = VerdictCard.model_validate_json(cached)
            state = RunState(run_id=run_id, status="completed", cards=[card], cache_hit=True)
            self._add_run(user_id, "validate", state, key, idea.id)
            return state
        request = StartRun(
            run_id=run_id,
            type="validate",
            user_id=user_id,
            profile=profile,
            idea=IdeaInput(idea_id=idea.id, version=version, title=idea.title, text=text),
            rubrics_version=self.settings.rubrics_version,
        )
        return self._start(user_id, request, key, idea.id)

    def discover(self, user_id: str, niche: str | None) -> RunState:
        profile, _ = self._profile(user_id)
        if niche:
            self._check_input(niche)
        request = StartRun(
            run_id=new_id("run"),
            type="discover",
            user_id=user_id,
            profile=profile,
            niche=niche,
            rubrics_version=self.settings.rubrics_version,
        )
        return self._start(user_id, request, None, None)

    def _start(
        self, user_id: str, request: StartRun, key: str | None, idea_id: str | None
    ) -> RunState:
        self.upstream.orchestrator("POST", "/runs", request.model_dump(mode="json"))
        state = RunState(run_id=request.run_id, status="queued")
        self._add_run(user_id, request.type, state, key, idea_id)
        return state

    def _add_run(
        self, user_id: str, kind: RunType, state: RunState, key: str | None, idea_id: str | None
    ) -> None:
        self.store.add_run(
            Run(
                id=state.run_id,
                user_id=user_id,
                type=kind,
                status=state.status,
                cache_key=key,
                idea_id=idea_id,
                state=state.model_dump(mode="json"),
            )
        )

    def get(self, user_id: str, run_id: str) -> RunState:
        run = self._owned(user_id, run_id)
        if run.status in FINISHED:
            return RunState.model_validate(run.state)
        state = RunState.model_validate(self.upstream.orchestrator("GET", f"/runs/{run_id}"))
        if state.status == "completed":
            state = self._store_result(run, state)
        if state.status in FINISHED:
            age = 0.0
            self.store.index_trace(run_id, state.spend_usd, age, state.status)
        run.status = state.status
        run.state = state.model_dump(mode="json")
        return state

    def _store_result(self, run: Run, state: RunState) -> RunState:
        cards = []
        for card in state.cards:
            idea_id, version = card.verdict.idea_id, card.verdict.version
            if run.type == "discover":
                idea = self.store.add_idea(run.user_id, card.title, "generated", card.text)
                idea_id, version = idea.id, 1
            elif idea_id != run.idea_id:
                raise HTTPException(502, "orchestrator returned a verdict for another idea")
            ids = {"idea_id": idea_id, "version": version, "run_id": run.id}
            card = card.model_copy(
                update={
                    "verdict": card.verdict.model_copy(update=ids),
                    "request": card.request.model_copy(update=ids),
                }
            )
            self.store.save_card(card)
            if run.cache_key:
                self.cache.set(run.cache_key, card.model_dump_json(), self.settings.cache_ttl_seconds)
            cards.append(card)
        return state.model_copy(update={"cards": cards})

    def _owned(self, user_id: str, run_id: str) -> Run:
        run = self.store.run(user_id, run_id)
        if run is None:
            raise HTTPException(404, "run not found")
        return run

    def answer(self, user_id: str, run_id: str, answer: str) -> None:
        self._owned(user_id, run_id)
        self._check_input(answer)
        self.upstream.orchestrator("POST", f"/runs/{run_id}/answer", {"answer": answer})

    def approve(self, user_id: str, run_id: str, approved: bool) -> None:
        run = self._owned(user_id, run_id)
        prompt = (run.state.get("approval") or {}).get("action", "over_budget")
        self.upstream.orchestrator("POST", f"/runs/{run_id}/approve", {"approved": approved})
        self.store.add_approval(run_id, prompt, "approved" if approved else "declined")

    def stream(self, user_id: str, run_id: str):  # type: ignore[no-untyped-def]
        self._owned(user_id, run_id)
        return self.upstream.events(run_id)
