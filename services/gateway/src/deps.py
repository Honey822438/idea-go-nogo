from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request

from src.repositories.store import Store
from src.services.auth import read_token
from src.services.ideas import IdeaService
from src.services.runs import RunService


def get_store(request: Request) -> Iterator[Store]:
    with request.app.state.sessions() as session:
        yield Store(session)
        session.commit()


StoreDep = Annotated[Store, Depends(get_store)]


def current_user(
    request: Request, store: StoreDep, authorization: Annotated[str, Header()] = ""
) -> str:
    token = authorization.removeprefix("Bearer ")
    user_id = read_token(token, request.app.state.settings.jwt_secret)
    if user_id is None or store.user(user_id) is None:
        raise HTTPException(401, "log in first")
    return user_id


UserDep = Annotated[str, Depends(current_user)]


def run_service(request: Request, store: StoreDep) -> RunService:
    state = request.app.state
    return RunService(store, state.cache, state.upstream, state.settings)


def idea_service(request: Request, store: StoreDep) -> IdeaService:
    return IdeaService(store, request.app.state.upstream)


RunsDep = Annotated[RunService, Depends(run_service)]
IdeasDep = Annotated[IdeaService, Depends(idea_service)]
